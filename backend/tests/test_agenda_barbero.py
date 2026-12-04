"""SCRUM-75: agenda asignada, RBAC y entrega de citas al POS."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from threading import Barrier

import pytest
from django.db import connections
from rest_framework.test import APIClient

from apps.barberias.models import Membresia
from apps.barberos.jornada import ZONA_HORARIA_BARBERIA
from apps.barberos.models import Barbero
from apps.citas.models import Cita
from apps.citas.services import EstadoCitaInvalidoError, completar_cita_barbero
from apps.finanzas.services import listar_citas_por_cobrar

pytestmark = pytest.mark.django_db
AGENDA = "/api/v1/appointments/mine"


def completar(cita):
    return f"/api/v1/appointments/{cita.pk}/complete"


@pytest.fixture
def agenda(escenario_cobro, make_user, monkeypatch, api_de):
    e = escenario_cobro
    usuario = make_user("barbero")
    Membresia.objects.create(user=usuario, barberia=e.barberia)
    e.barbero.user = usuario
    e.barbero.save(update_fields=["user"])
    e.api = api_de(usuario)
    e.ahora = datetime(2026, 11, 29, 0, 30, tzinfo=ZONA_HORARIA_BARBERIA)
    monkeypatch.setattr("django.utils.timezone.now", lambda: e.ahora)
    return e


def agendar(e, horas, estado=Cita.Estado.CONFIRMED, *, barbero=None, visitante=False):
    barbero = barbero or e.barbero
    inicio = e.ahora + timedelta(hours=horas)
    return Cita.objects.create(
        barberia=barbero.barberia,
        barber=barbero,
        service=e.servicio,
        client=None if visitante else e.cliente,
        contact_name="Visitante" if visitante else "",
        contact_phone="3001234567" if visitante else "",
        status=estado,
        start_at=inicio,
        end_at=inicio + timedelta(minutes=30),
        price=e.servicio.price,
    )


def test_agenda_ordena_citas_pendientes_desde_medianoche_local(agenda):
    # Dado un barbero con citas de ayer, de hoy y futuras, y un colega.
    futura = agendar(agenda, 25, Cita.Estado.PENDING)
    hoy = agendar(agenda, -0.5, visitante=True)
    agendar(agenda, -1)
    agendar(agenda, 2, Cita.Estado.CANCELLED)
    otro = Barbero.objects.create(barberia=agenda.barberia, name="Ajeno")
    agendar(agenda, 3, barbero=otro)

    # Cuando abre su agenda, entonces recibe solo sus citas en orden.
    respuesta = agenda.api.get(AGENDA)
    assert respuesta.status_code == 200
    filas = respuesta.json()
    assert [fila["id"] for fila in filas] == [hoy.pk, futura.pk]
    assert {"start_at", "client", "phone", "service", "price"} <= filas[0].keys()
    assert filas[0]["client"] == "Visitante"
    assert filas[0]["phone"] == "3001234567"


def test_puede_pedir_las_confirmadas_sin_cerrar_de_dias_anteriores(agenda):
    # Dado citas de ayer: una confirmada, una pendiente y una ya completada.
    sin_cerrar = agendar(agenda, -1)
    agendar(agenda, -2, Cita.Estado.PENDING)
    agendar(agenda, -3, Cita.Estado.COMPLETED)
    hoy = agendar(agenda, 1)

    # Cuando pide la agenda con las vencidas, entonces solo suma la confirmada,
    # y la puede completar. Sin pedirlas, la agenda no cambia.
    filas = agenda.api.get(AGENDA, {"include_overdue": "1"}).json()
    assert [fila["id"] for fila in filas] == [sin_cerrar.pk, hoy.pk]
    assert filas[0]["can_complete"] is True
    assert [fila["id"] for fila in agenda.api.get(AGENDA).json()] == [hoy.pk]
    assert agenda.api.post(completar(sin_cerrar)).status_code == 200


def test_completar_cita_en_el_inicio_real_la_entrega_al_pos(agenda):
    # Dado una cita confirmada que empieza exactamente ahora.
    cita = agendar(agenda, 0)

    # Cuando el barbero la completa, entonces queda cobrable una sola vez.
    assert agenda.api.post(completar(cita)).status_code == 200
    cita.refresh_from_db()
    assert cita.status == Cita.Estado.COMPLETED
    cobrables = listar_citas_por_cobrar(agenda.barberia)
    assert cobrables.filter(pk=cita.pk).exists()
    assert agenda.api.post(completar(cita)).status_code == 409
    assert agenda.api.get(AGENDA).json() == []


@pytest.mark.parametrize(
    "estado,horas", [(Cita.Estado.CONFIRMED, 1), (Cita.Estado.PENDING, -0.5)]
)
def test_rechaza_estado_incompatible_o_cita_futura(agenda, estado, horas):
    cita = agendar(agenda, horas, estado)
    assert agenda.api.post(completar(cita)).status_code == 409
    cita.refresh_from_db()
    assert cita.status == estado


def test_no_ve_ni_modifica_citas_ajenas_en_ninguna_barberia(agenda, otra_barberia):
    otro = Barbero.objects.create(barberia=agenda.barberia, name="Otro")
    citas = [agendar(agenda, 0, barbero=otro)]
    citas.append(
        Cita.objects.create(
            barberia=otra_barberia.barberia,
            barber=otra_barberia.barbero,
            service=otra_barberia.servicio,
            client=agenda.cliente,
            start_at=agenda.ahora,
            end_at=agenda.ahora + timedelta(minutes=30),
            price=otra_barberia.servicio.price,
            status=Cita.Estado.CONFIRMED,
        )
    )

    assert agenda.api.get(AGENDA).json() == []
    for cita in citas:
        assert agenda.api.get(AGENDA, {"id": cita.pk}).json() == []
        assert agenda.api.get(f"/api/v1/appointments/{cita.pk}").status_code == 404
        assert agenda.api.post(completar(cita)).status_code == 404
        cita.refresh_from_db()
        assert cita.status == Cita.Estado.CONFIRMED


def test_rbac_de_lectura_y_escritura(agenda, api_de):
    cita = agendar(agenda, 0)
    for api, codigo in [(APIClient(), 401), (api_de(agenda.cliente), 403)]:
        assert api.get(AGENDA).status_code == codigo
        assert api.post(completar(cita)).status_code == codigo
    cita.refresh_from_db()
    assert cita.status == Cita.Estado.CONFIRMED


@pytest.mark.django_db(transaction=True)
def test_solo_una_solicitud_concurrente_completa_la_cita(agenda):
    cita = agendar(agenda, 0)
    inicio = Barrier(2, timeout=5)

    def solicitar():
        try:
            inicio.wait()
            completar_cita_barbero(cita_id=cita.pk, barbero=agenda.barbero)
        except EstadoCitaInvalidoError:
            return "rechazada"
        finally:
            connections.close_all()
        return "completada"

    with ThreadPoolExecutor(max_workers=2) as ejecutor:
        solicitudes = [ejecutor.submit(solicitar) for _ in range(2)]
        resultados = [solicitud.result(timeout=10) for solicitud in solicitudes]

    assert sorted(resultados) == ["completada", "rechazada"]
    cita.refresh_from_db()
    assert cita.status == Cita.Estado.COMPLETED

"""SCRUM-117 (HU-17): historial del cliente y notas internas."""

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.barberias.models import Barberia, Membresia
from apps.barberos.models import Barbero
from apps.citas.models import Cita, NotaCliente

pytestmark = pytest.mark.django_db


def historial(cliente_id):
    return f"/api/v1/barbers/me/clients/{cliente_id}/history"


def notas(cliente_id):
    return f"/api/v1/barbers/me/clients/{cliente_id}/notes"


@pytest.fixture
def ficha(escenario_cobro, make_user, api_de):
    e = escenario_cobro
    usuario = make_user("barbero")
    Membresia.objects.create(user=usuario, barberia=e.barberia)
    e.barbero.user = usuario
    e.barbero.save(update_fields=["user"])
    admin = make_user("admin", email="admin.ficha@barberflow.test")
    Membresia.objects.create(user=admin, barberia=e.barberia)
    e.usuario_barbero = usuario
    e.api = api_de(usuario)
    e.api_admin = api_de(admin)
    e.api_cliente = api_de(e.cliente)
    return e


def agendar(e, dias, estado=Cita.Estado.COMPLETED, *, barbero=None):
    barbero = barbero or e.barbero
    inicio = timezone.now() + timedelta(days=dias)
    return Cita.objects.create(
        barberia=barbero.barberia,
        barber=barbero,
        service=e.servicio,
        client=e.cliente,
        status=estado,
        start_at=inicio,
        end_at=inicio + timedelta(minutes=30),
        price=e.servicio.price,
    )


def test_el_barbero_ve_las_citas_anteriores_con_servicio_y_fecha(ficha):
    # Dado un cliente con visitas pasadas (una con un colega), una cancelada
    # y una reserva futura.
    colega = Barbero.objects.create(barberia=ficha.barberia, name="Colega")
    antigua = agendar(ficha, -20, Cita.Estado.PAID, barbero=colega)
    reciente = agendar(ficha, -3)
    agendar(ficha, -2, Cita.Estado.CANCELLED)
    agendar(ficha, 5, Cita.Estado.CONFIRMED)

    # Cuando el barbero abre la ficha.
    respuesta = ficha.api.get(historial(ficha.cliente.pk))

    # Entonces ve solo las visitas hechas, de la más reciente a la más antigua.
    assert respuesta.status_code == 200
    datos = respuesta.json()
    assert datos["client_id"] == ficha.cliente.pk
    assert datos["client_name"]
    assert [fila["id"] for fila in datos["history"]] == [reciente.pk, antigua.pk]
    assert datos["history"][0]["service_name"] == ficha.servicio.name
    assert len(datos["history"][0]["date"]) == len("2026-12-08")
    assert datos["notes"] == []


@pytest.mark.parametrize("quien", ["api", "api_admin"])
def test_barbero_y_admin_agregan_y_leen_notas(ficha, quien):
    agendar(ficha, -1)
    api = getattr(ficha, quien)

    creada = api.post(notas(ficha.cliente.pk), {"text": "  Alergia a la loción X  "})

    assert creada.status_code == 201
    assert creada.json()["text"] == "Alergia a la loción X"
    assert creada.json()["created_at"]
    leidas = ficha.api_admin.get(historial(ficha.cliente.pk)).json()["notes"]
    assert [nota["text"] for nota in leidas] == ["Alergia a la loción X"]


@pytest.mark.parametrize("texto", ["", "   ", "x" * 501])
def test_nota_vacia_o_demasiado_larga_se_rechaza(ficha, texto):
    agendar(ficha, -1)

    respuesta = ficha.api.post(notas(ficha.cliente.pk), {"text": texto})

    assert respuesta.status_code == 400
    assert not NotaCliente.objects.exists()


def test_el_cliente_nunca_ve_las_notas(ficha):
    # Dado una nota interna sobre el cliente.
    agendar(ficha, -1)
    agendar(ficha, 3, Cita.Estado.CONFIRMED)
    ficha.api.post(notas(ficha.cliente.pk), {"text": "SECRETO-INTERNO"})

    # Cuando el propio cliente intenta leer o escribir su ficha.
    assert ficha.api_cliente.get(historial(ficha.cliente.pk)).status_code == 403
    assert (
        ficha.api_cliente.post(notas(ficha.cliente.pk), {"text": "otra"}).status_code
        == 403
    )

    # Entonces tampoco aparece en lo que él sí puede consultar.
    for ruta in ("/api/v1/appointments/history", "/api/v1/payments/mine"):
        respuesta = ficha.api_cliente.get(ruta)
        assert respuesta.status_code == 200
        assert b"SECRETO-INTERNO" not in respuesta.content


def test_un_barbero_sin_citas_con_el_cliente_no_ve_su_ficha(ficha):
    colega = Barbero.objects.create(barberia=ficha.barberia, name="Colega")
    agendar(ficha, -1, barbero=colega)

    assert ficha.api.get(historial(ficha.cliente.pk)).status_code == 404
    assert ficha.api.post(notas(ficha.cliente.pk), {"text": "nota"}).status_code == 404
    # El administrador de la barbería sí.
    assert ficha.api_admin.get(historial(ficha.cliente.pk)).status_code == 200


def test_una_cita_cancelada_no_da_acceso_a_la_ficha(ficha):
    agendar(ficha, -1, Cita.Estado.CANCELLED)

    assert ficha.api.get(historial(ficha.cliente.pk)).status_code == 404


def test_otra_barberia_no_ve_historial_ni_notas(ficha, make_user, api_de):
    agendar(ficha, -1)
    ficha.api.post(notas(ficha.cliente.pk), {"text": "solo de aquí"})
    otra = Barberia.objects.create(name="Otra")
    ajeno = make_user("admin", email="ajeno@barberflow.test")
    Membresia.objects.create(user=ajeno, barberia=otra)

    assert api_de(ajeno).get(historial(ficha.cliente.pk)).status_code == 404

    # Y si el cliente también va a la otra barbería, allá no ve estas notas.
    barbero_ajeno = Barbero.objects.create(barberia=otra, name="Ajeno")
    agendar(ficha, -2, barbero=barbero_ajeno)
    datos = api_de(ajeno).get(historial(ficha.cliente.pk)).json()
    assert datos["notes"] == []
    assert len(datos["history"]) == 1


def test_la_agenda_entrega_el_id_del_cliente_con_cuenta(ficha):
    agendar(ficha, 1, Cita.Estado.CONFIRMED)
    visitante = agendar(ficha, 2, Cita.Estado.CONFIRMED)
    Cita.objects.filter(pk=visitante.pk).update(
        client=None, contact_name="Visitante", contact_phone="3001234567"
    )

    filas = ficha.api.get("/api/v1/appointments/mine").json()

    assert [fila["client_id"] for fila in filas] == [ficha.cliente.pk, None]

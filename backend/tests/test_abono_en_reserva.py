"""La reserva exige abono segun el riesgo del cliente (HU-20 / SCRUM-92).

Prueban `apps.citas.services.crear_cita` y `POST /api/v1/appointments`.
"""

from datetime import time, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest
from django.utils import timezone

from apps.barberos.models import HorarioBarbero
from apps.catalogo.models import Servicio
from apps.citas import services
from apps.citas.models import Cita
from apps.pagos.models import Abono, EstadoAbono, OrigenAbono
from apps.pagos.pasarela import PasarelaSimulada

pytestmark = pytest.mark.django_db
CITAS = "/api/v1/appointments"
VISITANTE = {"contacto_nombre": "Pedro Gomez", "contacto_celular": "3001234567"}


def simular_puntaje(monkeypatch, valor: int) -> None:
    monkeypatch.setattr(
        services,
        "recalcular_puntaje_cliente",
        lambda cliente_id: (SimpleNamespace(valor=valor), False),
    )


def servicio_de(e, precio: str) -> Servicio:
    return Servicio.objects.create(
        barberia=e.barberia,
        name=f"Servicio {precio}",
        price=Decimal(precio),
        duration_minutes=30,
    )


def sin_abono(cita: Cita) -> bool:
    return not Abono.objects.filter(cita=cita).exists()


def test_con_riesgo_alto_la_cita_queda_en_espera_de_abono(escenario_abono):
    e = escenario_abono
    cliente = e.con_riesgo()  # 3 cancelaciones tardias: 45 puntos
    antes = timezone.now()

    cita = e.reservar(cliente)

    despues = timezone.now()
    assert cita.status == Cita.Estado.AWAITING_DEPOSIT
    assert Cita.objects.get(pk=cita.pk).status == Cita.Estado.AWAITING_DEPOSIT
    abono = Abono.objects.get(cita=cita)
    assert abono.status == EstadoAbono.PENDING
    assert abono.amount == Decimal("12500")  # 50 % de $25.000
    assert abono.risk_score == 45
    assert abono.source == OrigenAbono.GATEWAY
    retencion = timedelta(minutes=15)
    assert antes + retencion <= abono.expires_at <= despues + retencion


def test_con_exactamente_30_la_reserva_se_confirma_sin_abono(escenario_abono):
    e = escenario_abono
    cliente = e.con_riesgo(cancelaciones=2)

    cita = e.reservar(cliente)

    assert cita.status == Cita.Estado.CONFIRMED
    assert sin_abono(cita)


@pytest.mark.parametrize(
    "puntaje, estado",
    [(30, Cita.Estado.CONFIRMED), (31, Cita.Estado.AWAITING_DEPOSIT)],
)
def test_el_umbral_es_estricto_30_no_exige_abono_y_31_si(
    escenario_abono, monkeypatch, puntaje, estado
):
    e = escenario_abono
    simular_puntaje(monkeypatch, puntaje)

    cita = e.reservar(e.cliente)

    assert cita.status == estado


def test_el_umbral_sale_de_la_configuracion(escenario_abono, settings):
    e = escenario_abono
    settings.SMARTGUARD_UMBRAL_RIESGO = 50
    cliente = e.con_riesgo()  # 45 puntos

    assert e.reservar(cliente).status == Cita.Estado.CONFIRMED


def test_el_porcentaje_sale_de_la_configuracion(escenario_abono, settings):
    e = escenario_abono
    settings.SMARTGUARD_PORCENTAJE_ABONO = Decimal("30")

    _, _, abono = e.retener()

    assert abono.amount == Decimal("7500")


def test_los_minutos_de_retencion_salen_de_la_configuracion(escenario_abono, settings):
    e = escenario_abono
    settings.SMARTGUARD_MINUTOS_RETENCION = 5
    antes = timezone.now()

    _, _, abono = e.retener()

    assert abono.expires_at <= timezone.now() + timedelta(minutes=5)
    assert abono.expires_at >= antes + timedelta(minutes=5)


def test_el_abono_se_redondea_al_peso_entero_con_la_mitad_hacia_arriba(
    escenario_abono,
):
    e = escenario_abono

    _, _, abono = e.retener(servicio=servicio_de(e, "33333.00"))

    assert abono.amount == Decimal("16667")  # 16666,5


def test_el_visitante_sin_cuenta_reserva_sin_abono_y_sin_pasarela(
    escenario_abono, settings
):
    e = escenario_abono
    settings.PASARELA_WEBHOOK_TOKEN = ""

    cita = e.reservar(None, **VISITANTE)

    assert cita.status == Cita.Estado.CONFIRMED
    assert sin_abono(cita)


def test_el_cliente_sin_historial_reserva_sin_abono(escenario_abono):
    e = escenario_abono

    cita = e.reservar(e.nuevo_cliente("nuevo"))

    assert cita.status == Cita.Estado.CONFIRMED
    assert sin_abono(cita)


def test_un_servicio_sin_costo_no_exige_abono_aunque_el_riesgo_sea_alto(
    escenario_abono,
):
    e = escenario_abono
    cliente = e.con_riesgo()

    cita = e.reservar(cliente, servicio=servicio_de(e, "0"))

    assert cita.status == Cita.Estado.CONFIRMED
    assert sin_abono(cita)


def test_si_la_cita_empieza_antes_de_15_minutos_la_retencion_vence_al_inicio(
    escenario_abono,
):
    e = escenario_abono
    inicio = timezone.now() + timedelta(minutes=10)

    _, _, abono = e.retener(inicio=inicio)

    assert abono.expires_at == inicio


def test_la_franja_retenida_no_se_puede_reservar(escenario_abono):
    e = escenario_abono
    inicio = e.inicio(2, 10)
    e.retener(inicio=inicio)

    with pytest.raises(services.FranjaNoDisponibleError):
        e.reservar(None, inicio=inicio, **VISITANTE)


def test_la_franja_retenida_no_aparece_libre_en_la_agenda(escenario_abono):
    e = escenario_abono
    inicio = e.inicio(2, 10)
    HorarioBarbero.objects.create(
        barbero=e.barbero,
        weekday=inicio.weekday(),
        open_time=time(9),
        close_time=time(17),
    )

    def libre() -> bool:
        slots = services.obtener_slots_libres(
            barbero=e.barbero, fecha=inicio.date(), duracion_minutos=30
        )
        return any(slot["start_at"] == inicio for slot in slots)

    assert libre()
    e.retener(inicio=inicio)
    assert not libre()


def test_sin_token_de_pasarela_la_reserva_falla_cerrada_y_no_deja_nada(
    escenario_abono, settings
):
    e = escenario_abono
    cliente = e.con_riesgo()
    settings.PASARELA_WEBHOOK_TOKEN = ""

    with pytest.raises(services.AbonoNoDisponibleError):
        e.reservar(cliente)

    assert not Cita.objects.exclude(status=Cita.Estado.CANCELLED).exists()
    assert not Abono.objects.exists()


def test_un_fallo_de_la_pasarela_deshace_toda_la_reserva(escenario_abono, monkeypatch):
    e = escenario_abono
    cliente = e.con_riesgo()

    def pasarela_caida(self, **kwargs):
        raise RuntimeError("pasarela caida")

    monkeypatch.setattr(PasarelaSimulada, "crear_cobro", pasarela_caida)

    with pytest.raises(RuntimeError):
        e.reservar(cliente)

    assert not Cita.objects.exclude(status=Cita.Estado.CANCELLED).exists()
    assert not Abono.objects.exists()


# --- Contrato de la API ----------------------------------------------------


def reservar_por_api(api_de, e, usuario, inicio=None):
    return api_de(usuario).post(
        CITAS,
        {
            "barber": e.barbero.pk,
            "service": e.servicio.pk,
            "start_at": (inicio or e.inicio(2, 10)).isoformat(),
        },
        format="json",
    )


def test_la_api_informa_el_abono_que_debe_pagar_el_cliente(escenario_abono, api_de):
    e = escenario_abono
    cliente = e.con_riesgo()

    respuesta = reservar_por_api(api_de, e, cliente)

    assert respuesta.status_code == 201, respuesta.content
    datos = respuesta.json()
    assert datos["status"] == "AWAITING_DEPOSIT"
    assert datos["deposit_required"] is True
    abono = datos["deposit"]
    assert Decimal(str(abono["amount"])) == Decimal("12500")
    assert abono["status"] == "PENDING"
    assert abono["risk_score"] == 45
    assert abono["risk_level"] == "Medio"
    assert abono["reference"].startswith("sim-")
    assert abono["expires_at"]


def test_la_api_no_incluye_abono_cuando_no_hace_falta(escenario_abono, api_de):
    e = escenario_abono
    cliente = e.con_riesgo(cancelaciones=2)

    respuesta = reservar_por_api(api_de, e, cliente)

    assert respuesta.status_code == 201, respuesta.content
    datos = respuesta.json()
    assert datos["status"] == "CONFIRMED"
    assert datos["deposit_required"] is False
    assert datos["deposit"] is None


def test_la_api_responde_503_si_la_pasarela_no_esta_configurada(
    escenario_abono, api_de, settings
):
    e = escenario_abono
    cliente = e.con_riesgo()
    settings.PASARELA_WEBHOOK_TOKEN = ""

    respuesta = reservar_por_api(api_de, e, cliente)

    assert respuesta.status_code == 503
    assert "detail" in respuesta.json()
    assert not Cita.objects.exclude(status=Cita.Estado.CANCELLED).exists()

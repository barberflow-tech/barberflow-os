"""Un cliente retiene una sola franja por barberia a la vez (HU-20 / SCRUM-92).

La regla no castiga: al pagar, ser rechazado, cancelar o vencer, el cliente puede
volver a retener de inmediato, haya sido penalizado o no. Prueban
`apps.citas.services.crear_cita` y `POST /api/v1/appointments`.
"""

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.citas import services
from apps.citas.models import Cita
from apps.pagos.models import Abono, EstadoAbono
from apps.pagos.services_abono import aplicar_resultado, expirar_abonos
from apps.puntajes.services import recalcular_puntaje_cliente

pytestmark = pytest.mark.django_db
VISITANTE = {"contacto_nombre": "Pedro Gomez", "contacto_celular": "3001234567"}


def retenciones(cliente) -> int:
    return Cita.objects.filter(
        client=cliente, status=Cita.Estado.AWAITING_DEPOSIT
    ).count()


def test_la_segunda_retencion_se_rechaza_con_los_datos_de_la_primera(escenario_abono):
    e = escenario_abono
    cliente, _, primero = e.retener(inicio=e.inicio(2, 10))

    with pytest.raises(services.RetencionActivaError) as error:
        e.reservar(cliente, inicio=e.inicio(3, 10), barbero=e.otro_barbero())

    assert error.value.referencia == primero.reference
    assert error.value.vence_en == primero.expires_at
    assert error.value.monto == primero.amount
    assert retenciones(cliente) == 1


def test_en_otra_barberia_el_cliente_puede_retener_a_la_vez(
    escenario_abono, otra_barberia
):
    e, otra = escenario_abono, otra_barberia
    cliente, _, _ = e.retener()

    cita = services.crear_cita(
        cliente=cliente,
        barberia=otra.barberia,
        barbero_id=otra.barbero.pk,
        servicio_id=otra.servicio.pk,
        inicio=e.inicio(2, 11),
    )

    assert cita.status == Cita.Estado.AWAITING_DEPOSIT
    assert retenciones(cliente) == 2


@pytest.mark.parametrize(
    "resultado", [EstadoAbono.APPROVED, EstadoAbono.REJECTED, EstadoAbono.EXPIRED]
)
def test_tras_cualquier_resultado_del_pago_puede_retener_de_nuevo(
    escenario_abono, resultado
):
    e = escenario_abono
    cliente, _, abono = e.retener(inicio=e.inicio(2, 10))
    aplicar_resultado(abono.reference, resultado)

    nueva = e.reservar(cliente, inicio=e.inicio(3, 10))

    assert nueva.status == Cita.Estado.AWAITING_DEPOSIT


def test_tras_vencer_puede_retener_de_inmediato_y_su_puntaje_no_cambia(escenario_abono):
    e = escenario_abono
    cliente, _, _ = e.retener(inicio=e.inicio(2, 10))
    antes = recalcular_puntaje_cliente(cliente.pk)[0].valor
    expirar_abonos(ahora=timezone.now() + timedelta(minutes=16))

    nueva = e.reservar(cliente, inicio=e.inicio(3, 10))

    despues = recalcular_puntaje_cliente(cliente.pk)[0].valor
    assert nueva.status == Cita.Estado.AWAITING_DEPOSIT
    assert antes == despues == 45


def test_una_retencion_vencida_sin_job_no_bloquea_al_cliente(escenario_abono):
    e = escenario_abono
    cliente, primera, abono = e.retener(inicio=e.inicio(2, 10))
    e.vencer(abono)

    nueva = e.reservar(cliente, inicio=e.inicio(3, 10))

    primera.refresh_from_db()
    assert nueva.status == Cita.Estado.AWAITING_DEPOSIT
    assert primera.status == Cita.Estado.CANCELLED
    assert primera.late_cancellation is False
    assert retenciones(cliente) == 1


def test_dos_clientes_distintos_retienen_a_la_vez(escenario_abono):
    e = escenario_abono
    otro = e.con_riesgo(e.nuevo_cliente("otro"))

    e.retener(inicio=e.inicio(2, 10))
    e.retener(cliente=otro, inicio=e.inicio(2, 12))

    assert Cita.objects.filter(status=Cita.Estado.AWAITING_DEPOSIT).count() == 2


def test_un_cliente_de_riesgo_bajo_reserva_varias_franjas_sin_limite(escenario_abono):
    e = escenario_abono
    cliente = e.con_riesgo(cancelaciones=2)  # exactamente 30

    citas = [e.reservar(cliente, inicio=e.inicio(dias, 10)) for dias in (2, 3, 4)]

    assert {cita.status for cita in citas} == {Cita.Estado.CONFIRMED}


def test_el_visitante_reserva_varias_franjas_sin_limite(escenario_abono):
    e = escenario_abono

    citas = [e.reservar(None, inicio=e.inicio(d, 10), **VISITANTE) for d in (2, 3)]

    assert {cita.status for cita in citas} == {Cita.Estado.CONFIRMED}


def test_la_api_responde_409_con_el_abono_pendiente(escenario_abono, api_de):
    e = escenario_abono
    cliente, _, primero = e.retener(inicio=e.inicio(2, 10))

    respuesta = api_de(cliente).post(
        "/api/v1/appointments",
        {
            "barber": e.otro_barbero().pk,
            "service": e.servicio.pk,
            "start_at": e.inicio(3, 10).isoformat(),
        },
        format="json",
    )

    assert respuesta.status_code == 409, respuesta.content
    datos = respuesta.json()
    assert datos["code"] == "ACTIVE_DEPOSIT_HOLD"
    assert datos["deposit"]["reference"] == primero.reference
    assert Abono.objects.count() == 1

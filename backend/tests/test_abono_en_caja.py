"""La caja descuenta el abono ya pagado (HU-11 y HU-20).

El ingreso del servicio sigue siendo el precio completo (de él salen la comisión y
las métricas), pero en caja solo se recibe el saldo: efectivo y tarjeta cuentan
lo cobrado en el mostrador y los abonos se muestran aparte.
"""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.barberos.jornada import ZONA_HORARIA_BARBERIA
from apps.finanzas import services
from apps.finanzas.models import Comision, Pago
from apps.pagos.models import Abono, EstadoAbono

pytestmark = pytest.mark.django_db

PRECIO = Decimal("25000.00")
ABONO = Decimal("12500.00")
SALDO = Decimal("12500.00")


def con_abono(cita, monto=ABONO, estado=EstadoAbono.APPROVED):
    Abono.objects.create(
        cita=cita,
        amount=monto,
        status=estado,
        reference=f"ref-{cita.pk}",
        expires_at=timezone.now() + timedelta(minutes=15),
    )
    return cita


def cobrar(escenario, cita, metodo=Pago.Metodo.CASH):
    return services.registrar_pago(
        cita_id=cita.pk,
        barberia=escenario.barberia,
        administrador=escenario.admin,
        metodo=metodo,
    )


def hoy() -> str:
    return timezone.localdate(timezone=ZONA_HORARIA_BARBERIA).isoformat()


def test_por_cobrar_informa_el_abono_y_el_saldo(escenario_cobro, api_de):
    con_abono(escenario_cobro.crear_cita())

    respuesta = api_de(escenario_cobro.admin).get("/api/v1/payments/pending")

    assert respuesta.status_code == 200
    (cita,) = respuesta.json()
    assert cita["price"] == "25000.00"
    assert cita["deposit_amount"] == "12500.00"
    assert cita["amount_due"] == "12500.00"
    assert cita["payment_status"] == "PARTIAL"


@pytest.mark.parametrize(
    "estado",
    [
        EstadoAbono.PENDING,
        EstadoAbono.REJECTED,
        EstadoAbono.EXPIRED,
        EstadoAbono.CANCELLED,
    ],
)
def test_un_abono_no_aprobado_no_se_descuenta(escenario_cobro, api_de, estado):
    cita = con_abono(escenario_cobro.crear_cita(), estado=estado)

    respuesta = api_de(escenario_cobro.admin).get("/api/v1/payments/pending")
    pago = cobrar(escenario_cobro, cita)

    (pendiente,) = respuesta.json()
    assert pendiente["deposit_amount"] == "0.00"
    assert pendiente["amount_due"] == "25000.00"
    assert pago.deposit_amount == Decimal("0")


def test_cobrar_guarda_el_abono_y_responde_lo_recibido_en_caja(escenario_cobro, api_de):
    cita = con_abono(escenario_cobro.crear_cita())

    respuesta = api_de(escenario_cobro.admin).post(
        "/api/v1/payments", {"appointment": cita.pk, "method": "CASH"}, format="json"
    )

    assert respuesta.status_code == 201
    recibo = respuesta.json()
    assert recibo["amount"] == "25000.00"
    assert recibo["deposit_amount"] == "12500.00"
    assert recibo["collected_amount"] == "12500.00"
    pago = Pago.objects.get(pk=recibo["id"])
    assert (pago.amount, pago.deposit_amount) == (PRECIO, ABONO)


def test_la_comision_se_calcula_sobre_el_precio_completo(escenario_cobro):
    escenario_cobro.barbero.commission_percent = Decimal("40.00")
    escenario_cobro.barbero.save()
    cita = con_abono(escenario_cobro.crear_cita())

    pago = cobrar(escenario_cobro, cita)

    comision = Comision.objects.get(payment=pago)
    assert comision.base_amount == PRECIO
    assert comision.commission_amount == Decimal("10000")


def test_un_abono_mayor_que_el_precio_deja_el_saldo_en_cero(escenario_cobro):
    cita = con_abono(escenario_cobro.crear_cita(), monto=Decimal("30000.00"))

    pago = cobrar(escenario_cobro, cita)

    assert pago.deposit_amount == PRECIO
    assert pago.amount == PRECIO


def test_la_base_rechaza_un_abono_mayor_que_el_pago(escenario_cobro):
    pago = cobrar(escenario_cobro, escenario_cobro.crear_cita())

    with pytest.raises(IntegrityError), transaction.atomic():
        Pago.objects.filter(pk=pago.pk).update(deposit_amount=Decimal("25000.01"))


def test_el_recibo_separa_abono_y_pago_en_caja(escenario_cobro, api_de):
    pago = cobrar(escenario_cobro, con_abono(escenario_cobro.crear_cita()))

    respuesta = api_de(escenario_cobro.cliente).get(
        f"/api/v1/payments/{pago.pk}/receipt"
    )

    assert respuesta.json()["deposit_amount"] == "12500.00"
    assert respuesta.json()["collected_amount"] == "12500.00"


def test_el_resumen_del_dia_cuenta_por_metodo_solo_lo_recibido(escenario_cobro, api_de):
    cobrar(escenario_cobro, con_abono(escenario_cobro.crear_cita()))
    cobrar(escenario_cobro, escenario_cobro.crear_cita(), Pago.Metodo.CARD)

    respuesta = api_de(escenario_cobro.admin).get(
        f"/api/v1/payments/daily-summary?date={hoy()}"
    )

    datos = respuesta.json()
    resumen = datos["summary"]
    assert resumen["total_amount"] == "50000.00"
    assert resumen["deposit_total"] == "12500.00"
    assert resumen["by_method"]["CASH"] == {"count": 1, "total": "12500.00"}
    assert resumen["by_method"]["CARD"] == {"count": 1, "total": "25000.00"}
    abonado = [t["deposit_amount"] for t in datos["transactions"]]
    assert sorted(abonado) == ["0.00", "12500.00"]


def test_el_cierre_dice_cuanto_hay_en_efectivo_tarjeta_y_abonos(
    escenario_cobro, api_de
):
    cobrar(escenario_cobro, con_abono(escenario_cobro.crear_cita()))
    cobrar(escenario_cobro, escenario_cobro.crear_cita(), Pago.Metodo.CARD)
    api = api_de(escenario_cobro.admin)

    respuesta = api.post("/api/v1/cash-closings", {"date": hoy()}, format="json")

    assert respuesta.status_code == 200
    cierre = respuesta.json()
    assert cierre["total_income"] == "50000.00"
    assert cierre["cash_total"] == "12500.00"
    assert cierre["card_total"] == "25000.00"
    assert cierre["deposit_total"] == "12500.00"
    assert api.get(f"/api/v1/cash-closings?date={hoy()}").json() == cierre

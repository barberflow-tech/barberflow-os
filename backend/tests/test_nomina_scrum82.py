"""SCRUM-82: nómina y saldo a partir de pagos y comisiones reales."""

from datetime import datetime
from decimal import Decimal

import pytest

from apps.barberias.models import Membresia
from apps.barberos.jornada import ZONA_HORARIA_BARBERIA
from apps.finanzas.models import Pago
from apps.finanzas.services import registrar_pago

pytestmark = pytest.mark.django_db
NOMINA = "/api/v1/payroll"
SALDO = "/api/v1/barbers/me/balance"


def detalle(barbero):
    return f"{NOMINA}/{barbero.pk}/commissions"


def pagar(e, momento=None):
    cita = e.crear_cita()
    return registrar_pago(
        cita_id=cita.pk,
        barberia=e.barberia,
        administrador=e.admin,
        metodo=Pago.Metodo.CASH,
        ahora=momento,
    )


def test_nomina_limita_total_y_conteo_al_periodo_local(escenario_cobro, api_de):
    # Dado pagos a ambos lados de la medianoche local y en los límites del día.
    e = escenario_cobro
    e.barbero.commission_percent = Decimal("40")
    e.barbero.save(update_fields=["commission_percent"])
    e.servicio.price = Decimal("50000")

    for dia, hora, minuto in [(1, 23, 59), (2, 0, 0), (2, 23, 59), (3, 0, 0)]:
        pagar(e, datetime(2026, 12, dia, hora, minuto, tzinfo=ZONA_HORARIA_BARBERIA))

    # Cuando se consulta un solo día, el total del periodo usa ambas fronteras.
    rango = {"from": "2026-12-02", "to": "2026-12-02"}
    api = api_de(e.admin)
    respuesta = api.get(NOMINA, rango)
    assert respuesta.status_code == 200
    (fila,) = respuesta.json()
    assert fila["barber_id"] == e.barbero.pk
    assert fila["name"] == e.barbero.name
    assert Decimal(fila["commission_percent"]) == Decimal("40")
    assert Decimal(fila["period_total"]) == Decimal("40000")
    assert fila["services_count"] == 2
    assert Decimal(fila["pending_balance"]) == Decimal("80000")
    assert len(api.get(detalle(e.barbero), rango).json()) == 2


def test_saldo_propio_refleja_pago_y_conserva_porcentaje_historico(
    escenario_cobro, api_de, make_user
):
    e = escenario_cobro
    usuario = make_user("barbero")
    Membresia.objects.create(user=usuario, barberia=e.barberia)
    e.barbero.user = usuario
    e.barbero.commission_percent = Decimal("40")
    e.barbero.save(update_fields=["user", "commission_percent"])
    e.servicio.price = Decimal("50000")
    pago = pagar(e)
    e.barbero.commission_percent = Decimal("60")
    e.barbero.save(update_fields=["commission_percent"])

    respuesta = api_de(usuario).get(SALDO)
    assert respuesta.status_code == 200
    saldo = respuesta.json()
    assert Decimal(saldo["pending_balance"]) == Decimal("20000")
    (comision,) = saldo["commissions"]
    assert Decimal(comision["percent"]) == Decimal("40")
    assert Decimal(comision["amount"]) == Decimal("20000")
    assert Decimal(comision["base_amount"]) == Decimal("50000")
    assert comision["service_name"] == pago.service_name
    assert comision["client_name"] == pago.client_name
    assert api_de(e.admin).get(detalle(e.barbero)).json() == [comision]


def test_barbero_no_puede_consultar_detalle_ajeno(
    escenario_cobro, otra_barberia, api_de, make_user
):
    e = escenario_cobro
    barbero = make_user("barbero")
    Membresia.objects.create(user=barbero, barberia=e.barberia)
    e.barbero.user = barbero
    e.barbero.save(update_fields=["user"])

    assert api_de(barbero).get(detalle(otra_barberia.barbero)).status_code == 403
    assert api_de(e.admin).get(detalle(otra_barberia.barbero)).status_code == 404
    respuesta = api_de(e.admin).get(NOMINA)
    assert respuesta.status_code == 200
    assert [fila["barber_id"] for fila in respuesta.json()] == [e.barbero.pk]


@pytest.mark.parametrize(
    "rango",
    [{"from": "2026-12-03", "to": "2026-12-02"}, {"to": "fecha-invalida"}],
)
def test_nomina_y_detalle_rechazan_fechas_invalidas(escenario_cobro, api_de, rango):
    e = escenario_cobro
    api = api_de(e.admin)
    assert api.get(NOMINA, rango).status_code == 400
    assert api.get(detalle(e.barbero), rango).status_code == 400

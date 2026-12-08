"""SCRUM-110 (HU-15): consultar y confirmar el cierre de caja por la API."""

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.barberias.models import Barberia, Membresia
from apps.barberos.jornada import ZONA_HORARIA_BARBERIA
from apps.citas.models import Cita
from apps.finanzas.models import CierreCaja, Pago
from apps.finanzas.services import registrar_pago, saldo_pendiente

pytestmark = pytest.mark.django_db
CIERRES = "/api/v1/cash-closings"


def hoy():
    return timezone.localdate(timezone=ZONA_HORARIA_BARBERIA)


@pytest.fixture
def caja(escenario_cobro, make_user, api_de):
    e = escenario_cobro
    e.barbero.commission_percent = 40
    e.barbero.save(update_fields=["commission_percent"])
    e.admin_caja = make_user("admin", email="admin.cierre@barberflow.test")
    Membresia.objects.create(user=e.admin_caja, barberia=e.barberia)
    e.api = api_de(e.admin_caja)
    return e


def cobrar(e, hora=10):
    inicio = timezone.now().replace(hour=hora, minute=0) - timedelta(days=1)
    cita = Cita.objects.create(
        barberia=e.barberia,
        barber=e.barbero,
        service=e.servicio,
        client=e.cliente,
        status=Cita.Estado.COMPLETED,
        start_at=inicio,
        end_at=inicio + timedelta(minutes=30),
        price=e.servicio.price,
    )
    return registrar_pago(
        cita_id=cita.pk,
        barberia=e.barberia,
        administrador=e.admin_caja,
        metodo=Pago.Metodo.CASH,
    )


def test_confirmar_el_cierre_deja_el_saldo_del_barbero_en_cero(caja):
    # Dado un cobro de hoy con comisión pendiente.
    pago = cobrar(caja)
    assert saldo_pendiente(caja.barbero) > 0

    # Cuando el administrador confirma el cierre.
    respuesta = caja.api.post(CIERRES, {"date": hoy().isoformat()})

    # Entonces recibe las cifras del reporte y el saldo queda en cero.
    assert respuesta.status_code == 200
    datos = respuesta.json()
    assert datos["date"] == hoy().isoformat()
    assert datos["total_income"] == f"{pago.amount:.2f}"
    assert datos["total_transactions"] == 1
    assert datos["barbershop_name"] == caja.barberia.name
    assert datos["closed_by_name"]
    assert datos["closed_at"]
    [fila] = datos["commissions_by_barber"]
    assert fila["barber_name"] == caja.barbero.name
    assert fila["amount"] == datos["total_commissions"]
    assert saldo_pendiente(caja.barbero) == 0


def test_consultar_devuelve_el_mismo_reporte_y_repetir_no_duplica(caja):
    cobrar(caja)
    assert caja.api.get(CIERRES, {"date": hoy().isoformat()}).status_code == 404

    primero = caja.api.post(CIERRES, {"date": hoy().isoformat()}).json()
    repetido = caja.api.post(CIERRES, {"date": hoy().isoformat()}).json()
    consultado = caja.api.get(CIERRES, {"date": hoy().isoformat()})

    assert consultado.status_code == 200
    assert primero == repetido == consultado.json()
    assert CierreCaja.objects.count() == 1


def test_un_dia_sin_cobros_no_se_puede_cerrar(caja):
    respuesta = caja.api.post(CIERRES, {"date": hoy().isoformat()})

    assert respuesta.status_code == 409
    assert respuesta.json()["code"] == "cash_day_without_payments"
    assert not CierreCaja.objects.exists()


@pytest.mark.parametrize("cuerpo", [{}, {"date": "ayer"}])
def test_fecha_ausente_o_invalida_se_rechaza(caja, cuerpo):
    assert caja.api.post(CIERRES, cuerpo).status_code == 400
    assert caja.api.get(CIERRES, cuerpo).status_code == 400


def test_un_dia_futuro_no_se_puede_cerrar(caja):
    manana = (hoy() + timedelta(days=1)).isoformat()

    assert caja.api.post(CIERRES, {"date": manana}).status_code == 400


def test_otra_barberia_no_ve_el_cierre(caja, make_user, api_de):
    cobrar(caja)
    caja.api.post(CIERRES, {"date": hoy().isoformat()})
    ajeno = make_user("admin", email="ajeno.cierre@barberflow.test")
    Membresia.objects.create(user=ajeno, barberia=Barberia.objects.create(name="Otra"))

    assert api_de(ajeno).get(CIERRES, {"date": hoy().isoformat()}).status_code == 404

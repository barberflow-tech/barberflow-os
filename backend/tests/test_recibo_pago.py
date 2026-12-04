"""Recibo de un pago (HU-11 / SCRUM-76): GET /api/v1/payments/{id}/receipt.

Lo ven el administrador de la barberia y el cliente dueño de la cita; nadie mas.
"""

from decimal import Decimal

import pytest

from apps.finanzas import services
from apps.finanzas.models import Pago

pytestmark = pytest.mark.django_db


def url_recibo(pago) -> str:
    return f"/api/v1/payments/{pago.pk}/receipt"


def cobrar(escenario, cita):
    return services.registrar_pago(
        cita_id=cita.pk,
        barberia=escenario.barberia,
        administrador=escenario.admin,
        metodo=Pago.Metodo.CARD,
        referencia="VOUCHER-123",
    )


@pytest.fixture
def pago(escenario_cobro):
    return cobrar(escenario_cobro, escenario_cobro.crear_cita())


@pytest.mark.parametrize(
    "numero,esperado",
    [(1, "R-000001"), (123, "R-000123"), (999999, "R-999999"), (1234567, "R-1234567")],
)
def test_formatear_el_codigo_del_recibo(numero, esperado):
    assert services.formatear_codigo_recibo(numero) == esperado


def test_el_administrador_ve_el_recibo_completo(escenario_cobro, api_de, pago):
    respuesta = api_de(escenario_cobro.admin).get(url_recibo(pago))

    assert respuesta.status_code == 200, respuesta.content
    datos = respuesta.json()
    assert datos["id"] == pago.pk
    assert datos["receipt_code"] == "R-000001"
    assert datos["barberia_name"] == escenario_cobro.barberia.name
    assert datos["client_name"] == escenario_cobro.cliente.email
    assert datos["service_name"] == "Corte Clasico"
    assert datos["barber_name"] == "Juan"
    assert datos["amount"] == "25000.00"
    assert datos["method"] == "CARD"
    assert datos["payment_status"] == "PAID"
    assert datos["paid_at"]


def test_el_recibo_no_expone_la_referencia_ni_quien_cobro(
    escenario_cobro, api_de, pago
):
    datos = api_de(escenario_cobro.admin).get(url_recibo(pago)).json()

    assert "card_reference" not in datos
    assert "collected_by" not in datos


def test_el_cliente_dueno_ve_su_recibo(escenario_cobro, api_de, pago):
    respuesta = api_de(escenario_cobro.cliente).get(url_recibo(pago))

    assert respuesta.status_code == 200


def test_el_dueno_ve_su_recibo_aunque_sea_barbero(escenario_cobro, api_de, make_user):
    barbero_cliente = make_user("barbero", email="barbero-cliente@barberflow.test")
    cita = escenario_cobro.crear_cita(cliente=barbero_cliente)
    pago = cobrar(escenario_cobro, cita)

    respuesta = api_de(barbero_cliente).get(url_recibo(pago))

    assert respuesta.status_code == 200


def test_otro_cliente_no_ve_un_recibo_ajeno(escenario_cobro, api_de, make_user, pago):
    otro = make_user("cliente", email="otro-cliente@barberflow.test")

    respuesta = api_de(otro).get(url_recibo(pago))

    assert respuesta.status_code == 403


def test_un_barbero_que_no_es_el_cliente_recibe_403(
    escenario_cobro, api_de, make_user, pago
):
    barbero = make_user("barbero", email="barbero-ajeno@barberflow.test")

    respuesta = api_de(barbero).get(url_recibo(pago))

    assert respuesta.status_code == 403


def test_un_administrador_de_otra_barberia_recibe_404(otra_barberia, api_de, pago):
    respuesta = api_de(otra_barberia.admin).get(url_recibo(pago))

    assert respuesta.status_code == 404


def test_sin_sesion_el_recibo_devuelve_401(api_de, pago):
    respuesta = api_de().get(url_recibo(pago))

    assert respuesta.status_code == 401


def test_recibo_inexistente_devuelve_404(escenario_cobro, api_de):
    respuesta = api_de(escenario_cobro.admin).get("/api/v1/payments/999999/receipt")

    assert respuesta.status_code == 404


def test_el_recibo_de_un_visitante_lo_ve_el_administrador(escenario_cobro, api_de):
    cita = escenario_cobro.crear_cita(visitante=True)
    pago = cobrar(escenario_cobro, cita)

    respuesta = api_de(escenario_cobro.admin).get(url_recibo(pago))

    assert respuesta.status_code == 200
    assert respuesta.json()["client_name"] == "Visitante Uno"


def test_el_recibo_no_cambia_si_se_edita_el_catalogo(escenario_cobro, api_de, pago):
    escenario_cobro.servicio.name = "Corte Premium"
    escenario_cobro.servicio.price = Decimal("99000.00")
    escenario_cobro.servicio.save()
    escenario_cobro.barbero.name = "Otro Nombre"
    escenario_cobro.barbero.save()

    datos = api_de(escenario_cobro.admin).get(url_recibo(pago)).json()

    assert datos["service_name"] == "Corte Clasico"
    assert datos["barber_name"] == "Juan"
    assert datos["amount"] == "25000.00"

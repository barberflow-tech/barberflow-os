"""El cliente consulta y paga su abono en la pasarela de pruebas (HU-20, SCRUM-95).

GET /api/v1/deposits/{reference} y POST /api/v1/deposits/{reference}/pay, solo
para el dueno de la cita, y la retencion visible en «Mis citas».
"""

import pytest
from rest_framework.test import APIClient

from apps.citas.models import Cita
from apps.pagos.models import EstadoAbono
from apps.puntajes.services import recalcular_puntaje_cliente

pytestmark = pytest.mark.django_db

MIS_CITAS = "/api/v1/appointments"


def _api(usuario=None) -> APIClient:
    api = APIClient()
    if usuario is not None:
        api.force_authenticate(usuario)
    return api


def _ver(usuario, referencia):
    return _api(usuario).get(f"/api/v1/deposits/{referencia}")


def _pagar(usuario, referencia, resultado):
    return _api(usuario).post(
        f"/api/v1/deposits/{referencia}/pay", {"result": resultado}, format="json"
    )


def _mias(usuario) -> list[dict]:
    return _api(usuario).get(MIS_CITAS).json()


def test_aprobar_el_pago_confirma_la_cita_y_se_ve_en_mis_citas(escenario_abono):
    # Dado un cliente de alto riesgo con su franja retenida
    cliente, cita, abono = escenario_abono.retener()

    # Cuando paga el abono de prueba
    respuesta = _pagar(cliente, abono.reference, "APPROVED")

    # Entonces la cita queda confirmada y visible en su perfil
    assert respuesta.status_code == 200
    assert respuesta.json()["status"] == "APPROVED"
    cita.refresh_from_db()
    assert cita.status == Cita.Estado.CONFIRMED
    [fila] = [c for c in _mias(cliente) if c["id"] == cita.pk]
    assert fila["status"] == "CONFIRMED"
    assert fila["deposit"] is None


@pytest.mark.parametrize(
    "resultado,estado_abono",
    [("REJECTED", EstadoAbono.REJECTED), ("CANCELLED", EstadoAbono.CANCELLED)],
)
def test_pago_no_aprobado_libera_la_franja_sin_penalizar(
    escenario_abono, resultado, estado_abono
):
    cliente, cita, abono = escenario_abono.retener()
    antes = recalcular_puntaje_cliente(cliente.pk)[0].valor

    respuesta = _pagar(cliente, abono.reference, resultado)

    assert respuesta.status_code == 200
    assert respuesta.json()["status"] == estado_abono
    cita.refresh_from_db()
    assert cita.status == Cita.Estado.CANCELLED
    assert cita.late_cancellation is False
    assert recalcular_puntaje_cliente(cliente.pk)[0].valor == antes


@pytest.mark.parametrize("repeticion", ["APPROVED", "REJECTED", "CANCELLED"])
def test_un_abono_cerrado_no_cambia_con_otro_intento(escenario_abono, repeticion):
    cliente, cita, abono = escenario_abono.retener()
    _pagar(cliente, abono.reference, "APPROVED")

    respuesta = _pagar(cliente, abono.reference, repeticion)

    assert respuesta.status_code == 200
    assert respuesta.json()["status"] == "APPROVED"
    cita.refresh_from_db()
    assert cita.status == Cita.Estado.CONFIRMED


def test_pagar_despues_del_plazo_deja_el_abono_expirado(escenario_abono):
    cliente, cita, abono = escenario_abono.retener()
    escenario_abono.vencer(abono)

    respuesta = _pagar(cliente, abono.reference, "APPROVED")

    assert respuesta.json()["status"] == "EXPIRED"
    cita.refresh_from_db()
    assert cita.status == Cita.Estado.CANCELLED


def test_el_dueno_consulta_el_estado_de_su_abono(escenario_abono):
    cliente, _, abono = escenario_abono.retener()

    respuesta = _ver(cliente, abono.reference)

    assert respuesta.status_code == 200
    assert respuesta.json()["status"] == "PENDING"
    assert respuesta.json()["reference"] == abono.reference


def test_otro_cliente_no_ve_ni_paga_un_abono_ajeno(escenario_abono):
    _, cita, abono = escenario_abono.retener()
    intruso = escenario_abono.nuevo_cliente("intruso")

    assert _ver(intruso, abono.reference).status_code == 404
    assert _pagar(intruso, abono.reference, "APPROVED").status_code == 404
    cita.refresh_from_db()
    assert cita.status == Cita.Estado.AWAITING_DEPOSIT


def test_sin_sesion_no_se_consulta_ni_se_paga(escenario_abono):
    _, _, abono = escenario_abono.retener()

    assert _ver(None, abono.reference).status_code == 401
    assert _pagar(None, abono.reference, "APPROVED").status_code == 401


def test_sin_pasarela_configurada_no_se_puede_pagar(escenario_abono, settings):
    cliente, cita, abono = escenario_abono.retener()
    settings.PASARELA_WEBHOOK_TOKEN = ""

    assert _pagar(cliente, abono.reference, "APPROVED").status_code == 503
    cita.refresh_from_db()
    assert cita.status == Cita.Estado.AWAITING_DEPOSIT


@pytest.mark.parametrize("resultado", ["EXPIRED", "PENDING", "", None])
def test_un_resultado_no_admitido_se_rechaza(escenario_abono, resultado):
    cliente, _, abono = escenario_abono.retener()

    assert _pagar(cliente, abono.reference, resultado).status_code == 400


def test_la_retencion_vigente_aparece_en_mis_citas_con_su_abono(escenario_abono):
    # Dado un cliente que cerro la pantalla de pago
    cliente, cita, abono = escenario_abono.retener()

    # Cuando consulta «Mis citas»
    [fila] = [c for c in _mias(cliente) if c["id"] == cita.pk]

    # Entonces puede retomar el pago
    assert fila["status"] == "AWAITING_DEPOSIT"
    assert fila["deposit"]["reference"] == abono.reference
    assert fila["deposit"]["status"] == "PENDING"


def test_la_retencion_vencida_no_aparece_en_mis_citas(escenario_abono):
    cliente, cita, abono = escenario_abono.retener()
    escenario_abono.vencer(abono)

    assert cita.pk not in [c["id"] for c in _mias(cliente)]

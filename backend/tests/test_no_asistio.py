"""HU-07: el barbero marca que el cliente no se presentó."""

import pytest
from rest_framework.test import APIClient

from apps.barberos.models import Barbero
from apps.citas.models import Cita
from apps.finanzas.services import listar_citas_por_cobrar
from apps.puntajes.models import PuntajeCliente
from tests.test_agenda_barbero import AGENDA, agenda, agendar  # noqa: F401

pytestmark = pytest.mark.django_db


def no_asistio(cita):
    return f"/api/v1/appointments/{cita.pk}/no-show"


def test_marcar_la_inasistencia_la_saca_de_agenda_y_caja_y_sube_el_riesgo(
    agenda, django_capture_on_commit_callbacks  # noqa: F811
):
    # Dado una cita confirmada cuya hora ya llegó.
    cita = agendar(agenda, -0.5)

    # Cuando el barbero marca que el cliente no asistió.
    with django_capture_on_commit_callbacks(execute=True):
        respuesta = agenda.api.post(no_asistio(cita))

    # Entonces queda como inasistencia: no se cobra y cuenta para el riesgo.
    assert respuesta.status_code == 200
    assert respuesta.json() == {"id": cita.pk, "status": "NO_SHOW"}
    cita.refresh_from_db()
    assert cita.status == Cita.Estado.NO_SHOW
    assert agenda.api.get(AGENDA).json() == []
    assert not listar_citas_por_cobrar(agenda.barberia).filter(pk=cita.pk).exists()
    puntaje = PuntajeCliente.objects.get(cliente=agenda.cliente, barberia=None)
    assert puntaje.valor == 25


@pytest.mark.parametrize(
    "estado,horas",
    [
        (Cita.Estado.CONFIRMED, 1),
        (Cita.Estado.PENDING, -0.5),
        (Cita.Estado.COMPLETED, -0.5),
        (Cita.Estado.NO_SHOW, -0.5),
    ],
)
def test_solo_se_marca_una_cita_confirmada_que_ya_inicio(
    agenda, estado, horas  # noqa: F811
):
    cita = agendar(agenda, horas, estado)

    assert agenda.api.post(no_asistio(cita)).status_code == 409
    cita.refresh_from_db()
    assert cita.status == estado


def test_no_se_marca_la_cita_de_otro_barbero(agenda):  # noqa: F811
    otro = Barbero.objects.create(barberia=agenda.barberia, name="Otro")
    cita = agendar(agenda, -1, barbero=otro)

    assert agenda.api.post(no_asistio(cita)).status_code == 404
    cita.refresh_from_db()
    assert cita.status == Cita.Estado.CONFIRMED


def test_solo_el_barbero_puede_marcarla(agenda, api_de):  # noqa: F811
    cita = agendar(agenda, 0)

    for api, codigo in [(APIClient(), 401), (api_de(agenda.cliente), 403)]:
        assert api.post(no_asistio(cita)).status_code == codigo
    cita.refresh_from_db()
    assert cita.status == Cita.Estado.CONFIRMED

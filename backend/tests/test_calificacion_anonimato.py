"""Anonimato de las calificaciones (HU-19 / SCRUM-99).

Dado un barbero, cuando consulta su reputacion, entonces no ve quien califico.
Lo mismo vale para el listado del administrador: ninguna respuesta de lectura
expone al cliente, la cita ni la hora.
"""

import pytest

pytestmark = pytest.mark.django_db

MI_REPUTACION = "/api/v1/barbers/me/score"
LISTADO = "/api/v1/scores/barbers"
CAMPOS_DE_UNA_RECIENTE = {"stars", "comment", "date"}
CAMPOS_PROHIBIDOS = {
    "client",
    "customer",
    "client_id",
    "appointment",
    "email",
    "name_client",
}


def claves_de(valor) -> set[str]:
    """Todas las claves de un JSON, a cualquier profundidad."""
    if isinstance(valor, dict):
        return set(valor) | {c for v in valor.values() for c in claves_de(v)}
    if isinstance(valor, list):
        return {c for v in valor for c in claves_de(v)}
    return set()


@pytest.fixture
def con_notas(escenario_calificacion):
    e = escenario_calificacion
    e.con_notas([5, 4, 5, 3, 5, 4])
    return e


def test_las_recientes_del_barbero_solo_traen_estrellas_comentario_y_fecha(
    con_notas, api_de
):
    datos = api_de(con_notas.barbero_user).get(MI_REPUTACION).json()

    assert datos["recent_ratings"]
    for reciente in datos["recent_ratings"]:
        assert set(reciente) == CAMPOS_DE_UNA_RECIENTE


def test_las_recientes_del_administrador_tienen_el_mismo_formato(con_notas, api_de):
    datos = api_de(con_notas.admin).get(LISTADO).json()

    recientes = [r for barbero in datos for r in barbero["recent_ratings"]]
    assert recientes
    assert all(set(r) == CAMPOS_DE_UNA_RECIENTE for r in recientes)


@pytest.mark.parametrize(
    "ruta, rol", [(MI_REPUTACION, "barbero_user"), (LISTADO, "admin")]
)
def test_ninguna_lectura_expone_al_cliente(con_notas, api_de, ruta, rol):
    respuesta = api_de(getattr(con_notas, rol)).get(ruta)

    assert claves_de(respuesta.json()) & CAMPOS_PROHIBIDOS == set()
    assert con_notas.cliente.email not in respuesta.content.decode()


def test_la_respuesta_al_calificar_solo_la_ve_su_autor_y_no_trae_al_barbero(
    escenario_calificacion, api_de
):
    e = escenario_calificacion

    respuesta = api_de(e.cliente).post(
        f"/api/v1/appointments/{e.cita().pk}/rating", {"stars": 5}, format="json"
    )

    assert claves_de(respuesta.json()) == {
        "appointment",
        "stars",
        "comment",
        "created_at",
    }

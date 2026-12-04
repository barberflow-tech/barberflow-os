"""Reputacion del barbero por la API (HU-19 / SCRUM-99).

Prueban `GET /api/v1/barbers/me/score` (el barbero) y
`GET /api/v1/scores/barbers` (el administrador, solo su barberia).
"""

import pytest

pytestmark = pytest.mark.django_db

MI_REPUTACION = "/api/v1/barbers/me/score"
LISTADO = "/api/v1/scores/barbers"
SIN_CALIFICACIONES = "Sin suficientes calificaciones"
OCHO_NOTAS = [5, 5, 4, 4, 5, 3, 5, 4]  # promedio 4,375: puntaje 76


def mi_reputacion(api_de, e):
    return api_de(e.barbero_user).get(MI_REPUTACION).json()


def listado(api_de, usuario):
    return api_de(usuario).get(LISTADO)


def de_barbero(datos: list[dict], barbero) -> dict:
    return next(d for d in datos if d["barber_id"] == barbero.pk)


# --- GET /barbers/me/score --------------------------------------------------


def test_un_barbero_sin_calificaciones_ve_sin_suficientes(
    escenario_calificacion, api_de
):
    e = escenario_calificacion

    datos = mi_reputacion(api_de, e)

    assert datos["barber_id"] == e.barbero.pk
    assert datos["score"] is None
    assert datos["level"] == SIN_CALIFICACIONES
    assert datos["average"] is None
    assert datos["ratings_count"] == 0
    assert datos["recent_ratings"] == []


def test_con_cuatro_calificaciones_sigue_sin_mostrar_resultado(
    escenario_calificacion, api_de
):
    e = escenario_calificacion
    e.con_notas([5, 5, 5, 5])

    datos = mi_reputacion(api_de, e)

    assert datos["level"] == SIN_CALIFICACIONES
    assert (datos["score"], datos["average"]) == (None, None)
    assert datos["ratings_count"] == 4
    assert datos["recent_ratings"] == []


def test_con_ocho_calificaciones_ve_puntaje_nivel_y_promedio(
    escenario_calificacion, api_de
):
    e = escenario_calificacion
    e.con_notas(OCHO_NOTAS)

    datos = mi_reputacion(api_de, e)

    assert datos["score"] == 76
    assert datos["level"] == "Excelente"
    assert datos["average"] == "4.38"
    assert datos["ratings_count"] == 8


def test_las_recientes_van_de_la_mas_nueva_a_la_mas_antigua_con_tope_de_diez(
    escenario_calificacion, api_de
):
    e = escenario_calificacion
    e.con_notas([5] * 12)

    recientes = mi_reputacion(api_de, e)["recent_ratings"]

    assert len(recientes) == 10
    assert [r["comment"] for r in recientes[:2]] == ["nota-11", "nota-10"]


def test_solo_cuentan_las_calificaciones_del_propio_barbero(
    escenario_calificacion, api_de
):
    e = escenario_calificacion
    e.con_notas([5] * 5)
    e.con_notas([1] * 5, barbero=e.otro_barbero())

    datos = mi_reputacion(api_de, e)

    assert (datos["score"], datos["ratings_count"]) == (81, 5)


def test_calificar_por_la_api_recalcula_la_reputacion(escenario_calificacion, api_de):
    e = escenario_calificacion
    e.con_notas([5] * 4)
    assert mi_reputacion(api_de, e)["score"] is None

    api_de(e.cliente).post(
        f"/api/v1/appointments/{e.cita().pk}/rating", {"stars": 5}, format="json"
    )

    datos = mi_reputacion(api_de, e)
    assert (datos["score"], datos["level"], datos["ratings_count"]) == (
        81,
        "Excelente",
        5,
    )


def test_un_barbero_sin_cuenta_vinculada_recibe_403(
    escenario_calificacion, api_de, make_user
):
    sin_vinculo = make_user("barbero", email="sin-vinculo@barberflow.test")

    respuesta = api_de(sin_vinculo).get(MI_REPUTACION)

    assert respuesta.status_code == 403


def test_un_barbero_inactivo_recibe_403(escenario_calificacion, api_de):
    e = escenario_calificacion
    e.barbero.is_active = False
    e.barbero.save(update_fields=["is_active"])

    respuesta = api_de(e.barbero_user).get(MI_REPUTACION)

    assert respuesta.status_code == 403


# --- GET /scores/barbers ----------------------------------------------------


def test_el_administrador_ve_a_cada_barbero_activo_de_su_barberia(
    escenario_calificacion, api_de
):
    e = escenario_calificacion
    con_notas = e.otro_barbero("Zacarias")
    e.con_notas(OCHO_NOTAS, barbero=con_notas)

    respuesta = listado(api_de, e.admin)

    assert respuesta.status_code == 200
    datos = respuesta.json()
    assert [d["name"] for d in datos] == ["Juan", "Zacarias"]
    assert de_barbero(datos, e.barbero)["score"] is None
    assert de_barbero(datos, con_notas)["score"] == 76
    assert de_barbero(datos, con_notas)["average"] == "4.38"


def test_el_listado_trae_el_mismo_contrato_que_la_reputacion_propia(
    escenario_calificacion, api_de
):
    e = escenario_calificacion
    e.con_notas([4] * 5)

    datos = listado(api_de, e.admin).json()

    assert set(datos[0]) == {
        "barber_id",
        "name",
        "score",
        "level",
        "average",
        "ratings_count",
        "recent_ratings",
    }
    assert datos[0] == mi_reputacion(api_de, e)


def test_el_listado_deja_fuera_a_los_barberos_inactivos(escenario_calificacion, api_de):
    e = escenario_calificacion
    inactivo = e.otro_barbero("Inactivo", activo=False)
    e.con_notas([5] * 5, barbero=inactivo)

    datos = listado(api_de, e.admin).json()

    assert inactivo.pk not in [d["barber_id"] for d in datos]


def test_el_listado_no_incluye_barberos_de_otra_barberia(
    escenario_calificacion, otra_barberia, api_de
):
    e = escenario_calificacion
    e.con_notas([5] * 5, barberia=otra_barberia.barberia, barbero=otra_barberia.barbero)

    datos = listado(api_de, e.admin).json()

    assert otra_barberia.barbero.pk not in [d["barber_id"] for d in datos]


def test_el_listado_oculta_las_recientes_con_menos_de_cinco_notas(
    escenario_calificacion, api_de
):
    e = escenario_calificacion
    e.con_notas([5, 4, 3])

    barbero = de_barbero(listado(api_de, e.admin).json(), e.barbero)

    assert barbero["ratings_count"] == 3
    assert barbero["recent_ratings"] == []


def test_un_administrador_sin_barberia_recibe_403(
    escenario_calificacion, api_de, make_user
):
    sin_barberia = make_user("admin", email="sin-barberia@barberflow.test")

    respuesta = listado(api_de, sin_barberia)

    assert respuesta.status_code == 403

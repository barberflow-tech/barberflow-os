"""Rating público del barbero en GET /api/v1/barbers (HU-18 / SCRUM-120).

Cualquier visitante ve el promedio solo con 5 calificaciones o más; con menos no se
publica ningún número, ni un cero. Nunca se publican clientes, comentarios ni datos
financieros.
"""

from decimal import Decimal

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from apps.calificaciones.reputacion import resumir_rating_publico

BARBEROS = "/api/v1/barbers"

SIN_MUESTRA = {
    "average": None,
    "count": None,
    "minimum_required": 5,
    "is_sufficient": False,
}


def rating_de(api_de, barbero) -> dict:
    barberos = api_de().get(BARBEROS).data
    return next(b for b in barberos if b["id"] == barbero.pk)["rating"]


def consultas_de_la_lista(api_de) -> int:
    with CaptureQueriesContext(connection) as capturadas:
        api_de().get(BARBEROS)
    return len(capturadas)


# --- Reglas puras ------------------------------------------------------------


@pytest.mark.parametrize(
    "cantidad, suma, promedio",
    [(5, 21, "4.20"), (10, 41, "4.10"), (8, 37, "4.63"), (5, 25, "5.00")],
)
def test_con_cinco_notas_o_mas_se_publica_el_promedio(cantidad, suma, promedio):
    rating = resumir_rating_publico(cantidad, suma)

    assert rating["average"] == Decimal(promedio)
    assert rating["count"] == cantidad
    assert rating["is_sufficient"] is True


@pytest.mark.parametrize("cantidad, suma", [(0, 0), (1, 5), (4, 18)])
def test_con_menos_de_cinco_notas_no_se_publica_nada(cantidad, suma):
    assert resumir_rating_publico(cantidad, suma) == SIN_MUESTRA


# --- Caso 6: menos de 5 calificaciones ---------------------------------------


def test_con_cuatro_calificaciones_no_se_publica_el_promedio(
    escenario_calificacion, api_de
):
    e = escenario_calificacion
    e.con_notas([5, 5, 5, 5])

    assert rating_de(api_de, e.barbero) == SIN_MUESTRA


# --- Caso 7: exactamente 5 calificaciones ------------------------------------


def test_con_exactamente_cinco_calificaciones_se_publica_el_promedio(
    escenario_calificacion, api_de
):
    e = escenario_calificacion
    e.con_notas([5, 5, 5, 5, 5])

    assert rating_de(api_de, e.barbero) == {
        "average": "5.00",
        "count": 5,
        "minimum_required": 5,
        "is_sufficient": True,
    }


# --- Caso 8: más de 5 calificaciones -----------------------------------------


def test_con_diez_calificaciones_el_promedio_es_correcto(
    escenario_calificacion, api_de
):
    e = escenario_calificacion
    e.con_notas([5, 5, 4, 4, 4, 4, 4, 3, 3, 5])

    rating = rating_de(api_de, e.barbero)

    assert (rating["average"], rating["count"]) == ("4.10", 10)


def test_el_promedio_redondea_la_mitad_hacia_arriba(escenario_calificacion, api_de):
    e = escenario_calificacion
    e.con_notas([5, 5, 5, 5, 5, 4, 4, 4])  # 37 / 8 = 4.625

    assert rating_de(api_de, e.barbero)["average"] == "4.63"


# --- Caso 9: promedio 5, 4, 5, 3, 4 ------------------------------------------


def test_cinco_cuatro_cinco_tres_cuatro_promedian_cuatro_punto_dos(
    escenario_calificacion, api_de
):
    e = escenario_calificacion
    e.con_notas([5, 4, 5, 3, 4])

    assert Decimal(rating_de(api_de, e.barbero)["average"]) == Decimal("4.2")


# --- Caso 10: sin calificaciones ---------------------------------------------


def test_sin_calificaciones_no_se_publica_ni_un_cero(escenario_calificacion, api_de):
    e = escenario_calificacion

    rating = rating_de(api_de, e.barbero)

    assert rating == SIN_MUESTRA
    assert rating["average"] is None


# --- Cálculo ------------------------------------------------------------------


def test_la_calificacion_nueva_cuenta_en_la_lectura_siguiente(
    escenario_calificacion, api_de
):
    e = escenario_calificacion
    e.con_notas([5, 5, 5, 5, 5])
    assert rating_de(api_de, e.barbero)["average"] == "5.00"

    e.con_notas([1])

    rating = rating_de(api_de, e.barbero)
    assert (rating["average"], rating["count"]) == ("4.33", 6)


def test_las_notas_de_otro_barbero_no_se_mezclan(escenario_calificacion, api_de):
    e = escenario_calificacion
    otro = e.otro_barbero("Pedro")
    e.con_notas([1, 1, 1, 1, 1], barbero=otro)
    e.con_notas([5, 5, 5, 5, 5])

    assert rating_de(api_de, e.barbero)["average"] == "5.00"
    assert rating_de(api_de, otro)["average"] == "1.00"


def test_la_lista_hace_las_mismas_consultas_con_uno_o_con_varios_barberos(
    escenario_calificacion, api_de
):
    e = escenario_calificacion
    e.con_notas([5, 5, 5, 5, 5])
    con_uno = consultas_de_la_lista(api_de)

    for nombre in ("Pedro", "Luis", "Mario"):
        e.con_notas([4, 4, 4, 4, 4], barbero=e.otro_barbero(nombre))

    assert consultas_de_la_lista(api_de) == con_uno


# --- Contrato y acceso --------------------------------------------------------


def test_cualquier_visitante_sin_sesion_ve_el_rating(escenario_calificacion, api_de):
    respuesta = api_de().get(BARBEROS)

    assert respuesta.status_code == 200
    assert "rating" in respuesta.data[0]


def test_el_barbero_conserva_los_campos_de_antes(escenario_calificacion, api_de):
    barbero = api_de().get(BARBEROS).data[0]

    assert set(barbero) == {"id", "name", "servicios", "working_days", "rating"}


def test_el_administrador_recibe_el_rating_al_asignar_servicios(
    escenario_calificacion, api_de
):
    e = escenario_calificacion
    e.con_notas([5, 5, 5, 5, 5])

    respuesta = api_de(e.admin).put(
        f"{BARBEROS}/{e.barbero.pk}/services", {"servicios": []}, format="json"
    )

    assert respuesta.status_code == 200
    assert respuesta.data["rating"]["average"] == "5.00"


# --- Caso 11: privacidad ------------------------------------------------------


def test_el_rating_publico_solo_lleva_cuatro_datos(escenario_calificacion, api_de):
    e = escenario_calificacion
    e.con_notas([5, 5, 5, 5, 5])

    assert set(rating_de(api_de, e.barbero)) == {
        "average",
        "count",
        "minimum_required",
        "is_sufficient",
    }


def test_la_respuesta_publica_no_trae_clientes_comentarios_ni_dinero(
    escenario_calificacion, api_de
):
    e = escenario_calificacion
    e.con_notas([5, 5, 5, 5, 5])

    texto = api_de().get(BARBEROS).content.decode().lower()

    assert e.cliente.email.lower() not in texto
    assert e.cliente.username.lower() not in texto
    assert "nota-" not in texto  # los comentarios de las calificaciones
    for dato_financiero in ("price", "precio", "amount", "monto", "commission"):
        assert dato_financiero not in texto

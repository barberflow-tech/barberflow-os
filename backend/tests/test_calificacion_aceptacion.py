"""Aceptacion de HU-19 / SCRUM-99 (Etapa 5): los 10 casos, de punta a punta por la API.

Cada prueba usa `APIClient` (fixture `api_de`) y cita su caso. Los detalles finos
de cada regla estan en test_calificar_cita, test_reputacion_barbero,
test_reputacion_calculo y test_calificacion_anonimato.
"""

import pytest

from apps.calificaciones.models import Calificacion
from apps.citas.models import Cita

pytestmark = pytest.mark.django_db
Estado = Cita.Estado

RUTA_PUNTAJES = "/api/v1/scores/barbers"
RUTA_MI_PUNTAJE = "/api/v1/barbers/me/score"
NO_FINALIZADAS = [
    Estado.PENDING,
    Estado.AWAITING_DEPOSIT,
    Estado.CONFIRMED,
    Estado.CANCELLED,
    Estado.NO_SHOW,
]


def calificar(api_de, usuario, cita, **cuerpo):
    ruta = f"/api/v1/appointments/{cita.pk}/rating"
    return api_de(usuario).post(ruta, cuerpo, format="json")


def reputacion_del_admin(api_de, e) -> dict:
    """La fila de `e.barbero` en el listado del administrador."""
    datos = api_de(e.admin).get(RUTA_PUNTAJES).json()
    return next(fila for fila in datos if fila["barber_id"] == e.barbero.pk)


def filas_de(datos) -> list[dict]:
    """El listado del administrador es una lista; el del barbero, una sola fila."""
    return datos if isinstance(datos, list) else [datos]


# CASO 1 y CASO 2: el cliente califica una cita finalizada -> 201.
@pytest.mark.parametrize("estado", [Estado.COMPLETED, Estado.PAID])
def test_caso_1_y_2_el_cliente_califica_una_cita_finalizada(
    escenario_calificacion, api_de, estado
):
    e = escenario_calificacion
    cita = e.cita(estado)

    respuesta = calificar(api_de, e.cliente, cita, stars=5, comment="Muy bien")

    assert respuesta.status_code == 201
    assert Calificacion.objects.get(appointment=cita).stars == 5


# CASO 3: recalificar se rechaza y la primera nota queda intacta.
def test_caso_3_recalificar_se_rechaza(escenario_calificacion, api_de):
    e = escenario_calificacion
    cita = e.cita()
    calificar(api_de, e.cliente, cita, stars=5)

    respuesta = calificar(api_de, e.cliente, cita, stars=1)

    assert respuesta.status_code == 409
    assert Calificacion.objects.get(appointment=cita).stars == 5


# CASO 4: una cita ajena se rechaza (404, como si no existiera).
def test_caso_4_calificar_una_cita_ajena_se_rechaza(escenario_calificacion, api_de):
    e = escenario_calificacion
    cita_ajena = e.cita(cliente=e.nuevo_cliente("otro"))

    respuesta = calificar(api_de, e.cliente, cita_ajena, stars=5)

    assert respuesta.status_code == 404
    assert not Calificacion.objects.exists()


# CASO 5: una cita no finalizada se rechaza, sea cual sea su estado.
@pytest.mark.parametrize("estado", NO_FINALIZADAS)
def test_caso_5_calificar_una_cita_no_finalizada_se_rechaza(
    escenario_calificacion, api_de, estado
):
    e = escenario_calificacion

    respuesta = calificar(api_de, e.cliente, e.cita(estado), stars=5)

    assert respuesta.status_code == 409
    assert not Calificacion.objects.exists()


# CASO 6: el administrador ve la reputacion completa de cada barbero.
def test_caso_6_el_administrador_ve_los_datos_completos(escenario_calificacion, api_de):
    e = escenario_calificacion
    e.con_notas([5, 5, 4, 4, 5, 3, 5, 4])

    fila = reputacion_del_admin(api_de, e)

    assert {k: v for k, v in fila.items() if k != "recent_ratings"} == {
        "barber_id": e.barbero.pk,
        "name": "Juan",
        "score": 76,
        "level": "Excelente",
        "average": "4.38",
        "ratings_count": 8,
    }
    assert len(fila["recent_ratings"]) == 8


# CASO 7: el barbero ve su reputacion sin nombre de clientes.
def test_caso_7_el_barbero_no_ve_a_sus_clientes(escenario_calificacion, api_de):
    e = escenario_calificacion
    clientes = [e.nuevo_cliente(f"cliente.secreto{n}") for n in range(5)]
    for cliente in clientes:
        e.calificar(e.cita(cliente=cliente), 5, "Todo bien")

    respuesta = api_de(e.barbero_user).get(RUTA_MI_PUNTAJE)

    texto = respuesta.content.decode()
    assert respuesta.status_code == 200
    assert respuesta.json()["ratings_count"] == 5
    assert all(cliente.email not in texto for cliente in clientes)
    assert "cliente.secreto" not in texto


# CASO 8: el promedio es simple, a dos decimales y con la mitad hacia arriba.
@pytest.mark.parametrize(
    "notas, promedio",
    [([5, 5, 4, 4, 3, 4], "4.17"), ([5, 4, 4, 4, 4, 4, 4, 4], "4.13")],
)
def test_caso_8_el_promedio_es_el_esperado(
    escenario_calificacion, api_de, notas, promedio
):
    e = escenario_calificacion
    e.con_notas(notas)

    assert reputacion_del_admin(api_de, e)["average"] == promedio


# CASO 9: el conteo suma solo las notas de ese barbero y crece al calificar.
def test_caso_9_el_conteo_es_el_de_sus_calificaciones(escenario_calificacion, api_de):
    e = escenario_calificacion
    e.con_notas([5] * 3)
    e.con_notas([1] * 4, barbero=e.otro_barbero())
    assert reputacion_del_admin(api_de, e)["ratings_count"] == 3

    calificar(api_de, e.cliente, e.cita(), stars=4)

    assert reputacion_del_admin(api_de, e)["ratings_count"] == 4


# CASO 10: ninguna lectura identifica al cliente ni a la cita.
@pytest.mark.parametrize(
    "ruta, rol", [(RUTA_PUNTAJES, "admin"), (RUTA_MI_PUNTAJE, "barbero_user")]
)
def test_caso_10_las_lecturas_estan_anonimizadas(
    escenario_calificacion, api_de, ruta, rol
):
    e = escenario_calificacion
    e.con_notas([4] * 6)

    respuesta = api_de(getattr(e, rol)).get(ruta)

    texto = respuesta.content.decode()
    recientes = [r for f in filas_de(respuesta.json()) for r in f["recent_ratings"]]
    assert recientes
    assert all(set(r) == {"stars", "comment", "date"} for r in recientes)
    assert e.cliente.email not in texto
    assert "appointment" not in texto and "client" not in texto

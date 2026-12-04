"""Calificar una cita (HU-19 / SCRUM-99): propietario, estado permitido y una sola vez.

Prueban `apps.calificaciones.services.calificar_cita` y
`POST /api/v1/appointments/{id}/rating`.
"""

import pytest

from apps.calificaciones import services
from apps.calificaciones.models import Calificacion
from apps.citas.models import Cita

pytestmark = pytest.mark.django_db
Estado = Cita.Estado
NO_CALIFICABLES = [
    Estado.PENDING,
    Estado.AWAITING_DEPOSIT,
    Estado.CONFIRMED,
    Estado.CANCELLED,
    Estado.NO_SHOW,
]


def ruta(cita_id) -> str:
    return f"/api/v1/appointments/{cita_id}/rating"


def calificar_api(api_de, usuario, cita_id, **cuerpo):
    return api_de(usuario).post(ruta(cita_id), cuerpo, format="json")


# --- Servicio ---------------------------------------------------------------


@pytest.mark.parametrize("estado", [Estado.COMPLETED, Estado.PAID])
def test_el_cliente_califica_una_cita_finalizada(escenario_calificacion, estado):
    e = escenario_calificacion
    cita = e.cita(estado)

    calificacion = services.calificar_cita(
        cita_id=cita.pk, usuario=e.cliente, estrellas=5, comentario="Excelente"
    )

    assert calificacion.appointment == cita
    assert (calificacion.client, calificacion.barber) == (e.cliente, e.barbero)
    assert (calificacion.stars, calificacion.comment) == (5, "Excelente")


@pytest.mark.parametrize("estado", NO_CALIFICABLES)
def test_una_cita_no_finalizada_no_se_califica(escenario_calificacion, estado):
    e = escenario_calificacion
    cita = e.cita(estado)

    with pytest.raises(services.EstadoNoCalificableError):
        services.calificar_cita(cita_id=cita.pk, usuario=e.cliente, estrellas=5)

    assert not Calificacion.objects.exists()


def test_una_cita_de_otro_cliente_se_trata_como_inexistente(escenario_calificacion):
    e = escenario_calificacion
    cita = e.cita(cliente=e.nuevo_cliente("otro"))

    with pytest.raises(services.CitaNoEncontradaError):
        services.calificar_cita(cita_id=cita.pk, usuario=e.cliente, estrellas=5)

    assert not Calificacion.objects.exists()


def test_una_cita_de_visitante_no_la_califica_nadie(escenario_calificacion):
    e = escenario_calificacion
    cita = e.cita(visitante=True)

    with pytest.raises(services.CitaNoEncontradaError):
        services.calificar_cita(cita_id=cita.pk, usuario=e.cliente, estrellas=5)


def test_una_cita_inexistente_no_se_califica(escenario_calificacion):
    e = escenario_calificacion

    with pytest.raises(services.CitaNoEncontradaError):
        services.calificar_cita(cita_id=999_999, usuario=e.cliente, estrellas=5)


def test_no_se_puede_recalificar_y_la_primera_nota_queda_intacta(
    escenario_calificacion,
):
    e = escenario_calificacion
    cita = e.cita()
    services.calificar_cita(cita_id=cita.pk, usuario=e.cliente, estrellas=5)

    with pytest.raises(services.YaCalificadaError):
        services.calificar_cita(cita_id=cita.pk, usuario=e.cliente, estrellas=1)

    assert Calificacion.objects.get(appointment=cita).stars == 5


# --- API --------------------------------------------------------------------


def test_la_api_guarda_la_calificacion_y_responde_201(escenario_calificacion, api_de):
    e = escenario_calificacion
    cita = e.cita()

    respuesta = calificar_api(api_de, e.cliente, cita.pk, stars=5, comment="Genial")

    assert respuesta.status_code == 201, respuesta.content
    datos = respuesta.json()
    assert set(datos) == {"appointment", "stars", "comment", "created_at"}
    assert (datos["appointment"], datos["stars"], datos["comment"]) == (
        cita.pk,
        5,
        "Genial",
    )
    assert Calificacion.objects.get(appointment=cita).client == e.cliente


def test_el_comentario_es_opcional_en_la_api(escenario_calificacion, api_de):
    e = escenario_calificacion
    cita = e.cita()

    respuesta = calificar_api(api_de, e.cliente, cita.pk, stars=4)

    assert respuesta.status_code == 201
    assert respuesta.json()["comment"] == ""


def test_el_comentario_se_guarda_sin_espacios_en_los_bordes(
    escenario_calificacion, api_de
):
    e = escenario_calificacion
    cita = e.cita()

    respuesta = calificar_api(api_de, e.cliente, cita.pk, stars=4, comment="  Bien  ")

    assert respuesta.json()["comment"] == "Bien"


@pytest.mark.parametrize("estrellas", [0, 6, -1, "cinco", 4.5, None, True])
def test_las_estrellas_invalidas_dan_400(escenario_calificacion, api_de, estrellas):
    e = escenario_calificacion
    cita = e.cita()

    respuesta = calificar_api(api_de, e.cliente, cita.pk, stars=estrellas)

    assert respuesta.status_code == 400
    assert not Calificacion.objects.exists()


def test_sin_estrellas_da_400(escenario_calificacion, api_de):
    e = escenario_calificacion

    respuesta = calificar_api(api_de, e.cliente, e.cita().pk, comment="Sin nota")

    assert respuesta.status_code == 400


def test_un_comentario_de_300_caracteres_se_acepta(escenario_calificacion, api_de):
    e = escenario_calificacion

    respuesta = calificar_api(
        api_de, e.cliente, e.cita().pk, stars=5, comment="x" * 300
    )

    assert respuesta.status_code == 201


def test_un_comentario_de_301_caracteres_da_400(escenario_calificacion, api_de):
    e = escenario_calificacion

    respuesta = calificar_api(
        api_de, e.cliente, e.cita().pk, stars=5, comment="x" * 301
    )

    assert respuesta.status_code == 400
    assert not Calificacion.objects.exists()


def test_la_cita_de_otro_cliente_da_404(escenario_calificacion, api_de):
    e = escenario_calificacion
    cita = e.cita(cliente=e.nuevo_cliente("otro"))

    respuesta = calificar_api(api_de, e.cliente, cita.pk, stars=5)

    assert respuesta.status_code == 404
    assert not Calificacion.objects.exists()


def test_una_cita_inexistente_o_de_visitante_da_404(escenario_calificacion, api_de):
    e = escenario_calificacion
    visitante = e.cita(visitante=True)

    for cita_id in (999_999, visitante.pk):
        respuesta = calificar_api(api_de, e.cliente, cita_id, stars=5)
        assert respuesta.status_code == 404


@pytest.mark.parametrize("estado", NO_CALIFICABLES)
def test_una_cita_no_finalizada_da_409(escenario_calificacion, api_de, estado):
    e = escenario_calificacion
    cita = e.cita(estado)

    respuesta = calificar_api(api_de, e.cliente, cita.pk, stars=5)

    assert respuesta.status_code == 409
    assert not Calificacion.objects.exists()


def test_recalificar_da_409_ya_calificada_y_no_cambia_la_nota(
    escenario_calificacion, api_de
):
    e = escenario_calificacion
    cita = e.cita()
    calificar_api(api_de, e.cliente, cita.pk, stars=5, comment="Primera")

    respuesta = calificar_api(api_de, e.cliente, cita.pk, stars=1, comment="Segunda")

    assert respuesta.status_code == 409
    assert respuesta.json()["code"] == "ALREADY_RATED"
    guardada = Calificacion.objects.get(appointment=cita)
    assert (guardada.stars, guardada.comment) == (5, "Primera")


def test_el_cliente_ignora_cliente_y_barbero_enviados_en_el_cuerpo(
    escenario_calificacion, api_de
):
    e = escenario_calificacion
    cita = e.cita()
    otro = e.nuevo_cliente("otro")

    calificar_api(
        api_de,
        e.cliente,
        cita.pk,
        stars=5,
        client=otro.pk,
        customer=otro.pk,
        barber=e.otro_barbero().pk,
    )

    guardada = Calificacion.objects.get(appointment=cita)
    assert (guardada.client, guardada.barber) == (e.cliente, e.barbero)

"""SCRUM-122 / HU-18: QA del enlace de evaluacion y del promedio publico.

Prueba lo que entregaron SUB-18-A (SCRUM-120) y SUB-18-B (SCRUM-121) como lo
vive cada persona, con JWT real: el administrador cobra por POST
/api/v1/payments, el cliente recibe el correo y califica por
POST /api/v1/appointments/{id}/rating, y cualquier visitante ve el rating en
GET /api/v1/barbers. Cubre los tres puntos de la subtarea:

1. Envio unico del enlace: un cobro confirmado manda un correo y solo uno,
   aunque se repita el cobro, se reintente o lleguen dos cobros a la vez.
2. Minimo de calificaciones: con menos de 5 no se publica ningun numero (ni un
   cero); desde la quinta se publica el promedio a dos decimales.
3. Permisos: solo el cliente de la cita la califica, una sola vez, y el rating
   publico no deja ver clientes, comentarios ni dinero.

Criterio de aceptacion: dado un servicio facturado, cuando el cliente recibe el
enlace, puede dejar su puntuacion y esta promedia el rating publico del
barbero. Las rutas y los nombres de campos viven en CONTRATO.
"""

import threading
from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.cache import cache
from django.db import connection
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from apps.calificaciones.models import Calificacion, EnvioEnlaceEvaluacion
from apps.calificaciones.services_enlace import (
    ESPERA_ENTRE_INTENTOS,
    MAXIMO_DE_INTENTOS,
    enlace_de_evaluacion,
    enviar_enlace_de_evaluacion,
    reintentar_envios,
)
from apps.citas.models import Cita
from apps.finanzas.models import Pago

pytestmark = pytest.mark.django_db

CONTRATO = {
    "pagos": "/api/v1/payments",
    "calificar": "/api/v1/appointments/{id}/rating",
    "barberos": "/api/v1/barbers",
    "minimo": 5,
    "claves_rating": {"average", "count", "minimum_required", "is_sufficient"},
}

SIN_MUESTRA = {
    "average": None,
    "count": None,
    "minimum_required": 5,
    "is_sufficient": False,
}

Estado = EnvioEnlaceEvaluacion.Estado
ESPERA = 15


@pytest.fixture(autouse=True)
def limpiar_throttle():
    cache.clear()
    yield
    cache.clear()


def api_jwt(usuario=None):
    api = APIClient()
    if usuario is not None:
        token = AccessToken.for_user(usuario)
        api.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    return api


def cobrar(admin, cita, metodo="CASH"):
    return api_jwt(admin).post(
        CONTRATO["pagos"], {"appointment": cita.pk, "method": metodo}, format="json"
    )


def calificar(usuario, cita, estrellas=5, comentario=""):
    cuerpo = {"stars": estrellas}
    if comentario:
        cuerpo["comment"] = comentario
    return api_jwt(usuario).post(
        CONTRATO["calificar"].format(id=cita.pk), cuerpo, format="json"
    )


def rating_publico(barbero) -> dict:
    barberos = api_jwt().get(CONTRATO["barberos"]).json()
    return next(b for b in barberos if b["id"] == barbero.pk)["rating"]


def proveedor_caido(settings):
    settings.EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    settings.EMAIL_HOST, settings.EMAIL_PORT = "localhost", 1


def proveedor_arriba(settings):
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"


@pytest.fixture
def salon(escenario_calificacion):
    """`escenario_calificacion` con `pagada()`: una cita completada y cobrada por la API."""
    e = escenario_calificacion

    def pagada(cliente=None, barbero=None):
        cita = e.crear_cita(cliente=cliente or e.cliente, barbero=barbero or e.barbero)
        respuesta = cobrar(e.admin, cita)
        assert respuesta.status_code == 201, respuesta.content
        return cita

    e.pagada = pagada
    return e


# ---------------------------------------------------------------------------
# 1. Envio unico del enlace
# ---------------------------------------------------------------------------


def test_el_cobro_manda_un_correo_al_cliente_con_el_enlace(salon, mailoutbox):
    cita = salon.pagada()

    assert len(mailoutbox) == 1
    correo = mailoutbox[0]
    assert correo.to == [salon.cliente.email]
    assert enlace_de_evaluacion() in correo.body
    assert salon.servicio.name in correo.subject
    envio = EnvioEnlaceEvaluacion.objects.get(appointment=cita)
    assert (envio.status, envio.attempts) == (Estado.SENT, 1)


def test_el_enlace_no_lleva_ids_tokens_ni_dinero(salon, mailoutbox):
    salon.pagada()

    correo = mailoutbox[0]
    html = correo.alternatives[0][0] if correo.alternatives else ""
    assert enlace_de_evaluacion().endswith("/perfil")
    for texto in (correo.body, html):
        assert "token" not in texto.lower()
        assert "?" not in enlace_de_evaluacion()
        assert "25000" not in texto and "25.000" not in texto
        assert "recibo" not in texto.lower()


def test_repetir_el_cobro_no_manda_otro_correo(salon, mailoutbox):
    cita = salon.pagada()

    segundo = cobrar(salon.admin, cita, metodo="CARD")

    assert segundo.status_code == 409
    assert len(mailoutbox) == 1
    assert EnvioEnlaceEvaluacion.objects.get(appointment=cita).attempts == 1


def test_reintentar_o_reenviar_un_enlace_ya_enviado_no_duplica(salon, mailoutbox):
    cita = salon.pagada()
    mucho_despues = timezone.now() + ESPERA_ENTRE_INTENTOS * 10

    enviar_enlace_de_evaluacion(cita.pk)
    enviar_enlace_de_evaluacion(cita.pk, ahora=mucho_despues)
    reintentar_envios(ahora=mucho_despues)

    assert len(mailoutbox) == 1


def test_cada_cita_cobrada_tiene_su_propio_correo(salon, mailoutbox):
    otro = salon.nuevo_cliente("otro-122")
    salon.pagada()
    salon.pagada()
    salon.pagada(cliente=otro)

    assert len(mailoutbox) == 3
    assert sorted(c.to[0] for c in mailoutbox) == sorted(
        [salon.cliente.email, salon.cliente.email, otro.email]
    )
    assert EnvioEnlaceEvaluacion.objects.count() == 3


def test_el_visitante_sin_cuenta_paga_sin_correo(salon, mailoutbox):
    cita = salon.cita(visitante=True)

    assert cobrar(salon.admin, cita).status_code == 201
    assert len(mailoutbox) == 0
    assert not EnvioEnlaceEvaluacion.objects.filter(appointment=cita).exists()


@pytest.mark.parametrize(
    "estado", [Cita.Estado.PENDING, Cita.Estado.CONFIRMED, Cita.Estado.CANCELLED]
)
def test_una_cita_que_no_se_cobra_no_manda_el_enlace(salon, mailoutbox, estado):
    cita = salon.cita(estado)

    assert cobrar(salon.admin, cita).status_code == 409
    assert enviar_enlace_de_evaluacion(cita.pk) == "OMITIDO"
    assert len(mailoutbox) == 0


def test_si_el_correo_falla_se_cobra_igual_y_luego_sale_uno_solo(
    salon, settings, mailoutbox
):
    proveedor_caido(settings)
    cita = salon.pagada()
    assert Pago.objects.filter(appointment=cita).exists()
    assert EnvioEnlaceEvaluacion.objects.get(appointment=cita).status == Estado.FAILED

    proveedor_arriba(settings)
    despues = timezone.now() + ESPERA_ENTRE_INTENTOS + timedelta(seconds=1)
    reintentar_envios(ahora=despues)
    reintentar_envios(ahora=despues + ESPERA_ENTRE_INTENTOS * 2)

    assert len(mailoutbox) == 1
    envio = EnvioEnlaceEvaluacion.objects.get(appointment=cita)
    assert (envio.status, envio.attempts) == (Estado.SENT, 2)


def test_tras_el_maximo_de_fallos_no_se_insiste_mas(salon, settings, mailoutbox):
    proveedor_caido(settings)
    cita = salon.pagada()
    momento = timezone.now()
    for _ in range(MAXIMO_DE_INTENTOS + 2):
        momento += ESPERA_ENTRE_INTENTOS + timedelta(seconds=1)
        reintentar_envios(ahora=momento)

    proveedor_arriba(settings)
    reintentar_envios(ahora=momento + ESPERA_ENTRE_INTENTOS * 2)

    envio = EnvioEnlaceEvaluacion.objects.get(appointment=cita)
    assert envio.attempts == MAXIMO_DE_INTENTOS
    assert envio.status == Estado.FAILED
    assert len(mailoutbox) == 0


def a_la_vez(tareas):
    barrera = threading.Barrier(len(tareas))
    resultados = []

    def correr(tarea):
        try:
            barrera.wait(ESPERA)
            resultados.append(tarea())
        finally:
            connection.close()

    hilos = [threading.Thread(target=correr, args=(t,)) for t in tareas]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join(ESPERA * 2)
    return resultados


@pytest.mark.django_db(transaction=True)
def test_dos_cobros_simultaneos_mandan_un_solo_correo(salon, mailoutbox):
    cita = salon.cita()

    respuestas = a_la_vez([lambda: cobrar(salon.admin, cita)] * 2)

    assert sorted(r.status_code for r in respuestas) == [201, 409]
    assert len(mailoutbox) == 1
    assert EnvioEnlaceEvaluacion.objects.get(appointment=cita).attempts == 1


@pytest.mark.django_db(transaction=True)
def test_varios_procesos_enviando_a_la_vez_mandan_un_solo_correo(salon, mailoutbox):
    cita = salon.cita()
    Cita.objects.filter(pk=cita.pk).update(status=Cita.Estado.PAID)

    a_la_vez([lambda: enviar_enlace_de_evaluacion(cita.pk)] * 5)

    assert len(mailoutbox) == 1
    assert EnvioEnlaceEvaluacion.objects.filter(appointment=cita).count() == 1


# ---------------------------------------------------------------------------
# 2. Minimo de calificaciones y promedio publico
# ---------------------------------------------------------------------------


def test_del_cobro_al_rating_publico_de_punta_a_punta(salon, mailoutbox):
    # Dado que el barbero tiene 5 servicios facturados y el cliente recibio el enlace
    citas = [salon.pagada() for _ in range(5)]
    assert len(mailoutbox) == 5

    # Cuando el cliente califica las primeras cuatro, aun no hay rating publico
    for cita, estrellas in zip(citas[:4], (5, 4, 5, 3)):
        assert calificar(salon.cliente, cita, estrellas).status_code == 201
        assert rating_publico(salon.barbero) == SIN_MUESTRA

    # Y con la quinta se publica el promedio de las cinco
    assert calificar(salon.cliente, citas[4], 4).status_code == 201
    assert rating_publico(salon.barbero) == {
        "average": "4.20",
        "count": 5,
        "minimum_required": 5,
        "is_sufficient": True,
    }


def test_sin_calificaciones_no_se_publica_un_cero(salon):
    salon.pagada()

    rating = rating_publico(salon.barbero)

    assert rating == SIN_MUESTRA
    assert rating["average"] != "0.00"


@pytest.mark.parametrize("cantidad", [1, 2, 3, 4])
def test_con_menos_del_minimo_no_se_publica_ningun_numero(salon, cantidad):
    salon.con_notas([1] * cantidad)

    assert rating_publico(salon.barbero) == SIN_MUESTRA


@pytest.mark.parametrize(
    "notas,promedio",
    [
        ([5, 5, 5, 5, 5], "5.00"),
        ([1, 1, 1, 1, 1], "1.00"),
        ([5, 4, 4, 4, 4, 5], "4.33"),
        ([5, 5, 5, 4, 4, 4, 4, 4], "4.38"),  # 4,375 sube a 4,38
        ([2, 2, 2, 2, 3, 3, 3, 3, 3, 3], "2.60"),
    ],
)
def test_el_promedio_es_simple_a_dos_decimales(salon, notas, promedio):
    salon.con_notas(notas)

    rating = rating_publico(salon.barbero)

    assert rating["average"] == promedio
    assert rating["count"] == len(notas)


def test_cada_calificacion_nueva_mueve_el_promedio(salon):
    salon.con_notas([5, 5, 5, 5, 5])
    assert rating_publico(salon.barbero)["average"] == "5.00"

    cita = salon.pagada()
    calificar(salon.cliente, cita, 2)

    assert rating_publico(salon.barbero) == {
        "average": "4.50",
        "count": 6,
        "minimum_required": 5,
        "is_sufficient": True,
    }


def test_las_notas_de_otro_barbero_no_entran_en_el_promedio(salon):
    pedro = salon.otro_barbero()
    salon.con_notas([5, 5, 5, 5, 5])
    salon.con_notas([1, 1, 1, 1], barbero=pedro)

    assert rating_publico(salon.barbero)["average"] == "5.00"
    assert rating_publico(pedro) == SIN_MUESTRA


def test_un_intento_rechazado_no_cuenta_en_el_promedio(salon):
    salon.con_notas([4, 4, 4, 4])
    cita = salon.pagada()

    assert calificar(salon.cliente, cita, 6).status_code == 400
    assert rating_publico(salon.barbero) == SIN_MUESTRA

    assert calificar(salon.cliente, cita, 5).status_code == 201
    assert rating_publico(salon.barbero)["average"] == "4.20"


# ---------------------------------------------------------------------------
# 3. Permisos
# ---------------------------------------------------------------------------


def test_el_cliente_califica_su_cita_pagada(salon):
    cita = salon.pagada()

    respuesta = calificar(salon.cliente, cita, 4, "Muy buen corte")

    assert respuesta.status_code == 201, respuesta.content
    calificacion = Calificacion.objects.get(appointment=cita)
    assert (calificacion.client, calificacion.barber) == (salon.cliente, salon.barbero)
    assert calificacion.stars == 4


def test_la_misma_cita_solo_se_califica_una_vez(salon):
    cita = salon.pagada()
    calificar(salon.cliente, cita, 5)

    segundo = calificar(salon.cliente, cita, 1)

    assert segundo.status_code == 409
    assert Calificacion.objects.get(appointment=cita).stars == 5


def test_el_barbero_y_el_cliente_salen_de_la_cita_no_del_cuerpo(salon):
    pedro = salon.otro_barbero()
    otro = salon.nuevo_cliente("colado-122")
    cita = salon.pagada()

    respuesta = api_jwt(salon.cliente).post(
        CONTRATO["calificar"].format(id=cita.pk),
        {"stars": 1, "barber": pedro.pk, "client": otro.pk},
        format="json",
    )

    assert respuesta.status_code == 201
    calificacion = Calificacion.objects.get(appointment=cita)
    assert (calificacion.client, calificacion.barber) == (salon.cliente, salon.barbero)


def test_otro_cliente_no_puede_calificar_una_cita_ajena(salon):
    intruso = salon.nuevo_cliente("intruso-122")
    cita = salon.pagada()

    assert calificar(intruso, cita).status_code == 404
    assert not Calificacion.objects.exists()


def test_sin_sesion_o_con_token_falso_responde_401(salon):
    cita = salon.pagada()
    falso = APIClient()
    falso.credentials(HTTP_AUTHORIZATION="Bearer token-que-no-existe")

    assert calificar(None, cita).status_code == 401
    assert (
        falso.post(
            CONTRATO["calificar"].format(id=cita.pk), {"stars": 5}, format="json"
        ).status_code
        == 401
    )
    assert not Calificacion.objects.exists()


@pytest.mark.parametrize("quien", ["admin", "barbero"])
def test_ni_el_admin_ni_el_barbero_pueden_calificar(salon, quien):
    usuario = salon.admin if quien == "admin" else salon.barbero_user
    cita = salon.pagada()

    assert calificar(usuario, cita).status_code == 403
    assert not Calificacion.objects.exists()


@pytest.mark.parametrize(
    "estado",
    [
        Cita.Estado.PENDING,
        Cita.Estado.CONFIRMED,
        Cita.Estado.CANCELLED,
        Cita.Estado.NO_SHOW,
    ],
)
def test_una_cita_no_finalizada_no_se_califica(salon, estado):
    cita = salon.cita(estado)

    assert calificar(salon.cliente, cita).status_code == 409
    assert rating_publico(salon.barbero) == SIN_MUESTRA


@pytest.mark.parametrize(
    "cuerpo",
    [
        {},
        {"stars": 0},
        {"stars": 6},
        {"stars": "cinco"},
        {"stars": 5, "comment": "x" * 301},
    ],
)
def test_un_cuerpo_invalido_responde_400(salon, cuerpo):
    cita = salon.pagada()

    respuesta = api_jwt(salon.cliente).post(
        CONTRATO["calificar"].format(id=cita.pk), cuerpo, format="json"
    )

    assert respuesta.status_code == 400
    assert not Calificacion.objects.exists()


def test_el_rating_publico_solo_trae_cuatro_datos(salon):
    salon.con_notas([5, 4, 5, 3, 4])

    assert set(rating_publico(salon.barbero)) == CONTRATO["claves_rating"]


def test_la_lista_publica_no_deja_ver_clientes_comentarios_ni_dinero(salon):
    citas = [salon.pagada() for _ in range(5)]
    for cita in citas:
        calificar(salon.cliente, cita, 5, "COMENTARIO-SECRETO-122")

    contenido = api_jwt().get(CONTRATO["barberos"]).content

    assert b"COMENTARIO-SECRETO-122" not in contenido
    assert salon.cliente.email.encode() not in contenido
    assert b"25000" not in contenido
    assert b"receipt" not in contenido


def test_el_promedio_publico_es_igual_para_todos(salon):
    salon.con_notas([5, 4, 5, 3, 4])

    visitante = rating_publico(salon.barbero)
    barberos_cliente = api_jwt(salon.cliente).get(CONTRATO["barberos"]).json()
    del_cliente = next(b for b in barberos_cliente if b["id"] == salon.barbero.pk)

    assert visitante == del_cliente["rating"]
    assert Decimal(visitante["average"]) == Decimal("4.20")

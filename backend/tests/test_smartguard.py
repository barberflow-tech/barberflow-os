"""SCRUM-88: persistencia, transiciones y acceso al riesgo del cliente."""

from datetime import timedelta

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from apps.barberias.models import Barberia, Membresia
from apps.citas.models import Cita
from apps.citas.services import ANTICIPACION_MINIMA, cancelar_cita
from apps.finanzas.models import Pago
from apps.finanzas.services import registrar_pago
from apps.puntajes import services as servicios_puntaje
from apps.puntajes.models import PuntajeCliente
from apps.puntajes.services import recalcular_puntaje_cliente
from apps.usuarios.models import Rol
from tests import test_cancelar_cita
from tests.test_cancelar_cita import crear_cita_en_bd

barberia = test_cancelar_cita.barberia
barbero = test_cancelar_cita.barbero
otro_usuario = test_cancelar_cita.otro_usuario
propietario = test_cancelar_cita.propietario
servicio = test_cancelar_cita.servicio

pytestmark = pytest.mark.django_db
ME = "/api/v1/scores/me"
CLIENTS = "/api/v1/scores/clients"


def api_de(usuario=None):
    api = APIClient()
    if usuario is not None:
        api.credentials(HTTP_AUTHORIZATION=f"Bearer {AccessToken.for_user(usuario)}")
    return api


@pytest.fixture
def administrador(django_user_model, barberia):
    usuario = django_user_model.objects.create_user(username="admin-smartguard")
    usuario.perfil.role = Rol.ADMIN
    usuario.perfil.save(update_fields=["role"])
    Membresia.objects.create(user=usuario, barberia=barberia)
    return usuario


@pytest.mark.parametrize("segundos,valor", [(-1, 15), (0, 15), (1, 0)])
def test_cancelar_recalcula_y_respeta_el_borde(
    propietario, barbero, servicio, segundos, valor
):
    ahora = timezone.now()
    cita = crear_cita_en_bd(
        cliente=propietario,
        barbero=barbero,
        servicio=servicio,
        inicio=ahora + ANTICIPACION_MINIMA + timedelta(seconds=segundos),
    )
    cancelar_cita(cita_id=cita.pk, usuario=propietario, ahora=ahora)

    assert PuntajeCliente.objects.get(cliente=propietario, barberia=None).valor == valor
    respuesta = api_de(propietario).get(ME)
    assert respuesta.status_code == 200
    assert respuesta.json()["score"] == valor
    assert len(respuesta.json()["events"]) == bool(valor)


def test_cliente_no_puede_seleccionar_a_otro(propietario, otro_usuario):
    api = api_de(propietario)
    assert api.get(ME, {"client_id": otro_usuario.pk}).status_code == 403
    assert api.get(CLIENTS).status_code == 403
    assert api.get(ME).json()["score"] == 0


def test_admin_ve_solo_clientes_de_su_barberia(
    administrador, barberia, propietario, otro_usuario, barbero, servicio
):
    otra = Barberia.objects.create(name="Otro negocio")
    Membresia.objects.create(user=otro_usuario, barberia=otra)
    Membresia.objects.create(user=propietario, barberia=barberia)
    ahora = timezone.now()
    for dias in (1, 2):
        crear_cita_en_bd(
            cliente=propietario,
            barbero=barbero,
            servicio=servicio,
            inicio=ahora - timedelta(days=dias),
            estado=Cita.Estado.NO_SHOW,
        )

    api = api_de(administrador)
    respuesta = api.get(CLIENTS, {"level": "Medio"})
    assert respuesta.status_code == 200
    filas = respuesta.json()
    scores = [(fila["client_id"], fila["score"], fila["level"]) for fila in filas]
    assert scores == [(propietario.pk, 50, "Medio")]
    assert api.get(CLIENTS, {"level": "invalido"}).status_code == 400


@pytest.mark.parametrize("ruta", [ME, CLIENTS])
def test_sin_sesion_o_con_rol_barbero(ruta, propietario):
    assert api_de().get(ruta).status_code == 401
    propietario.perfil.role = Rol.BARBERO
    propietario.perfil.save(update_fields=["role"])
    assert api_de(propietario).get(ruta).status_code == 403


def test_persistencia_valor_y_unicidad(propietario, barberia):
    global_ = PuntajeCliente.objects.create(cliente=propietario)
    local = PuntajeCliente.objects.create(cliente=propietario, barberia=barberia)
    assert global_.valor == local.valor == 0
    assert timezone.is_aware(global_.fecha_calculo)
    for ambito in (None, barberia):
        with pytest.raises(IntegrityError), transaction.atomic():
            PuntajeCliente.objects.create(cliente=propietario, barberia=ambito)
    for fuera_de_rango in (-1, 101):
        with pytest.raises(IntegrityError), transaction.atomic():
            PuntajeCliente.objects.filter(pk=global_.pk).update(valor=fuera_de_rango)


def test_cita_completada_y_pagada_cuentan_una_vez(escenario_cobro):
    e = escenario_cobro
    e.crear_cita(estado=Cita.Estado.NO_SHOW)
    cita = e.crear_cita(estado=Cita.Estado.CONFIRMED)
    puntaje = PuntajeCliente.objects.get(cliente=e.cliente, barberia=e.barberia)
    assert puntaje.valor == 25

    cita.status = Cita.Estado.COMPLETED
    cita.save(update_fields=["status"])
    puntaje.refresh_from_db()
    assert puntaje.valor == 20
    fecha = puntaje.fecha_calculo
    cita.save(update_fields=["status"])
    puntaje.refresh_from_db()
    assert puntaje.fecha_calculo == fecha

    registrar_pago(
        cita_id=cita.pk,
        barberia=e.barberia,
        administrador=e.admin,
        metodo=Pago.Metodo.CASH,
    )
    puntaje.refresh_from_db()
    assert puntaje.valor == 20
    assert puntaje.fecha_calculo >= fecha
    eventos = api_de(e.cliente).get(ME).json()["events"]
    assert [evento["type"] for evento in eventos].count("completed") == 1


def test_multiples_tardias_tope_idempotencia_y_correccion(escenario_cobro):
    e = escenario_cobro
    tardias = []
    for _ in range(7):
        cita = e.crear_cita(estado=Cita.Estado.CANCELLED)
        cita.late_cancellation = True
        cita.cancelled_at = cita.start_at - timedelta(hours=1)
        cita.save(update_fields=["late_cancellation", "cancelled_at"])
        tardias.append(cita)

    puntaje, eventos = recalcular_puntaje_cliente(e.cliente.pk)
    assert (puntaje.valor, puntaje.nivel, len(eventos)) == (100, "Alto", 7)
    mismo, eventos_repetidos = recalcular_puntaje_cliente(e.cliente.pk)
    assert (mismo.pk, mismo.valor, eventos_repetidos) == (puntaje.pk, 100, eventos)

    cita = tardias.pop()
    cita.status = Cita.Estado.CONFIRMED
    cita.late_cancellation = False
    cita.cancelled_at = None
    cita.save(update_fields=["status", "late_cancellation", "cancelled_at"])
    puntaje.refresh_from_db()
    assert puntaje.valor == 90


def test_fallo_del_recalculo_revierte_transicion_y_puntaje(
    escenario_cobro, monkeypatch
):
    e = escenario_cobro
    cita = e.crear_cita(estado=Cita.Estado.CONFIRMED)
    recalcular = servicios_puntaje.recalcular_puntaje_cliente

    def fallar_tras_guardar(*args, **kwargs):
        recalcular(*args, **kwargs)
        raise RuntimeError("Fallo de scoring")

    monkeypatch.setattr(
        servicios_puntaje, "recalcular_puntaje_cliente", fallar_tras_guardar
    )
    cita.status = Cita.Estado.NO_SHOW
    with pytest.raises(RuntimeError, match="Fallo de scoring"):
        cita.save(update_fields=["status"])

    cita.refresh_from_db()
    assert cita.status == Cita.Estado.CONFIRMED
    assert not PuntajeCliente.objects.filter(cliente=e.cliente).exists()


def test_visita_sin_cuenta_no_genera_puntaje(escenario_cobro):
    e = escenario_cobro
    cita = e.crear_cita(visitante=True, estado=Cita.Estado.CONFIRMED)
    cita.status = Cita.Estado.NO_SHOW
    cita.save(update_fields=["status"])
    assert not PuntajeCliente.objects.exists()
    assert api_de(e.admin).get(CLIENTS).json() == []


def test_riesgo_local_separa_historial_del_mismo_cliente(
    escenario_cobro, otra_barberia
):
    e = escenario_cobro
    otra = otra_barberia
    Membresia.objects.create(user=e.cliente, barberia=e.barberia)
    e.crear_cita(
        estado=Cita.Estado.NO_SHOW,
        barberia=otra.barberia,
        barbero=otra.barbero,
        servicio=otra.servicio,
    )
    assert api_de(e.admin).get(CLIENTS).json()[0]["score"] == 0
    assert api_de(otra.admin).get(CLIENTS).json()[0]["score"] == 25
    assert api_de(e.cliente).get(ME).json()["score"] == 25


@pytest.mark.parametrize("dias,esperado", [(90, 25), (91, 13), (180, 13), (181, 0)])
def test_ventana_y_redondeo(
    propietario, barbero, servicio, dias, esperado, monkeypatch
):
    ahora = timezone.now()
    monkeypatch.setattr("apps.puntajes.services.timezone.now", lambda: ahora)
    crear_cita_en_bd(
        cliente=propietario,
        barbero=barbero,
        servicio=servicio,
        inicio=ahora - timedelta(days=dias),
        estado=Cita.Estado.NO_SHOW,
    )
    assert recalcular_puntaje_cliente(propietario.pk)[0].valor == esperado


def test_admin_sin_membresia_no_puede_listar(administrador):
    Membresia.objects.filter(user=administrador).delete()
    assert api_de(administrador).get(CLIENTS).status_code == 403


def test_parametros_inesperados(propietario, administrador):
    assert api_de(propietario).get(ME, {"otro": "valor"}).status_code == 400
    assert api_de(administrador).get(CLIENTS, {"otro": "valor"}).status_code == 400
    respuesta = api_de(administrador).get(f"{CLIENTS}?level=Bajo&level=Alto")
    assert respuesta.status_code == 400

"""Cobro de una cita completada (HU-11 / SCRUM-76): servicio y POST /api/v1/payments.

Cubre el cambio COMPLETED -> PAID, el recibo con numero consecutivo, el rechazo
de todo estado que no sea COMPLETED (409) y el control de acceso por rol.
"""

from decimal import Decimal

import pytest
from django.db import DatabaseError

from apps.citas.models import Cita
from apps.finanzas import services
from apps.finanzas.models import ContadorRecibo, Pago

URL = "/api/v1/payments"
ESTADOS_NO_COBRABLES = [
    Cita.Estado.PENDING,
    Cita.Estado.CONFIRMED,
    Cita.Estado.CANCELLED,
    Cita.Estado.NO_SHOW,
]

pytestmark = pytest.mark.django_db


def cobrar(escenario, cita, metodo=Pago.Metodo.CASH, referencia=""):
    return services.registrar_pago(
        cita_id=cita.pk,
        barberia=escenario.barberia,
        administrador=escenario.admin,
        metodo=metodo,
        referencia=referencia,
    )


def cuerpo(cita, metodo="CASH", **extra):
    return {"appointment": cita.pk, "method": metodo, **extra}


# --- Servicio registrar_pago --------------------------------------------------


def test_registrar_pago_en_efectivo_deja_la_cita_pagada(escenario_cobro):
    cita = escenario_cobro.crear_cita()

    pago = cobrar(escenario_cobro, cita)

    cita.refresh_from_db()
    assert cita.status == Cita.Estado.PAID
    assert pago.appointment == cita
    assert pago.amount == Decimal("25000.00")
    assert pago.method == Pago.Metodo.CASH
    assert pago.card_reference == ""
    assert pago.receipt_number == 1
    assert pago.collected_by == escenario_cobro.admin
    assert pago.barberia == escenario_cobro.barberia


def test_registrar_pago_guarda_los_nombres_que_se_imprimen(escenario_cobro):
    perfil = escenario_cobro.cliente.perfil
    perfil.full_name = "Ana Perez"
    perfil.save()

    pago = cobrar(escenario_cobro, escenario_cobro.crear_cita())

    assert pago.client_name == "Ana Perez"
    assert pago.service_name == "Corte Clasico"
    assert pago.barber_name == "Juan"
    assert pago.barberia_name == escenario_cobro.barberia.name


def test_registrar_pago_sin_nombre_completo_usa_el_correo(escenario_cobro):
    pago = cobrar(escenario_cobro, escenario_cobro.crear_cita())

    assert pago.client_name == escenario_cobro.cliente.email


def test_registrar_pago_de_visitante_usa_el_nombre_de_contacto(escenario_cobro):
    cita = escenario_cobro.crear_cita(visitante=True)

    pago = cobrar(escenario_cobro, cita)

    assert pago.client_name == "Visitante Uno"


def test_registrar_pago_con_tarjeta_guarda_la_referencia(escenario_cobro):
    cita = escenario_cobro.crear_cita()

    pago = cobrar(escenario_cobro, cita, Pago.Metodo.CARD, "VOUCHER-123")

    assert pago.method == Pago.Metodo.CARD
    assert pago.card_reference == "VOUCHER-123"


def test_registrar_pago_en_efectivo_ignora_la_referencia(escenario_cobro):
    cita = escenario_cobro.crear_cita()

    pago = cobrar(escenario_cobro, cita, Pago.Metodo.CASH, "VOUCHER-123")

    assert pago.card_reference == ""


def test_registrar_pago_usa_el_precio_guardado_en_la_cita(escenario_cobro):
    cita = escenario_cobro.crear_cita()
    escenario_cobro.servicio.price = Decimal("99000.00")
    escenario_cobro.servicio.save()

    pago = cobrar(escenario_cobro, cita)

    assert pago.amount == Decimal("25000.00")


def test_numerar_los_recibos_de_forma_consecutiva_por_barberia(
    escenario_cobro, otra_barberia
):
    primera = cobrar(escenario_cobro, escenario_cobro.crear_cita())
    segunda = cobrar(escenario_cobro, escenario_cobro.crear_cita())
    cita_ajena = escenario_cobro.crear_cita(
        barberia=otra_barberia.barberia,
        barbero=otra_barberia.barbero,
        servicio=otra_barberia.servicio,
    )

    ajena = services.registrar_pago(
        cita_id=cita_ajena.pk,
        barberia=otra_barberia.barberia,
        administrador=otra_barberia.admin,
        metodo=Pago.Metodo.CASH,
    )

    assert (primera.receipt_number, segunda.receipt_number) == (1, 2)
    assert ajena.receipt_number == 1


@pytest.mark.parametrize("estado", ESTADOS_NO_COBRABLES)
def test_rechazar_pago_de_cita_no_completada(escenario_cobro, estado):
    cita = escenario_cobro.crear_cita(estado=estado)

    with pytest.raises(services.CitaNoCobrableError) as error:
        cobrar(escenario_cobro, cita)

    assert error.value.estado_cita == estado
    cita.refresh_from_db()
    assert cita.status == estado
    assert not Pago.objects.exists()
    # Se rechazo antes de pedir numero: el contador ni siquiera se creo.
    assert not ContadorRecibo.objects.exists()


def test_rechazar_el_doble_cobro_de_la_misma_cita(escenario_cobro):
    cita = escenario_cobro.crear_cita()
    cobrar(escenario_cobro, cita)

    with pytest.raises(services.PagoYaRegistradoError):
        cobrar(escenario_cobro, cita)

    assert Pago.objects.count() == 1
    assert ContadorRecibo.objects.get().last_number == 1


def test_rechazar_pago_de_cita_de_otra_barberia(escenario_cobro, otra_barberia):
    cita_ajena = escenario_cobro.crear_cita(
        barberia=otra_barberia.barberia,
        barbero=otra_barberia.barbero,
        servicio=otra_barberia.servicio,
    )

    with pytest.raises(services.CitaNoEncontradaError):
        cobrar(escenario_cobro, cita_ajena)

    cita_ajena.refresh_from_db()
    assert cita_ajena.status == Cita.Estado.COMPLETED


def test_rechazar_pago_de_cita_inexistente(escenario_cobro):
    with pytest.raises(services.CitaNoEncontradaError):
        services.registrar_pago(
            cita_id=999_999,
            barberia=escenario_cobro.barberia,
            administrador=escenario_cobro.admin,
            metodo=Pago.Metodo.CASH,
        )


def test_la_restriccion_unica_respalda_el_doble_cobro(escenario_cobro):
    """Si algun camino se salta el bloqueo, la BD igual rechaza el segundo pago."""
    cita = escenario_cobro.crear_cita()
    cobrar(escenario_cobro, cita)
    # Estado incoherente a proposito: la cita vuelve a COMPLETED con su pago vivo.
    Cita.objects.filter(pk=cita.pk).update(status=Cita.Estado.COMPLETED)

    with pytest.raises(services.PagoYaRegistradoError):
        cobrar(escenario_cobro, cita)

    assert Pago.objects.count() == 1
    # El numero que tomo el intento fallido volvio al contador (no hay saltos).
    assert ContadorRecibo.objects.get().last_number == 1


def test_un_fallo_al_pagar_no_deja_nada_a_medias(escenario_cobro, monkeypatch):
    def fallar(cita):
        raise DatabaseError("fallo simulado")

    monkeypatch.setattr(services, "_marcar_cita_pagada", fallar)
    cita = escenario_cobro.crear_cita()

    with pytest.raises(DatabaseError):
        cobrar(escenario_cobro, cita)

    cita.refresh_from_db()
    assert cita.status == Cita.Estado.COMPLETED
    assert not Pago.objects.exists()
    assert not ContadorRecibo.objects.exists()


# --- POST /api/v1/payments ------------------------------------------------------


def test_cobrar_en_efectivo_devuelve_201_con_el_recibo(escenario_cobro, api_de):
    cita = escenario_cobro.crear_cita()

    respuesta = api_de(escenario_cobro.admin).post(URL, cuerpo(cita), format="json")

    assert respuesta.status_code == 201, respuesta.content
    datos = respuesta.json()
    assert datos["appointment"] == cita.pk
    assert datos["receipt_number"] == 1
    assert datos["receipt_code"] == "R-000001"
    assert datos["payment_status"] == "PAID"
    assert datos["amount"] == "25000.00"
    assert datos["method"] == "CASH"
    assert datos["method_label"] == "Efectivo"
    assert datos["service_name"] == "Corte Clasico"
    assert datos["barber_name"] == "Juan"
    assert "card_reference" not in datos
    assert "collected_by" not in datos
    cita.refresh_from_db()
    assert cita.status == Cita.Estado.PAID


def test_cobrar_con_tarjeta_guarda_la_referencia(escenario_cobro, api_de):
    cita = escenario_cobro.crear_cita()

    respuesta = api_de(escenario_cobro.admin).post(
        URL, cuerpo(cita, "CARD", reference="  VOUCHER-9  "), format="json"
    )

    assert respuesta.status_code == 201, respuesta.content
    assert respuesta.json()["method"] == "CARD"
    assert Pago.objects.get().card_reference == "VOUCHER-9"


def test_cobrar_acepta_la_ruta_con_barra_final(escenario_cobro, api_de):
    cita = escenario_cobro.crear_cita()

    respuesta = api_de(escenario_cobro.admin).post(
        f"{URL}/", cuerpo(cita), format="json"
    )

    assert respuesta.status_code == 201, respuesta.content


def test_cobrar_en_efectivo_con_referencia_devuelve_400(escenario_cobro, api_de):
    cita = escenario_cobro.crear_cita()

    respuesta = api_de(escenario_cobro.admin).post(
        URL, cuerpo(cita, reference="VOUCHER-9"), format="json"
    )

    assert respuesta.status_code == 400
    assert "reference" in respuesta.json()
    assert not Pago.objects.exists()


@pytest.mark.parametrize(
    "cuerpo_invalido",
    [
        {"method": "CASH"},
        {"appointment": 1},
        {"appointment": 1, "method": "BITCOIN"},
        {"appointment": 0, "method": "CASH"},
        {"appointment": "abc", "method": "CASH"},
    ],
)
def test_cobrar_con_datos_invalidos_devuelve_400(
    escenario_cobro, api_de, cuerpo_invalido
):
    respuesta = api_de(escenario_cobro.admin).post(URL, cuerpo_invalido, format="json")

    assert respuesta.status_code == 400


def test_cobrar_sin_sesion_devuelve_401(escenario_cobro, api_de):
    cita = escenario_cobro.crear_cita()

    respuesta = api_de().post(URL, cuerpo(cita), format="json")

    assert respuesta.status_code == 401


@pytest.mark.parametrize("rol", ["barbero", "cliente"])
def test_cobrar_con_rol_sin_acceso_devuelve_403(
    escenario_cobro, api_de, make_user, rol
):
    usuario = make_user(rol, email=f"{rol}-sin-acceso@barberflow.test")
    cita = escenario_cobro.crear_cita()

    respuesta = api_de(usuario).post(URL, cuerpo(cita), format="json")

    assert respuesta.status_code == 403
    cita.refresh_from_db()
    assert cita.status == Cita.Estado.COMPLETED
    assert not Pago.objects.exists()


def test_cobrar_con_administrador_sin_barberia_devuelve_403(
    escenario_cobro, api_de, make_user
):
    admin_suelto = make_user("admin", email="admin-suelto@barberflow.test")
    cita = escenario_cobro.crear_cita()

    respuesta = api_de(admin_suelto).post(URL, cuerpo(cita), format="json")

    assert respuesta.status_code == 403


@pytest.mark.parametrize("estado", ESTADOS_NO_COBRABLES)
def test_cobrar_cita_no_completada_devuelve_409(escenario_cobro, api_de, estado):
    cita = escenario_cobro.crear_cita(estado=estado)

    respuesta = api_de(escenario_cobro.admin).post(URL, cuerpo(cita), format="json")

    assert respuesta.status_code == 409
    datos = respuesta.json()
    assert datos["code"] == "appointment_not_payable"
    assert datos["appointment_status"] == estado.value
    assert not Pago.objects.exists()


def test_cobrar_cita_ya_pagada_devuelve_409_sin_segundo_pago(escenario_cobro, api_de):
    cita = escenario_cobro.crear_cita()
    api = api_de(escenario_cobro.admin)
    assert api.post(URL, cuerpo(cita), format="json").status_code == 201

    respuesta = api.post(URL, cuerpo(cita, "CARD"), format="json")

    assert respuesta.status_code == 409
    datos = respuesta.json()
    assert datos["code"] == "payment_already_registered"
    assert datos["payment_status"] == "PAID"
    assert Pago.objects.count() == 1


def test_cobrar_cita_de_otra_barberia_devuelve_404(
    escenario_cobro, otra_barberia, api_de
):
    cita_ajena = escenario_cobro.crear_cita(
        barberia=otra_barberia.barberia,
        barbero=otra_barberia.barbero,
        servicio=otra_barberia.servicio,
    )

    respuesta = api_de(escenario_cobro.admin).post(
        URL, cuerpo(cita_ajena), format="json"
    )

    assert respuesta.status_code == 404
    assert not Pago.objects.exists()


def test_cobrar_cita_inexistente_devuelve_404(escenario_cobro, api_de):
    respuesta = api_de(escenario_cobro.admin).post(
        URL, {"appointment": 999_999, "method": "CASH"}, format="json"
    )

    assert respuesta.status_code == 404


def test_cobrar_con_error_de_base_de_datos_devuelve_500_en_json(
    escenario_cobro, api_de, monkeypatch
):
    def fallar(**kwargs):
        raise DatabaseError("fallo simulado")

    monkeypatch.setattr(services, "registrar_pago", fallar)
    cita = escenario_cobro.crear_cita()

    respuesta = api_de(escenario_cobro.admin).post(URL, cuerpo(cita), format="json")

    assert respuesta.status_code == 500
    assert "detail" in respuesta.json()

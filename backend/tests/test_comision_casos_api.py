"""Casos de aceptacion de la comision, ejercidos por la API real (HU-12 / SCRUM-81).

Cada prueba cobra con `POST /api/v1/payments` y cambia el porcentaje con
`PATCH /api/v1/barbers/{id}/commission`, igual que lo hara el frontend. Todavia no
existe un endpoint de saldo (llega con la nomina, SCRUM-82), asi que el saldo
pendiente se lee con `services.saldo_pendiente`.

Las pruebas de servicio y de base de datos estan en `test_comision_pago.py`; la
concurrencia, en `test_concurrencia_comision_pago.py`.
"""

from decimal import Decimal

import pytest
from django.db import DatabaseError, IntegrityError, transaction

from apps.catalogo.models import Servicio
from apps.citas.models import Cita
from apps.finanzas import services
from apps.finanzas.models import Comision, ContadorRecibo, Pago

URL_PAGOS = "/api/v1/payments"

pytestmark = pytest.mark.django_db


def url_porcentaje(barbero) -> str:
    return f"/api/v1/barbers/{barbero.pk}/commission"


def cita_de_50000(escenario):
    """Una cita completada de un servicio de $50.000."""
    servicio = Servicio.objects.create(
        barberia=escenario.barberia,
        name="Corte y barba",
        price=Decimal("50000.00"),
        duration_minutes=45,
    )
    return escenario.crear_cita(servicio=servicio)


def fijar_porcentaje(api_de, escenario, porcentaje: str) -> None:
    respuesta = api_de(escenario.admin).patch(
        url_porcentaje(escenario.barbero),
        {"commission_percent": porcentaje},
        format="json",
    )
    assert respuesta.status_code == 200, respuesta.content


def cobrar(api_de, escenario, cita):
    return api_de(escenario.admin).post(
        URL_PAGOS, {"appointment": cita.pk, "method": "CASH"}, format="json"
    )


def valores_de(comision: Comision) -> tuple:
    """Lo que no debe cambiar de una comision ya creada."""
    return (
        comision.percentage_applied,
        comision.base_amount,
        comision.commission_amount,
        comision.status,
    )


# --- Caso 1: barbero al 40 % ---------------------------------------------------


def test_caso_1_barbero_al_40_por_ciento_gana_20000_y_su_saldo_sube(
    escenario_cobro, api_de
):
    # Dado un barbero con 40 %, cuando se cobra un servicio de $50.000,
    # entonces la comision es $20.000 y el saldo pendiente sube $20.000.
    e = escenario_cobro
    fijar_porcentaje(api_de, e, "40.00")
    cita = cita_de_50000(e)

    respuesta = cobrar(api_de, e, cita)

    assert respuesta.status_code == 201, respuesta.content
    comision = Comision.objects.get(payment__appointment=cita)
    assert comision.commission_amount == Decimal("20000")
    assert services.saldo_pendiente(e.barbero) == Decimal("20000")


# --- Caso 2: barbero al 0 % ----------------------------------------------------


def test_caso_2_barbero_al_0_por_ciento_genera_una_comision_de_cero(
    escenario_cobro, api_de
):
    # Dado un barbero con 0 % (el de un barbero nuevo), cuando se cobra un
    # servicio de $50.000, entonces la comision es $0 y existe igual.
    e = escenario_cobro
    cita = cita_de_50000(e)

    respuesta = cobrar(api_de, e, cita)

    assert respuesta.status_code == 201, respuesta.content
    comision = Comision.objects.get(payment__appointment=cita)
    assert comision.commission_amount == Decimal("0")
    assert comision.percentage_applied == Decimal("0")
    assert services.saldo_pendiente(e.barbero) == Decimal("0")


# --- Caso 3: cambiar el porcentaje despues -------------------------------------


def test_caso_3_cambiar_el_porcentaje_no_altera_las_comisiones_anteriores(
    escenario_cobro, api_de
):
    # Dado una comision creada al 40 %, cuando el administrador baja el
    # porcentaje al 10 %, entonces la comision anterior queda igual y solo el
    # cobro siguiente usa el porcentaje nuevo.
    e = escenario_cobro
    fijar_porcentaje(api_de, e, "40.00")
    primera = cita_de_50000(e)
    cobrar(api_de, e, primera)
    antes = valores_de(Comision.objects.get(payment__appointment=primera))

    fijar_porcentaje(api_de, e, "10.00")

    assert valores_de(Comision.objects.get(payment__appointment=primera)) == antes
    segunda = cita_de_50000(e)
    cobrar(api_de, e, segunda)
    nueva = Comision.objects.get(payment__appointment=segunda)
    assert nueva.percentage_applied == Decimal("10")
    assert nueva.commission_amount == Decimal("5000")
    assert services.saldo_pendiente(e.barbero) == Decimal("25000")


# --- Caso 4: generar de nuevo la comision del mismo pago -----------------------


def test_caso_4_repetir_el_cobro_por_la_api_no_crea_otra_comision(
    escenario_cobro, api_de
):
    # Dado un pago ya registrado, cuando se repite el cobro, entonces responde
    # 409 y sigue habiendo una sola comision.
    e = escenario_cobro
    fijar_porcentaje(api_de, e, "40.00")
    cita = cita_de_50000(e)
    cobrar(api_de, e, cita)

    respuesta = cobrar(api_de, e, cita)

    assert respuesta.status_code == 409
    assert Comision.objects.count() == 1
    assert services.saldo_pendiente(e.barbero) == Decimal("20000")


def test_caso_4_generar_otra_vez_la_comision_del_mismo_pago_no_crea_un_segundo_registro(
    escenario_cobro, api_de
):
    # Dado un pago que ya tiene su comision, cuando se intenta generar de nuevo,
    # entonces la base de datos lo rechaza y no se crea un segundo registro.
    e = escenario_cobro
    fijar_porcentaje(api_de, e, "40.00")
    cita = cita_de_50000(e)
    cobrar(api_de, e, cita)
    pago = Pago.objects.get(appointment=cita)

    with pytest.raises(IntegrityError), transaction.atomic():
        services._crear_comision(pago, e.barbero)

    assert Comision.objects.filter(payment=pago).count() == 1
    assert services.saldo_pendiente(e.barbero) == Decimal("20000")


# --- Caso 5: el pago falla dentro de la transaccion ----------------------------


@pytest.mark.parametrize(
    "paso",
    [
        pytest.param("_crear_comision", id="falla-al-crear-la-comision"),
        pytest.param("_marcar_cita_pagada", id="falla-despues-de-crear-la-comision"),
    ],
)
def test_caso_5_si_el_cobro_falla_dentro_de_la_transaccion_no_queda_comision(
    escenario_cobro, api_de, monkeypatch, paso
):
    # Dado un cobro que falla, venga el error antes o despues de crear la
    # comision, cuando la API responde, entonces es un 500 en JSON y no queda
    # pago, comision, recibo consumido ni cita pagada.
    def fallar(*args, **kwargs):
        raise DatabaseError("fallo simulado")

    e = escenario_cobro
    fijar_porcentaje(api_de, e, "40.00")
    cita = cita_de_50000(e)
    monkeypatch.setattr(services, paso, fallar)

    respuesta = cobrar(api_de, e, cita)

    assert respuesta.status_code == 500
    assert respuesta.data["detail"].code == "error_al_registrar_pago"
    cita.refresh_from_db()
    assert cita.status == Cita.Estado.COMPLETED
    assert not Pago.objects.exists()
    assert not Comision.objects.exists()
    assert not ContadorRecibo.objects.exists()
    assert services.saldo_pendiente(e.barbero) == Decimal("0")

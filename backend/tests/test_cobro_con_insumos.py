"""Cobro por la API con descuento de insumos (HU-14 / SCRUM-105 sobre HU-11).

El descuento viaja en la transaccion del pago: si el cobro falla, no queda
ningun descuento; si no hay existencias, el cobro sigue y la caja ve la alerta.
"""

from decimal import Decimal

import pytest
from django.db import DatabaseError

from apps.citas.models import Cita
from apps.finanzas import services as finanzas
from apps.finanzas.comisiones import calcular_monto_comision
from apps.finanzas.models import Comision, Pago
from apps.inventario import services as inventario
from apps.inventario.models import AlertaInventario, MovimientoInventario

pytestmark = pytest.mark.django_db

URL = "/api/v1/payments"


def cobrar_por_api(e, api_de, cita):
    return api_de(e.admin).post(
        URL, {"appointment": cita.pk, "method": "CASH"}, format="json"
    )


def stock_de(producto) -> int:
    producto.refresh_from_db()
    return producto.stock


def test_el_cobro_descuenta_y_no_trae_alertas(escenario_inventario, api_de):
    e = escenario_inventario

    respuesta = cobrar_por_api(e, api_de, e.cita_de(e.mascarilla))

    assert respuesta.status_code == 201, respuesta.content
    assert respuesta.json()["inventory_alerts"] == []
    assert stock_de(e.mascarilla_negra) == 9


def test_sin_existencias_el_cobro_responde_201_con_la_alerta(
    escenario_inventario, api_de
):
    e = escenario_inventario
    e.mascarilla_negra.stock = 0
    e.mascarilla_negra.save(update_fields=["stock"])

    # Cuando se cobra sin existencias
    respuesta = cobrar_por_api(e, api_de, e.cita_de(e.mascarilla))

    # Entonces el cobro se registra y la caja recibe la alerta
    assert respuesta.status_code == 201, respuesta.content
    assert respuesta.json()["inventory_alerts"] == [
        {
            "product_id": e.mascarilla_negra.pk,
            "product_name": "Mascarilla Negra",
            "missing": 1,
        }
    ]
    assert Pago.objects.count() == 1


def test_el_recibo_del_cliente_no_muestra_alertas(escenario_inventario, api_de):
    e = escenario_inventario
    e.mascarilla_negra.stock = 0
    e.mascarilla_negra.save(update_fields=["stock"])
    pago_id = cobrar_por_api(e, api_de, e.cita_de(e.mascarilla)).json()["id"]

    recibo = api_de(e.cliente).get(f"{URL}/{pago_id}/receipt")

    assert recibo.status_code == 200, recibo.content
    assert "inventory_alerts" not in recibo.json()


def test_un_cobro_rechazado_no_descuenta(escenario_inventario, api_de):
    e = escenario_inventario
    cita = e.cita_de(e.mascarilla)
    Cita.objects.filter(pk=cita.pk).update(status=Cita.Estado.CONFIRMED)

    respuesta = cobrar_por_api(e, api_de, cita)

    assert respuesta.status_code == 409
    assert stock_de(e.mascarilla_negra) == 10
    assert not MovimientoInventario.objects.exists()


def test_cobrar_dos_veces_la_misma_cita_descuenta_una_sola_vez(
    escenario_inventario, api_de
):
    e = escenario_inventario
    cita = e.cita_de(e.mascarilla)
    cobrar_por_api(e, api_de, cita)

    # Cuando se repite el cobro (doble clic o reintento)
    segunda = cobrar_por_api(e, api_de, cita)

    # Entonces se rechaza y el inventario bajo una sola vez
    assert segunda.status_code == 409
    assert stock_de(e.mascarilla_negra) == 9
    assert MovimientoInventario.objects.count() == 1


def test_si_el_cobro_falla_despues_del_descuento_no_queda_nada(
    escenario_inventario, api_de, monkeypatch
):
    e = escenario_inventario
    e.mascarilla_negra.stock = 0
    e.mascarilla_negra.save(update_fields=["stock"])
    toalla = e.producto("Toalla desechable", stock=5)
    e.insumo(e.mascarilla, toalla, cantidad=2)

    def fallar(cita):
        raise DatabaseError("fallo simulado al marcar la cita")

    # Dado que el cobro falla justo despues de descontar
    monkeypatch.setattr(finanzas, "_marcar_cita_pagada", fallar)

    respuesta = cobrar_por_api(e, api_de, e.cita_de(e.mascarilla))

    # Entonces no queda pago, ni movimiento, ni alerta, ni cambio de stock
    assert respuesta.status_code == 500
    assert not Pago.objects.exists()
    assert not MovimientoInventario.objects.exists()
    assert not AlertaInventario.objects.exists()
    assert stock_de(e.mascarilla_negra) == 0
    assert stock_de(toalla) == 5


def test_si_el_descuento_falla_a_medias_se_revierte_lo_ya_descontado(
    escenario_inventario, api_de, monkeypatch
):
    e = escenario_inventario
    toalla = e.producto("Toalla desechable", stock=5)
    e.insumo(e.mascarilla, toalla, cantidad=2)
    consumir_original = inventario.consumir

    def consumir_y_fallar_en_el_segundo(producto, insumo, pago):
        if producto == toalla:
            raise DatabaseError("fallo simulado en el segundo insumo")
        return consumir_original(producto, insumo, pago)

    # Dado que el primer insumo se descuenta y el segundo falla
    monkeypatch.setattr(inventario, "consumir", consumir_y_fallar_en_el_segundo)

    respuesta = cobrar_por_api(e, api_de, e.cita_de(e.mascarilla))

    # Entonces se revierte tambien el primer descuento y el cobro
    assert respuesta.status_code == 500
    assert stock_de(e.mascarilla_negra) == 10
    assert stock_de(toalla) == 5
    assert not MovimientoInventario.objects.exists()
    assert not Pago.objects.exists()


@pytest.mark.parametrize("stock", [10, 0], ids=["con-stock", "sin-stock"])
def test_regresion_hu12_el_descuento_no_altera_la_comision(
    escenario_inventario, api_de, stock
):
    e = escenario_inventario
    e.barbero.commission_percent = Decimal("40.00")
    e.barbero.save(update_fields=["commission_percent"])
    e.mascarilla_negra.stock = stock
    e.mascarilla_negra.save(update_fields=["stock"])

    # Cuando se cobra la mascarilla, haya o no existencias
    respuesta = cobrar_por_api(e, api_de, e.cita_de(e.mascarilla))

    # Entonces la comision es la de siempre: 40 % de 20.000
    assert respuesta.status_code == 201, respuesta.content
    comision = Comision.objects.get()
    assert comision.percentage_applied == Decimal("40.00")
    assert comision.base_amount == Decimal("20000.00")
    assert comision.commission_amount == calcular_monto_comision(
        Decimal("20000.00"), Decimal("40.00")
    )
    assert comision.commission_amount == Decimal("8000")

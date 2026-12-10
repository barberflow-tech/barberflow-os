"""Descuento de insumos al cobrar (HU-14 / SCRUM-105).

El descuento solo ocurre dentro de `registrar_pago` (HU-11), asi que las
pruebas cobran citas reales. Politica aprobada ante stock insuficiente: se
descuenta lo que hay hasta 0, el cobro continua y queda una alerta.
"""

import logging

import pytest
from django.db import IntegrityError, transaction

from apps.inventario.models import AlertaInventario, MovimientoInventario
from apps.inventario.services import descontar_insumos

pytestmark = pytest.mark.django_db

Tipo = MovimientoInventario.Tipo


def stock_de(producto) -> int:
    producto.refresh_from_db()
    return producto.stock


def test_cobrar_el_servicio_descuenta_una_unidad(escenario_inventario):
    e = escenario_inventario

    # Dado que «Mascarilla» consume 1 «Mascarilla Negra» y hay 10
    # Cuando se cobra una cita de «Mascarilla»
    pago = e.cobrar(e.cita_de(e.mascarilla))

    # Entonces quedan 9 y un solo consumo, ligado al pago
    assert stock_de(e.mascarilla_negra) == 9
    movimiento = MovimientoInventario.objects.get()
    assert movimiento.kind == Tipo.CONSUMPTION
    assert movimiento.payment == pago
    assert movimiento.created_by == e.admin
    assert (movimiento.requested, movimiento.applied) == (1, 1)
    assert (movimiento.stock_before, movimiento.stock_after) == (10, 9)
    assert not AlertaInventario.objects.exists()


def test_un_servicio_con_varios_productos_descuenta_cada_uno(escenario_inventario):
    e = escenario_inventario
    toalla = e.producto("Toalla desechable", stock=5)
    e.insumo(e.mascarilla, toalla, cantidad=2)

    e.cobrar(e.cita_de(e.mascarilla))

    assert stock_de(e.mascarilla_negra) == 9
    assert stock_de(toalla) == 3
    assert MovimientoInventario.objects.count() == 2


def test_un_servicio_sin_insumos_no_toca_el_inventario(escenario_inventario):
    e = escenario_inventario

    # Cuando se cobra el corte, que no tiene insumos configurados
    e.cobrar(e.crear_cita())

    # Entonces nada cambia
    assert stock_de(e.mascarilla_negra) == 10
    assert not MovimientoInventario.objects.exists()


def test_sin_existencias_suficientes_descuenta_lo_que_hay_y_alerta(
    escenario_inventario,
):
    e = escenario_inventario
    tinte = e.producto("Tinte", stock=3)
    servicio = e.servicio_nuevo("Color")
    e.insumo(servicio, tinte, cantidad=5)

    # Dado que el servicio pide 5 y solo hay 3
    # Cuando se cobra
    pago = e.cobrar(e.cita_de(servicio))

    # Entonces el cobro se registra, el stock queda en 0 (nunca negativo)
    assert pago.pk is not None
    assert stock_de(tinte) == 0
    movimiento = MovimientoInventario.objects.get(producto=tinte)
    assert (movimiento.requested, movimiento.applied) == (5, 3)
    assert (movimiento.stock_before, movimiento.stock_after) == (3, 0)

    # Y queda una alerta con las 2 unidades que faltaron
    alerta = AlertaInventario.objects.get()
    assert alerta.movement == movimiento
    assert alerta.payment == pago
    assert alerta.producto == tinte
    assert alerta.barberia == e.barberia
    assert alerta.missing == 2


def test_con_stock_en_cero_el_cobro_continua_y_alerta_todo(escenario_inventario):
    e = escenario_inventario
    e.mascarilla_negra.stock = 0
    e.mascarilla_negra.save(update_fields=["stock"])

    pago = e.cobrar(e.cita_de(e.mascarilla))

    assert stock_de(e.mascarilla_negra) == 0
    movimiento = MovimientoInventario.objects.get()
    assert movimiento.applied == 0
    assert AlertaInventario.objects.get(payment=pago).missing == 1


def test_el_faltante_queda_en_el_log(escenario_inventario, caplog):
    e = escenario_inventario
    e.mascarilla_negra.stock = 0
    e.mascarilla_negra.save(update_fields=["stock"])

    with caplog.at_level(logging.WARNING, logger="apps.inventario.services"):
        e.cobrar(e.cita_de(e.mascarilla))

    assert "Inventario insuficiente" in caplog.text


def test_el_movimiento_conserva_lo_requerido_aunque_cambie_la_configuracion(
    escenario_inventario,
):
    e = escenario_inventario
    e.cobrar(e.cita_de(e.mascarilla))

    # Cuando luego se cambia la cantidad que consume el servicio
    e.mascarilla.insumos.update(quantity=4)

    # Entonces el historial no cambia
    assert MovimientoInventario.objects.get().requested == 1


def test_descontar_dos_veces_el_mismo_pago_se_rechaza_sin_tocar_el_stock(
    escenario_inventario,
):
    e = escenario_inventario
    pago = e.cobrar(e.cita_de(e.mascarilla))

    # Cuando algo intenta descontar otra vez el mismo pago
    with pytest.raises(IntegrityError), transaction.atomic():
        descontar_insumos(pago, e.mascarilla)

    # Entonces la base lo rechaza y el stock sigue con un solo descuento
    assert stock_de(e.mascarilla_negra) == 9
    assert MovimientoInventario.objects.count() == 1

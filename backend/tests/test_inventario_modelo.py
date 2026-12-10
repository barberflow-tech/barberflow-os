"""Restricciones de los modelos de inventario (HU-14 / SCRUM-105).

PostgreSQL es la ultima red: aunque algun camino se salte el servicio, la base
rechaza stock negativo, insumos repetidos y un doble consumo del mismo pago.
"""

import pytest
from django.db import IntegrityError, transaction

from apps.inventario.models import (
    AlertaInventario,
    InsumoServicio,
    MovimientoInventario,
    Producto,
)

pytestmark = pytest.mark.django_db

Tipo = MovimientoInventario.Tipo


def rechaza(crear) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        crear()


def pago_sin_insumos(e):
    """Un pago real de una cita cuyo servicio no consume nada."""
    return e.cobrar(e.crear_cita())


def consumo(e, pago, **cambios):
    datos = {
        "producto": e.mascarilla_negra,
        "barberia": e.barberia,
        "kind": Tipo.CONSUMPTION,
        "payment": pago,
        "requested": 1,
        "applied": 1,
        "stock_before": 10,
        "stock_after": 9,
        "created_by": e.admin,
    }
    datos.update(cambios)
    return MovimientoInventario.objects.create(**datos)


def test_producto_nuevo_tiene_unidad_por_defecto(escenario_inventario):
    # Dado un producto creado sin unidad
    producto = escenario_inventario.producto("Cera", stock=3)

    # Entonces su unidad es «und»
    assert producto.unit == "und"


def test_stock_negativo_se_rechaza(escenario_inventario):
    # Cuando se intenta guardar un producto con stock -1
    # Entonces la base lo rechaza
    rechaza(lambda: escenario_inventario.producto("Cera", stock=-1))


def test_nombre_repetido_en_la_barberia_se_rechaza_sin_importar_mayusculas(
    escenario_inventario,
):
    # Dado que ya existe «Mascarilla Negra»
    # Cuando se crea «mascarilla negra» en la misma barberia
    # Entonces la base la rechaza
    rechaza(lambda: escenario_inventario.producto("mascarilla negra"))


def test_el_mismo_nombre_en_otra_barberia_se_permite(
    escenario_inventario, otra_barberia
):
    # Cuando otra barberia crea su propia «Mascarilla Negra»
    producto = Producto.objects.create(
        barberia=otra_barberia.barberia, name="Mascarilla Negra"
    )

    # Entonces se guarda
    assert producto.pk is not None


def test_insumo_con_cantidad_cero_se_rechaza(escenario_inventario):
    e = escenario_inventario
    cera = e.producto("Cera")

    rechaza(lambda: e.insumo(e.mascarilla, cera, cantidad=0))


def test_el_mismo_producto_dos_veces_en_un_servicio_se_rechaza(escenario_inventario):
    e = escenario_inventario

    # Dado que «Mascarilla» ya consume «Mascarilla Negra»
    # Cuando se asigna otra vez
    # Entonces la base lo rechaza
    rechaza(lambda: e.insumo(e.mascarilla, e.mascarilla_negra, cantidad=2))


def test_un_pago_no_consume_dos_veces_el_mismo_producto(escenario_inventario):
    e = escenario_inventario
    pago = pago_sin_insumos(e)
    consumo(e, pago)

    # Cuando se registra un segundo consumo del mismo pago y producto
    # Entonces la base lo rechaza: no hay doble descuento
    rechaza(lambda: consumo(e, pago, stock_before=9, stock_after=8))


def test_un_ajuste_no_lleva_pago(escenario_inventario):
    e = escenario_inventario
    pago = pago_sin_insumos(e)

    rechaza(
        lambda: consumo(e, pago, kind=Tipo.ADJUSTMENT, requested=None, applied=None)
    )


def test_un_consumo_sin_pago_se_rechaza(escenario_inventario):
    e = escenario_inventario

    rechaza(lambda: consumo(e, None))


def test_un_consumo_no_aplica_mas_de_lo_requerido(escenario_inventario):
    e = escenario_inventario
    pago = pago_sin_insumos(e)

    rechaza(lambda: consumo(e, pago, applied=2, stock_after=8))


def test_el_stock_final_del_consumo_cuadra_con_lo_aplicado(escenario_inventario):
    e = escenario_inventario
    pago = pago_sin_insumos(e)

    # Cuando el movimiento dice que aplico 1 pero el stock bajo 2
    # Entonces la base lo rechaza
    rechaza(lambda: consumo(e, pago, stock_after=8))


def test_un_ajuste_valido_se_guarda(escenario_inventario):
    e = escenario_inventario

    ajuste = MovimientoInventario.objects.create(
        producto=e.mascarilla_negra,
        barberia=e.barberia,
        kind=Tipo.ADJUSTMENT,
        stock_before=10,
        stock_after=4,
        created_by=e.admin,
    )

    assert ajuste.payment is None


def test_alerta_sin_faltante_se_rechaza(escenario_inventario):
    e = escenario_inventario
    pago = pago_sin_insumos(e)
    movimiento = consumo(e, pago, requested=3, applied=3, stock_after=7)

    rechaza(
        lambda: AlertaInventario.objects.create(
            movement=movimiento,
            producto=e.mascarilla_negra,
            barberia=e.barberia,
            payment=pago,
            missing=0,
        )
    )


def test_la_asignacion_conserva_su_cantidad(escenario_inventario):
    e = escenario_inventario

    insumo = InsumoServicio.objects.get(servicio=e.mascarilla)

    assert insumo.quantity == 1
    assert insumo.producto == e.mascarilla_negra

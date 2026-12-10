"""La migracion del inventario coincide con los modelos y se puede revertir (SCRUM-105)."""

import pytest
from django.core.management import call_command
from django.db import connection

from apps.inventario.models import (
    AlertaInventario,
    InsumoServicio,
    MovimientoInventario,
    Producto,
)

TABLAS = [
    Producto._meta.db_table,
    InsumoServicio._meta.db_table,
    MovimientoInventario._meta.db_table,
    AlertaInventario._meta.db_table,
]

RESTRICCIONES = {
    Producto: {"producto_nombre_unico_por_barberia"},
    InsumoServicio: {"insumo_unico_por_servicio", "insumo_cantidad_positiva"},
    MovimientoInventario: {
        "consumo_unico_por_pago_y_producto",
        "movimiento_coherente_con_su_tipo",
    },
    AlertaInventario: {"alerta_faltante_positivo"},
}


def tablas_existentes() -> set[str]:
    with connection.cursor() as cursor:
        return set(connection.introspection.table_names(cursor))


def restricciones_de(modelo) -> dict:
    with connection.cursor() as cursor:
        return connection.introspection.get_constraints(cursor, modelo._meta.db_table)


@pytest.mark.django_db
def test_no_hay_cambios_de_modelo_sin_migrar():
    # makemigrations --check termina con SystemExit si falta una migracion; lee
    # el historial de migraciones, por eso necesita la base.
    call_command("makemigrations", "inventario", "--check", "--dry-run")


@pytest.mark.django_db
@pytest.mark.parametrize("modelo", RESTRICCIONES, ids=lambda m: m.__name__)
def test_la_base_tiene_las_restricciones_del_modelo(modelo):
    assert RESTRICCIONES[modelo] <= set(restricciones_de(modelo))


@pytest.mark.django_db
def test_el_stock_tiene_un_check_que_impide_negativos():
    checks_de_stock = [
        nombre
        for nombre, datos in restricciones_de(Producto).items()
        if datos["check"] and datos["columns"] == ["stock"]
    ]

    assert checks_de_stock


@pytest.mark.django_db(transaction=True)
def test_la_migracion_se_revierte_y_se_vuelve_a_aplicar():
    try:
        # Cuando se revierte la app hasta cero
        call_command("migrate", "inventario", "zero", verbosity=0)

        # Entonces sus tablas desaparecen sin tocar las demas
        assert not set(TABLAS) & tablas_existentes()
        assert "finanzas_pago" in tablas_existentes()
    finally:
        call_command("migrate", "inventario", verbosity=0)

    # Y al aplicarla de nuevo vuelven todas
    assert set(TABLAS) <= tablas_existentes()

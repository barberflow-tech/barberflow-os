"""Concurrencia real del descuento de insumos contra PostgreSQL (SCRUM-105).

Usan django_db(transaction=True): cada hilo abre su conexion y hace COMMIT de
verdad. Reutilizan `ejecutar_a_la_vez` de las pruebas de concurrencia del cobro.
"""

import threading
import time

import pytest
from django.db import connection

from apps.finanzas import services as finanzas
from apps.inventario import services as inventario
from apps.inventario.models import AlertaInventario, MovimientoInventario
from tests.test_concurrencia_registrar_pago import (
    ESPERA_MAXIMA,
    ejecutar_a_la_vez,
    sesiones_esperando_bloqueo,
)

pytestmark = pytest.mark.django_db(transaction=True)


def stock_de(producto) -> int:
    producto.refresh_from_db()
    return producto.stock


def intento_de_cobro(e, cita, resultados: list[str]):
    def cobrar():
        try:
            e.cobrar(cita)
            resultados.append("cobrado")
        except finanzas.PagoYaRegistradoError:
            resultados.append("rechazado")

    return cobrar


def en_su_conexion(tarea, nombre: str = "") -> threading.Thread:
    """Hilo que corre `tarea` con su propia conexion y la cierra al terminar."""

    def correr():
        try:
            tarea()
        finally:
            connection.close()

    return threading.Thread(target=correr, name=nombre or None)


def esperar_sesion_bloqueada() -> int:
    """Espera hasta ESPERA_MAXIMA a que alguna sesion quede esperando un lock."""
    limite = time.monotonic() + ESPERA_MAXIMA
    while sesiones_esperando_bloqueo() == 0 and time.monotonic() < limite:
        time.sleep(0.05)
    return sesiones_esperando_bloqueo()


def pausar_tras_bloquear_productos(monkeypatch, *, en_hilo: str = ""):
    """Pausa el cobro con los productos ya bloqueados; devuelve (leidos, seguir)."""
    leidos = threading.Event()
    seguir = threading.Event()
    bloquear_original = inventario.bloquear_productos

    def bloquear_y_pausar(ids):
        productos = bloquear_original(ids)
        if not en_hilo or threading.current_thread().name == en_hilo:
            leidos.set()
            seguir.wait(ESPERA_MAXIMA)
        return productos

    monkeypatch.setattr(inventario, "bloquear_productos", bloquear_y_pausar)
    return leidos, seguir


def test_dos_pagos_que_se_solapan_sobre_el_mismo_producto_no_pierden_unidades(
    escenario_inventario, monkeypatch
):
    """Prueba real de solapamiento: B arranca mientras A tiene el producto leido.

    Con 1 unidad y dos cobros que piden 1, la politica aprobada exige que uno
    descuente 1 y el otro 0 con alerta: nunca dos descuentos sobre la misma
    unidad (actualizacion perdida) ni stock negativo.
    """
    e = escenario_inventario
    e.mascarilla_negra.stock = 1
    e.mascarilla_negra.save(update_fields=["stock"])
    cita_a, cita_b = e.cita_de(e.mascarilla), e.cita_de(e.mascarilla)
    leidos_por_a, seguir_a = pausar_tras_bloquear_productos(monkeypatch, en_hilo="A")
    pagos = {}

    def cobrar(nombre, cita):
        return lambda: pagos.setdefault(nombre, e.cobrar(cita))

    hilo_a = en_su_conexion(cobrar("A", cita_a), "A")
    hilo_b = en_su_conexion(cobrar("B", cita_b), "B")

    # Dado que A ya leyo y bloqueo el producto, con su transaccion abierta
    hilo_a.start()
    try:
        assert leidos_por_a.wait(ESPERA_MAXIMA)

        # Cuando B cobra otra cita que consume el mismo producto
        hilo_b.start()

        # Entonces B espera en PostgreSQL y todavia no descuenta nada
        assert esperar_sesion_bloqueada() == 1
        assert not MovimientoInventario.objects.exists()
    finally:
        seguir_a.set()
        for hilo in (hilo_a, hilo_b):
            if hilo.ident is not None:
                hilo.join(ESPERA_MAXIMA)

    # Y al confirmar A, B descuenta sobre lo que dejo A: 1 -> 0 y luego 0 -> 0
    assert set(pagos) == {"A", "B"}
    assert stock_de(e.mascarilla_negra) == 0
    de_a = MovimientoInventario.objects.get(payment=pagos["A"])
    de_b = MovimientoInventario.objects.get(payment=pagos["B"])
    assert (de_a.stock_before, de_a.applied, de_a.stock_after) == (1, 1, 0)
    assert (de_b.stock_before, de_b.applied, de_b.stock_after) == (0, 0, 0)
    assert AlertaInventario.objects.get().payment == pagos["B"]


def test_dos_cobros_simultaneos_de_la_misma_cita_descuentan_una_vez(
    escenario_inventario,
):
    e = escenario_inventario
    cita = e.cita_de(e.mascarilla)
    resultados: list[str] = []

    # Cuando dos administradores cobran la misma cita a la vez
    ejecutar_a_la_vez([intento_de_cobro(e, cita, resultados)] * 2)

    # Entonces uno cobra, el otro se rechaza y el inventario baja una sola vez
    assert sorted(resultados) == ["cobrado", "rechazado"]
    assert stock_de(e.mascarilla_negra) == 9
    assert MovimientoInventario.objects.count() == 1


def test_cobros_simultaneos_de_citas_distintas_descuentan_sin_perder_unidades(
    escenario_inventario,
):
    e = escenario_inventario
    citas = [e.cita_de(e.mascarilla) for _ in range(4)]
    resultados: list[str] = []

    # Cuando se cobran a la vez cuatro citas que consumen el mismo producto
    ejecutar_a_la_vez([intento_de_cobro(e, cita, resultados) for cita in citas])

    # Entonces cada cobro descuenta sobre el stock que dejo el anterior
    assert resultados == ["cobrado"] * 4
    assert stock_de(e.mascarilla_negra) == 6
    antes = sorted(MovimientoInventario.objects.values_list("stock_before", flat=True))
    assert antes == [7, 8, 9, 10]


def test_cobros_simultaneos_sin_existencias_nunca_dejan_stock_negativo(
    escenario_inventario,
):
    e = escenario_inventario
    e.mascarilla_negra.stock = 2
    e.mascarilla_negra.save(update_fields=["stock"])
    citas = [e.cita_de(e.mascarilla) for _ in range(4)]
    resultados: list[str] = []

    # Cuando cuatro cobros piden 1 unidad y solo hay 2
    ejecutar_a_la_vez([intento_de_cobro(e, cita, resultados) for cita in citas])

    # Entonces todos se cobran, el stock queda en 0 y faltan 2 en las alertas
    assert resultados == ["cobrado"] * 4
    assert stock_de(e.mascarilla_negra) == 0
    aplicados = MovimientoInventario.objects.values_list("applied", flat=True)
    assert sum(aplicados) == 2
    assert AlertaInventario.objects.count() == 2


def test_un_ajuste_durante_el_cobro_espera_y_el_historial_queda_encadenado(
    escenario_inventario, monkeypatch
):
    """El cobro se pausa con los productos ya leidos: el ajuste debe esperar.

    Si el cobro leyera el stock sin bloquearlo, el ajuste se confirmaria en la
    pausa y el consumo quedaria anotado sobre un stock que ya no existe.
    """
    e = escenario_inventario
    cita = e.cita_de(e.mascarilla)
    productos_leidos, seguir_cobro = pausar_tras_bloquear_productos(monkeypatch)

    cobro = en_su_conexion(lambda: e.cobrar(cita))
    ajuste = en_su_conexion(
        lambda: inventario.ajustar_existencias(
            producto_id=e.mascarilla_negra.pk,
            barberia=e.barberia,
            existencias=5,
            usuario=e.admin,
        )
    )

    # Dado un cobro que ya leyo el producto y sigue con la transaccion abierta
    cobro.start()
    try:
        assert productos_leidos.wait(ESPERA_MAXIMA)

        # Cuando el administrador ajusta el stock en ese momento
        ajuste.start()

        # Entonces el ajuste queda esperando el bloqueo del producto
        assert esperar_sesion_bloqueada() == 1
        assert not MovimientoInventario.objects.exists()
    finally:
        seguir_cobro.set()
        for hilo in (cobro, ajuste):
            if hilo.ident is not None:
                hilo.join(ESPERA_MAXIMA)

    # Y el historial queda encadenado: consumo 10 -> 9 y luego ajuste 9 -> 5
    consumo, ajuste_hecho = MovimientoInventario.objects.order_by("pk")
    assert (consumo.stock_before, consumo.stock_after) == (10, 9)
    assert (ajuste_hecho.stock_before, ajuste_hecho.stock_after) == (9, 5)
    assert stock_de(e.mascarilla_negra) == 5

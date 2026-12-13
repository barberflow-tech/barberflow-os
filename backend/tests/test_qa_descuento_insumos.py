"""SCRUM-107 / HU-14: QA del descuento de insumos al facturar.

Prueba lo que entrego SUB-14-B (SCRUM-105): al cobrar una cita por
POST /api/v1/payments se descuentan los productos que consume el servicio, y el
administrador ve el inventario en /api/v1/inventory/... Todo va por HTTP con un
JWT real, como lo usa el frontend. Cubre los cinco puntos de la subtarea:

1. Descuento al facturar: cada producto baja lo que pide el servicio y queda
   su movimiento con lo pedido, lo aplicado y el stock antes y despues.
2. Doble cobro: cobrar otra vez la misma cita da 409 y el inventario no se
   toca; ni siquiera el servicio interno puede descontar dos veces un pago.
3. Cobros simultaneos: contra PostgreSQL real, dos cobros de la misma cita
   descuentan una vez y varios cobros a la vez no pierden ni inventan unidades.
4. Sin existencias: se cobra igual, se descuenta lo que hay sin quedar en
   negativo y la caja recibe la alerta con lo que falto.
5. Permisos: solo el administrador de una barberia activa toca el inventario,
   y cada barberia cobra y descuenta solo lo suyo.

Criterio de aceptacion: el inventario nunca descuenta dos veces el mismo cobro.
Las rutas y los nombres de campos viven en CONTRATO.
"""

import threading

import pytest
from django.core.cache import cache
from django.db import IntegrityError, connection, transaction
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from apps.barberias.models import Barberia, Membresia
from apps.citas.models import Cita
from apps.finanzas.models import Pago
from apps.inventario import services as inventario
from apps.inventario.models import (
    AlertaInventario,
    InsumoServicio,
    MovimientoInventario,
    Producto,
)

pytestmark = pytest.mark.django_db

CONTRATO = {
    "pagos": "/api/v1/payments",
    "recibo": "/api/v1/payments/{id}/receipt",
    "productos": "/api/v1/inventory/products",
    "producto": "/api/v1/inventory/products/{id}",
    "insumos": "/api/v1/inventory/service-supplies",
    "alertas": "inventory_alerts",
    "ya_pagada": "payment_already_registered",
    "no_cobrable": "appointment_not_payable",
}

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


def cobrar(usuario, cita, metodo="CASH"):
    return api_jwt(usuario).post(
        CONTRATO["pagos"], {"appointment": cita.pk, "method": metodo}, format="json"
    )


def stock_de(producto) -> int:
    producto.refresh_from_db()
    return producto.stock


@pytest.fixture
def tienda(escenario_inventario, make_user):
    """`escenario_inventario` con un barbero con cuenta y un servicio de dos productos.

    `mascarilla` consume 1 `mascarilla_negra` (10 en stock).
    `afeitado` consume 2 `toallas` (20) y 3 `cuchillas` (5).
    """
    e = escenario_inventario
    e.barbero.user = make_user("barbero", email="juan-scrum107@barberflow.test")
    e.barbero.save(update_fields=["user"])
    Membresia.objects.create(user=e.barbero.user, barberia=e.barberia)

    e.afeitado = e.servicio_nuevo("Afeitado")
    e.toallas = e.producto("Toalla Caliente", 20)
    e.cuchillas = e.producto("Cuchilla", 5)
    e.insumo(e.afeitado, e.toallas, 2)
    e.insumo(e.afeitado, e.cuchillas, 3)
    return e


# ---------------------------------------------------------------------------
# 1. Descuento al facturar
# ---------------------------------------------------------------------------


def test_facturar_la_mascarilla_descuenta_una_mascarilla_negra(tienda):
    # Dado un servicio que consume 1 Mascarilla Negra y hay 10
    cita = tienda.cita_de(tienda.mascarilla)

    # Cuando el administrador lo cobra
    respuesta = cobrar(tienda.admin, cita)

    # Entonces queda 9, la cita pagada y sin alertas
    assert respuesta.status_code == 201, respuesta.content
    assert respuesta.json()[CONTRATO["alertas"]] == []
    assert stock_de(tienda.mascarilla_negra) == 9
    cita.refresh_from_db()
    assert cita.status == Cita.Estado.PAID


def test_un_servicio_con_varios_productos_descuenta_cada_uno(tienda):
    respuesta = cobrar(tienda.admin, tienda.cita_de(tienda.afeitado))

    assert respuesta.status_code == 201, respuesta.content
    assert stock_de(tienda.toallas) == 18
    assert stock_de(tienda.cuchillas) == 2
    assert stock_de(tienda.mascarilla_negra) == 10


def test_el_movimiento_deja_el_rastro_completo_del_descuento(tienda):
    pago_id = cobrar(tienda.admin, tienda.cita_de(tienda.afeitado)).json()["id"]

    movimiento = MovimientoInventario.objects.get(
        payment_id=pago_id, producto=tienda.cuchillas
    )
    assert movimiento.kind == MovimientoInventario.Tipo.CONSUMPTION
    assert (movimiento.requested, movimiento.applied) == (3, 3)
    assert (movimiento.stock_before, movimiento.stock_after) == (5, 2)
    assert movimiento.barberia == tienda.barberia
    assert movimiento.created_by == tienda.admin
    assert MovimientoInventario.objects.filter(payment_id=pago_id).count() == 2


def test_un_servicio_sin_insumos_no_toca_el_inventario(tienda):
    antes = list(Producto.objects.values_list("pk", "stock"))

    respuesta = cobrar(tienda.admin, tienda.crear_cita())

    assert respuesta.status_code == 201, respuesta.content
    assert respuesta.json()[CONTRATO["alertas"]] == []
    assert list(Producto.objects.values_list("pk", "stock")) == antes
    assert not MovimientoInventario.objects.filter(
        kind=MovimientoInventario.Tipo.CONSUMPTION
    ).exists()


def test_el_inventario_del_admin_muestra_el_stock_ya_descontado(tienda):
    cobrar(tienda.admin, tienda.cita_de(tienda.afeitado))
    cobrar(tienda.admin, tienda.cita_de(tienda.mascarilla))

    lista = api_jwt(tienda.admin).get(CONTRATO["productos"])

    assert lista.status_code == 200
    stock = {fila["name"]: fila["stock"] for fila in lista.json()}
    assert stock == {"Cuchilla": 2, "Mascarilla Negra": 9, "Toalla Caliente": 18}


def test_cambiar_el_insumo_despues_no_reescribe_lo_ya_descontado(tienda):
    pago_id = cobrar(tienda.admin, tienda.cita_de(tienda.mascarilla)).json()["id"]

    InsumoServicio.objects.filter(servicio=tienda.mascarilla).update(quantity=4)
    cobrar(tienda.admin, tienda.cita_de(tienda.mascarilla))

    primero = MovimientoInventario.objects.get(payment_id=pago_id)
    assert (primero.requested, primero.applied) == (1, 1)
    assert stock_de(tienda.mascarilla_negra) == 5


def test_varios_cobros_seguidos_encadenan_el_historial(tienda):
    for _ in range(3):
        assert (
            cobrar(tienda.admin, tienda.cita_de(tienda.mascarilla)).status_code == 201
        )

    movimientos = MovimientoInventario.objects.filter(
        producto=tienda.mascarilla_negra, kind=MovimientoInventario.Tipo.CONSUMPTION
    ).order_by("pk")
    assert [(m.stock_before, m.stock_after) for m in movimientos] == [
        (10, 9),
        (9, 8),
        (8, 7),
    ]


def test_un_ajuste_manual_y_luego_un_cobro_quedan_en_orden(tienda):
    ajuste = api_jwt(tienda.admin).patch(
        CONTRATO["producto"].format(id=tienda.mascarilla_negra.pk),
        {"stock": 4},
        format="json",
    )
    assert ajuste.status_code == 200, ajuste.content

    cobrar(tienda.admin, tienda.cita_de(tienda.mascarilla))

    assert stock_de(tienda.mascarilla_negra) == 3
    consumo = MovimientoInventario.objects.get(
        kind=MovimientoInventario.Tipo.CONSUMPTION
    )
    assert (consumo.stock_before, consumo.stock_after) == (4, 3)


# ---------------------------------------------------------------------------
# 2. Doble cobro
# ---------------------------------------------------------------------------


def test_cobrar_dos_veces_la_misma_cita_descuenta_una_sola_vez(tienda):
    cita = tienda.cita_de(tienda.afeitado)
    assert cobrar(tienda.admin, cita).status_code == 201

    # Cuando se intenta cobrar otra vez, aun con otro metodo
    segundo = cobrar(tienda.admin, cita, metodo="CARD")

    # Entonces 409 y el inventario no se vuelve a tocar
    assert segundo.status_code == 409
    assert segundo.json()["code"] == CONTRATO["ya_pagada"]
    assert stock_de(tienda.toallas) == 18
    assert stock_de(tienda.cuchillas) == 2
    assert Pago.objects.count() == 1
    assert MovimientoInventario.objects.count() == 2


def test_otro_admin_de_la_misma_barberia_tampoco_descuenta_otra_vez(tienda, make_user):
    otro_admin = make_user("admin", email="admin2-scrum107@barberflow.test")
    Membresia.objects.create(user=otro_admin, barberia=tienda.barberia)
    cita = tienda.cita_de(tienda.mascarilla)
    cobrar(tienda.admin, cita)

    assert cobrar(otro_admin, cita).status_code == 409
    assert stock_de(tienda.mascarilla_negra) == 9


@pytest.mark.parametrize(
    "estado",
    [Cita.Estado.PENDING, Cita.Estado.CONFIRMED, Cita.Estado.CANCELLED],
)
def test_una_cita_que_no_se_puede_cobrar_no_descuenta(tienda, estado):
    cita = tienda.crear_cita(estado=estado, servicio=tienda.mascarilla)

    respuesta = cobrar(tienda.admin, cita)

    assert respuesta.status_code == 409
    assert respuesta.json()["code"] == CONTRATO["no_cobrable"]
    assert stock_de(tienda.mascarilla_negra) == 10
    assert not MovimientoInventario.objects.exists()


def test_el_servicio_interno_no_puede_descontar_dos_veces_el_mismo_pago(tienda):
    pago_id = cobrar(tienda.admin, tienda.cita_de(tienda.mascarilla)).json()["id"]
    pago = Pago.objects.get(pk=pago_id)

    # Aunque algun camino llamara otra vez a descontar_insumos con el mismo pago
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            inventario.descontar_insumos(pago, tienda.mascarilla)

    # La base lo rechaza y el stock queda como tras el primer cobro
    assert stock_de(tienda.mascarilla_negra) == 9
    assert MovimientoInventario.objects.filter(payment=pago).count() == 1


# ---------------------------------------------------------------------------
# 3. Cobros simultaneos (PostgreSQL real, cada hilo con su conexion)
# ---------------------------------------------------------------------------


def a_la_vez(peticiones):
    """Lanza cada peticion HTTP en su hilo al mismo tiempo; devuelve las respuestas."""
    barrera = threading.Barrier(len(peticiones))
    respuestas = []

    def correr(peticion):
        try:
            barrera.wait(ESPERA)
            respuestas.append(peticion())
        finally:
            connection.close()

    hilos = [threading.Thread(target=correr, args=(p,)) for p in peticiones]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join(ESPERA * 2)
    return respuestas


@pytest.mark.django_db(transaction=True)
def test_dos_cobros_simultaneos_de_la_misma_cita_descuentan_una_vez(tienda):
    cita = tienda.cita_de(tienda.afeitado)

    respuestas = a_la_vez([lambda: cobrar(tienda.admin, cita)] * 2)

    assert sorted(r.status_code for r in respuestas) == [201, 409]
    assert stock_de(tienda.toallas) == 18
    assert stock_de(tienda.cuchillas) == 2
    assert MovimientoInventario.objects.count() == 2


@pytest.mark.django_db(transaction=True)
def test_cobros_simultaneos_de_citas_distintas_no_pierden_unidades(tienda):
    citas = [tienda.cita_de(tienda.mascarilla) for _ in range(4)]

    respuestas = a_la_vez([lambda c=c: cobrar(tienda.admin, c) for c in citas])

    assert [r.status_code for r in respuestas] == [201] * 4
    assert stock_de(tienda.mascarilla_negra) == 6
    historial = MovimientoInventario.objects.filter(
        producto=tienda.mascarilla_negra
    ).order_by("stock_before")
    assert [(m.stock_before, m.stock_after) for m in historial] == [
        (7, 6),
        (8, 7),
        (9, 8),
        (10, 9),
    ]


@pytest.mark.django_db(transaction=True)
def test_cobros_simultaneos_sin_stock_suficiente_nunca_dejan_negativo(tienda):
    # Dado que solo quedan 2 mascarillas y llegan 5 cobros a la vez
    Producto.objects.filter(pk=tienda.mascarilla_negra.pk).update(stock=2)
    citas = [tienda.cita_de(tienda.mascarilla) for _ in range(5)]

    respuestas = a_la_vez([lambda c=c: cobrar(tienda.admin, c) for c in citas])

    # Entonces todos se cobran, el stock llega a 0 y faltan exactamente 3
    assert [r.status_code for r in respuestas] == [201] * 5
    assert stock_de(tienda.mascarilla_negra) == 0
    alertas = AlertaInventario.objects.filter(producto=tienda.mascarilla_negra)
    assert alertas.count() == 3
    assert sum(a.missing for a in alertas) == 3
    con_alerta = [r for r in respuestas if r.json()[CONTRATO["alertas"]]]
    assert len(con_alerta) == 3


# ---------------------------------------------------------------------------
# 4. Sin existencias
# ---------------------------------------------------------------------------


def test_con_existencias_parciales_descuenta_lo_que_hay_y_alerta_lo_que_falta(
    tienda,
):
    # Dado que el afeitado pide 3 cuchillas y solo hay 1
    Producto.objects.filter(pk=tienda.cuchillas.pk).update(stock=1)

    respuesta = cobrar(tienda.admin, tienda.cita_de(tienda.afeitado))

    # Entonces el cobro pasa, la cuchilla queda en 0 y falta 2
    assert respuesta.status_code == 201, respuesta.content
    assert respuesta.json()[CONTRATO["alertas"]] == [
        {"product_id": tienda.cuchillas.pk, "product_name": "Cuchilla", "missing": 2}
    ]
    assert stock_de(tienda.cuchillas) == 0
    assert stock_de(tienda.toallas) == 18
    movimiento = MovimientoInventario.objects.get(producto=tienda.cuchillas)
    assert (movimiento.requested, movimiento.applied) == (3, 1)


def test_con_stock_en_cero_se_cobra_igual_y_la_cita_queda_pagada(tienda):
    Producto.objects.filter(pk=tienda.mascarilla_negra.pk).update(stock=0)
    cita = tienda.cita_de(tienda.mascarilla)

    respuesta = cobrar(tienda.admin, cita)

    assert respuesta.status_code == 201
    assert respuesta.json()[CONTRATO["alertas"]][0]["missing"] == 1
    assert stock_de(tienda.mascarilla_negra) == 0
    cita.refresh_from_db()
    assert cita.status == Cita.Estado.PAID
    alerta = AlertaInventario.objects.get()
    assert alerta.payment_id == respuesta.json()["id"]
    assert alerta.barberia == tienda.barberia


def test_si_faltan_los_dos_productos_llegan_dos_alertas(tienda):
    Producto.objects.filter(pk__in=[tienda.toallas.pk, tienda.cuchillas.pk]).update(
        stock=0
    )

    respuesta = cobrar(tienda.admin, tienda.cita_de(tienda.afeitado))

    faltantes = {
        a["product_name"]: a["missing"] for a in respuesta.json()["inventory_alerts"]
    }
    assert faltantes == {"Toalla Caliente": 2, "Cuchilla": 3}


def test_el_recibo_del_cliente_no_muestra_las_alertas_de_inventario(tienda):
    Producto.objects.filter(pk=tienda.mascarilla_negra.pk).update(stock=0)
    pago_id = cobrar(tienda.admin, tienda.cita_de(tienda.mascarilla)).json()["id"]

    recibo = api_jwt(tienda.cliente).get(CONTRATO["recibo"].format(id=pago_id))

    assert recibo.status_code == 200, recibo.content
    assert CONTRATO["alertas"] not in recibo.json()
    assert b"Mascarilla Negra" not in recibo.content


def test_reponer_existencias_hace_que_el_siguiente_cobro_no_alerte(tienda):
    Producto.objects.filter(pk=tienda.mascarilla_negra.pk).update(stock=0)
    cobrar(tienda.admin, tienda.cita_de(tienda.mascarilla))

    api_jwt(tienda.admin).patch(
        CONTRATO["producto"].format(id=tienda.mascarilla_negra.pk),
        {"stock": 5},
        format="json",
    )
    respuesta = cobrar(tienda.admin, tienda.cita_de(tienda.mascarilla))

    assert respuesta.json()[CONTRATO["alertas"]] == []
    assert stock_de(tienda.mascarilla_negra) == 4
    assert AlertaInventario.objects.count() == 1


# ---------------------------------------------------------------------------
# 5. Permisos y aislamiento
# ---------------------------------------------------------------------------

RUTAS_ADMIN = [
    ("get", "productos"),
    ("post", "productos"),
    ("get", "insumos"),
    ("post", "insumos"),
]


@pytest.mark.parametrize("metodo,ruta", RUTAS_ADMIN)
def test_visitante_sin_sesion_recibe_401(tienda, metodo, ruta):
    respuesta = getattr(api_jwt(), metodo)(CONTRATO[ruta], {}, format="json")
    assert respuesta.status_code == 401


def test_token_invalido_recibe_401(tienda):
    api = APIClient()
    api.credentials(HTTP_AUTHORIZATION="Bearer token-que-no-existe")

    assert api.get(CONTRATO["productos"]).status_code == 401
    assert (
        api.post(
            CONTRATO["pagos"],
            {"appointment": tienda.cita_de(tienda.mascarilla).pk, "method": "CASH"},
            format="json",
        ).status_code
        == 401
    )
    assert stock_de(tienda.mascarilla_negra) == 10


@pytest.mark.parametrize("quien", ["cliente", "barbero"])
def test_cliente_y_barbero_no_ven_ni_tocan_el_inventario(tienda, quien):
    usuario = tienda.cliente if quien == "cliente" else tienda.barbero.user
    api = api_jwt(usuario)

    assert api.get(CONTRATO["productos"]).status_code == 403
    assert api.get(CONTRATO["insumos"]).status_code == 403
    assert (
        api.patch(
            CONTRATO["producto"].format(id=tienda.mascarilla_negra.pk),
            {"stock": 0},
            format="json",
        ).status_code
        == 403
    )
    assert (
        api.post(
            CONTRATO["insumos"],
            {
                "service_id": tienda.afeitado.pk,
                "product_id": tienda.mascarilla_negra.pk,
                "quantity": 1,
            },
            format="json",
        ).status_code
        == 403
    )
    assert stock_de(tienda.mascarilla_negra) == 10
    assert InsumoServicio.objects.count() == 3


@pytest.mark.parametrize("quien", ["cliente", "barbero"])
def test_cliente_y_barbero_no_pueden_cobrar_ni_descontar(tienda, quien):
    usuario = tienda.cliente if quien == "cliente" else tienda.barbero.user

    respuesta = cobrar(usuario, tienda.cita_de(tienda.mascarilla))

    assert respuesta.status_code == 403
    assert stock_de(tienda.mascarilla_negra) == 10
    assert not Pago.objects.exists()


def test_admin_sin_barberia_recibe_403_y_no_descuenta(tienda, make_user):
    huerfano = make_user("admin", email="sin-barberia-107@barberflow.test")

    assert api_jwt(huerfano).get(CONTRATO["productos"]).status_code == 403
    assert cobrar(huerfano, tienda.cita_de(tienda.mascarilla)).status_code == 403
    assert stock_de(tienda.mascarilla_negra) == 10


def test_admin_de_barberia_inactiva_recibe_403_y_no_descuenta(tienda):
    Barberia.objects.filter(pk=tienda.barberia.pk).update(is_active=False)

    assert api_jwt(tienda.admin).get(CONTRATO["productos"]).status_code == 403
    assert cobrar(tienda.admin, tienda.cita_de(tienda.mascarilla)).status_code == 403
    assert stock_de(tienda.mascarilla_negra) == 10


def test_admin_ajeno_no_puede_cobrar_una_cita_de_otra_barberia(tienda, otra_barberia):
    respuesta = cobrar(otra_barberia.admin, tienda.cita_de(tienda.mascarilla))

    assert respuesta.status_code == 404
    assert stock_de(tienda.mascarilla_negra) == 10
    assert not MovimientoInventario.objects.exists()


def test_admin_ajeno_no_ve_ni_ajusta_productos_de_otra_barberia(tienda, otra_barberia):
    api = api_jwt(otra_barberia.admin)

    assert api.get(CONTRATO["productos"]).json() == []
    assert api.get(CONTRATO["insumos"]).json() == []
    ajuste = api.patch(
        CONTRATO["producto"].format(id=tienda.mascarilla_negra.pk),
        {"stock": 0},
        format="json",
    )
    assert ajuste.status_code == 404
    assert stock_de(tienda.mascarilla_negra) == 10


def test_no_se_puede_amarrar_un_producto_ajeno_a_un_servicio_propio(
    tienda, otra_barberia
):
    # Si se pudiera, cobrar en la otra barberia descontaria nuestro inventario
    respuesta = api_jwt(otra_barberia.admin).post(
        CONTRATO["insumos"],
        {
            "service_id": otra_barberia.servicio.pk,
            "product_id": tienda.mascarilla_negra.pk,
            "quantity": 1,
        },
        format="json",
    )

    assert respuesta.status_code == 404
    assert not InsumoServicio.objects.filter(servicio=otra_barberia.servicio).exists()


def test_cobrar_en_otra_barberia_no_toca_nuestro_inventario(tienda, otra_barberia):
    propio = Producto.objects.create(
        barberia=otra_barberia.barberia, name="Mascarilla Negra", stock=3
    )
    InsumoServicio.objects.create(
        servicio=otra_barberia.servicio, producto=propio, quantity=1
    )
    cita = tienda.crear_cita(
        barberia=otra_barberia.barberia,
        barbero=otra_barberia.barbero,
        servicio=otra_barberia.servicio,
    )

    respuesta = cobrar(otra_barberia.admin, cita)

    assert respuesta.status_code == 201, respuesta.content
    assert stock_de(propio) == 2
    assert stock_de(tienda.mascarilla_negra) == 10
    movimiento = MovimientoInventario.objects.get()
    assert movimiento.barberia == otra_barberia.barberia

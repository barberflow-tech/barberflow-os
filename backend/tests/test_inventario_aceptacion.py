"""Criterios de aceptacion de HU-14 (SCRUM-22) y SUB-14-B (SCRUM-105).

Todo por la API, como lo usan la pantalla de inventario y la caja:
- Dado que «Mascarilla» requiere 1 «Mascarilla Negra», cuando se factura,
  entonces el inventario baja 1 unidad, una sola vez.
- Si no hay existencias, se cobra y se avisa.
"""

from decimal import Decimal

import pytest

from apps.catalogo.models import Servicio

pytestmark = pytest.mark.django_db

PRODUCTOS = "/api/v1/inventory/products"
INSUMOS = "/api/v1/inventory/service-supplies"
PAGOS = "/api/v1/payments"


@pytest.fixture
def caja(escenario_cobro, api_de):
    """El administrador configurando el inventario y cobrando por la API."""
    e = escenario_cobro
    api = api_de(e.admin)

    def crear_producto(nombre, stock):
        respuesta = api.post(PRODUCTOS, {"name": nombre, "stock": stock}, format="json")
        assert respuesta.status_code == 201, respuesta.content
        return respuesta.json()["id"]

    def asignar(servicio, producto_id, cantidad):
        respuesta = api.post(
            INSUMOS,
            {
                "service_id": servicio.pk,
                "product_id": producto_id,
                "quantity": cantidad,
            },
            format="json",
        )
        assert respuesta.status_code == 201, respuesta.content

    def cobrar(servicio):
        cita = e.crear_cita(servicio=servicio)
        return api.post(
            PAGOS, {"appointment": cita.pk, "method": "CASH"}, format="json"
        )

    def existencias():
        return {p["name"]: p["stock"] for p in api.get(PRODUCTOS).json()}

    def servicio(nombre):
        return Servicio.objects.create(
            barberia=e.barberia,
            name=nombre,
            price=Decimal("20000.00"),
            duration_minutes=30,
        )

    e.api = api
    e.crear_producto = crear_producto
    e.asignar = asignar
    e.cobrar = cobrar
    e.existencias = existencias
    e.nuevo_servicio = servicio
    return e


def test_facturar_la_mascarilla_descuenta_una_mascarilla_negra(caja):
    # Dado que el servicio «Mascarilla» requiere 1 «Mascarilla Negra»
    mascarilla = caja.nuevo_servicio("Mascarilla")
    negra = caja.crear_producto("Mascarilla Negra", 10)
    caja.asignar(mascarilla, negra, 1)

    # Cuando se factura el servicio
    respuesta = caja.cobrar(mascarilla)

    # Entonces el inventario disminuye una unidad
    assert respuesta.status_code == 201, respuesta.content
    assert caja.existencias()["Mascarilla Negra"] == 9


def test_el_mismo_cobro_no_descuenta_dos_veces(caja):
    mascarilla = caja.nuevo_servicio("Mascarilla")
    negra = caja.crear_producto("Mascarilla Negra", 10)
    caja.asignar(mascarilla, negra, 1)
    cita = caja.crear_cita(servicio=mascarilla)
    cuerpo = {"appointment": cita.pk, "method": "CASH"}

    # Cuando la caja envia el mismo cobro dos veces
    primera = caja.api.post(PAGOS, cuerpo, format="json")
    segunda = caja.api.post(PAGOS, cuerpo, format="json")

    # Entonces el segundo se rechaza y el inventario bajo una sola vez
    assert (primera.status_code, segunda.status_code) == (201, 409)
    assert caja.existencias()["Mascarilla Negra"] == 9


def test_varios_servicios_descuentan_cada_uno_sus_productos(caja):
    # Dado dos servicios con insumos distintos y uno compartido
    mascarilla = caja.nuevo_servicio("Mascarilla")
    color = caja.nuevo_servicio("Color")
    negra = caja.crear_producto("Mascarilla Negra", 10)
    tinte = caja.crear_producto("Tinte", 6)
    guantes = caja.crear_producto("Guantes", 20)
    caja.asignar(mascarilla, negra, 1)
    caja.asignar(mascarilla, guantes, 2)
    caja.asignar(color, tinte, 3)
    caja.asignar(color, guantes, 2)

    # Cuando se factura una mascarilla y un color
    assert caja.cobrar(mascarilla).status_code == 201
    assert caja.cobrar(color).status_code == 201

    # Entonces cada producto baja lo que le corresponde
    assert caja.existencias() == {"Guantes": 16, "Mascarilla Negra": 9, "Tinte": 3}


def test_sin_existencias_se_cobra_y_se_avisa(caja):
    mascarilla = caja.nuevo_servicio("Mascarilla")
    negra = caja.crear_producto("Mascarilla Negra", 0)
    caja.asignar(mascarilla, negra, 1)

    # Cuando se factura sin existencias
    respuesta = caja.cobrar(mascarilla)

    # Entonces el cobro continua, la caja recibe la alerta y el stock no es negativo
    assert respuesta.status_code == 201, respuesta.content
    assert respuesta.json()["payment_status"] == "PAID"
    assert respuesta.json()["inventory_alerts"] == [
        {"product_id": negra, "product_name": "Mascarilla Negra", "missing": 1}
    ]
    assert caja.existencias()["Mascarilla Negra"] == 0

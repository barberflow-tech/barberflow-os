"""API del inventario del administrador (HU-14 / SCRUM-105).

El contrato lo fija el frontend ya terminado (SCRUM-106,
`frontend/src/lib/inventarioApi.ts`). Los permisos por rol viven en
`test_rbac_matriz.py`; aqui, el comportamiento con el administrador.
"""

import pytest

from apps.inventario.models import InsumoServicio, MovimientoInventario, Producto

pytestmark = pytest.mark.django_db

PRODUCTOS = "/api/v1/inventory/products"
INSUMOS = "/api/v1/inventory/service-supplies"

Tipo = MovimientoInventario.Tipo


@pytest.fixture
def admin(escenario_inventario, api_de):
    return api_de(escenario_inventario.admin)


def test_lista_solo_los_productos_de_su_barberia(
    escenario_inventario, otra_barberia, admin
):
    e = escenario_inventario
    Producto.objects.create(barberia=otra_barberia.barberia, name="Ajeno", stock=1)

    respuesta = admin.get(PRODUCTOS)

    assert respuesta.status_code == 200
    assert respuesta.json() == [
        {
            "id": e.mascarilla_negra.pk,
            "name": "Mascarilla Negra",
            "unit": "und",
            "stock": 10,
        }
    ]


def test_crear_un_producto_con_existencias_deja_su_ajuste_inicial(
    escenario_inventario, admin
):
    respuesta = admin.post(
        PRODUCTOS, {"name": "Cera", "unit": "frasco", "stock": 4}, format="json"
    )

    assert respuesta.status_code == 201, respuesta.content
    datos = respuesta.json()
    assert (datos["name"], datos["unit"], datos["stock"]) == ("Cera", "frasco", 4)
    ajuste = MovimientoInventario.objects.get(producto_id=datos["id"])
    assert (ajuste.kind, ajuste.stock_before, ajuste.stock_after) == (
        Tipo.ADJUSTMENT,
        0,
        4,
    )


def test_crear_un_producto_repetido_responde_409(escenario_inventario, admin):
    respuesta = admin.post(PRODUCTOS, {"name": "mascarilla negra"}, format="json")

    assert respuesta.status_code == 409
    assert respuesta.json()["code"] == "product_already_exists"


def test_crear_un_producto_con_stock_negativo_responde_400(escenario_inventario, admin):
    respuesta = admin.post(PRODUCTOS, {"name": "Cera", "stock": -1}, format="json")

    assert respuesta.status_code == 400
    assert not Producto.objects.filter(name="Cera").exists()


@pytest.mark.parametrize("campo", ["stock", "quantity"])
def test_ajustar_la_cantidad_la_cambia_y_deja_el_movimiento(
    escenario_inventario, admin, campo
):
    e = escenario_inventario

    # Cuando el administrador corrige la cantidad (como la envia el frontend)
    respuesta = admin.patch(
        f"{PRODUCTOS}/{e.mascarilla_negra.pk}", {campo: 4}, format="json"
    )

    # Entonces la lista la refleja y queda el ajuste 10 -> 4
    assert respuesta.status_code == 200, respuesta.content
    assert respuesta.json()["stock"] == 4
    ajuste = MovimientoInventario.objects.get()
    assert (ajuste.kind, ajuste.stock_before, ajuste.stock_after) == (
        Tipo.ADJUSTMENT,
        10,
        4,
    )
    assert ajuste.created_by == e.admin


def test_ajustar_con_stock_y_quantity_iguales_se_acepta(escenario_inventario, admin):
    e = escenario_inventario

    respuesta = admin.patch(
        f"{PRODUCTOS}/{e.mascarilla_negra.pk}",
        {"stock": 7, "quantity": 7},
        format="json",
    )

    assert respuesta.status_code == 200
    assert respuesta.json()["stock"] == 7


@pytest.mark.parametrize(
    "cuerpo", [{"stock": 7, "quantity": 8}, {"stock": -1}, {}], ids=str
)
def test_ajuste_invalido_responde_400_y_no_cambia_nada(
    escenario_inventario, admin, cuerpo
):
    e = escenario_inventario

    respuesta = admin.patch(
        f"{PRODUCTOS}/{e.mascarilla_negra.pk}", cuerpo, format="json"
    )

    assert respuesta.status_code == 400
    e.mascarilla_negra.refresh_from_db()
    assert e.mascarilla_negra.stock == 10
    assert not MovimientoInventario.objects.exists()


def test_ajustar_al_mismo_valor_no_deja_movimiento(escenario_inventario, admin):
    e = escenario_inventario

    respuesta = admin.patch(
        f"{PRODUCTOS}/{e.mascarilla_negra.pk}", {"stock": 10}, format="json"
    )

    assert respuesta.status_code == 200
    assert not MovimientoInventario.objects.exists()


def test_ajustar_un_producto_de_otra_barberia_responde_404(
    escenario_inventario, otra_barberia, admin
):
    ajeno = Producto.objects.create(
        barberia=otra_barberia.barberia, name="Ajeno", stock=3
    )

    respuesta = admin.patch(f"{PRODUCTOS}/{ajeno.pk}", {"stock": 0}, format="json")

    assert respuesta.status_code == 404
    ajeno.refresh_from_db()
    assert ajeno.stock == 3


def test_lista_las_asignaciones_con_sus_nombres(escenario_inventario, admin):
    e = escenario_inventario

    respuesta = admin.get(INSUMOS)

    assert respuesta.status_code == 200
    assert respuesta.json() == [
        {
            "id": InsumoServicio.objects.get().pk,
            "service_id": e.mascarilla.pk,
            "service_name": "Mascarilla",
            "product_id": e.mascarilla_negra.pk,
            "product_name": "Mascarilla Negra",
            "quantity": 1,
        }
    ]


def test_asignar_un_insumo_a_un_servicio(escenario_inventario, admin):
    e = escenario_inventario
    cera = e.producto("Cera", stock=5)

    # Cuando el administrador indica que el corte consume 2 de cera
    respuesta = admin.post(
        INSUMOS,
        {"service_id": e.servicio.pk, "product_id": cera.pk, "quantity": 2},
        format="json",
    )

    # Entonces queda asignado con el contrato del frontend
    assert respuesta.status_code == 201, respuesta.content
    assert respuesta.json() | {"id": None} == {
        "id": None,
        "service_id": e.servicio.pk,
        "service_name": "Corte Clasico",
        "product_id": cera.pk,
        "product_name": "Cera",
        "quantity": 2,
    }


def test_asignar_otra_vez_el_mismo_producto_responde_409(escenario_inventario, admin):
    e = escenario_inventario

    respuesta = admin.post(
        INSUMOS,
        {
            "service_id": e.mascarilla.pk,
            "product_id": e.mascarilla_negra.pk,
            "quantity": 3,
        },
        format="json",
    )

    assert respuesta.status_code == 409
    assert respuesta.json()["code"] == "supply_already_assigned"
    assert InsumoServicio.objects.get().quantity == 1


def test_asignar_con_un_servicio_de_otra_barberia_responde_404(
    escenario_inventario, otra_barberia, admin
):
    e = escenario_inventario

    respuesta = admin.post(
        INSUMOS,
        {
            "service_id": otra_barberia.servicio.pk,
            "product_id": e.mascarilla_negra.pk,
            "quantity": 1,
        },
        format="json",
    )

    assert respuesta.status_code == 404


def test_asignar_un_producto_de_otra_barberia_responde_404(
    escenario_inventario, otra_barberia, admin
):
    e = escenario_inventario
    ajeno = Producto.objects.create(barberia=otra_barberia.barberia, name="Ajeno")

    respuesta = admin.post(
        INSUMOS,
        {"service_id": e.servicio.pk, "product_id": ajeno.pk, "quantity": 1},
        format="json",
    )

    assert respuesta.status_code == 404


def test_asignar_con_cantidad_cero_responde_400(escenario_inventario, admin):
    e = escenario_inventario
    cera = e.producto("Cera")

    respuesta = admin.post(
        INSUMOS,
        {"service_id": e.servicio.pk, "product_id": cera.pk, "quantity": 0},
        format="json",
    )

    assert respuesta.status_code == 400
    assert not InsumoServicio.objects.filter(producto=cera).exists()

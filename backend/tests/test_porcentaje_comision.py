"""SCRUM-82: configuración administrativa del porcentaje de comisión."""

from decimal import Decimal

import pytest

from apps.barberias.models import Membresia
from apps.barberos.models import Barbero

pytestmark = pytest.mark.django_db


def url_comision(barbero):
    return f"/api/v1/barbers/{barbero.pk}/commission"


def test_barbero_nuevo_tiene_porcentaje_cero(escenario_cobro):
    # Dado un barbero sin porcentaje asignado, entonces su valor es cero.
    barbero = Barbero.objects.get(pk=escenario_cobro.barbero.pk)
    assert barbero.commission_percent == Decimal("0.00")


@pytest.mark.parametrize("valor", ["0", "40.25", "100"])
def test_admin_persiste_porcentajes_validos(escenario_cobro, api_de, valor):
    # Dado un administrador con membresía, cuando actualiza un barbero propio,
    # entonces el porcentaje se guarda y la API devuelve el valor actualizado.
    e = escenario_cobro
    respuesta = api_de(e.admin).patch(
        url_comision(e.barbero), {"commission_percent": valor}, format="json"
    )
    assert respuesta.status_code == 200
    e.barbero.refresh_from_db()
    assert Decimal(respuesta.json()["commission_percent"]) == Decimal(valor)
    assert e.barbero.commission_percent == Decimal(valor)


@pytest.mark.parametrize("valor", ["101", "-0.01", "40.001", None])
def test_admin_no_puede_persistir_porcentajes_invalidos(escenario_cobro, api_de, valor):
    e = escenario_cobro
    respuesta = api_de(e.admin).patch(
        url_comision(e.barbero), {"commission_percent": valor}, format="json"
    )
    assert respuesta.status_code == 400
    e.barbero.refresh_from_db()
    assert e.barbero.commission_percent == Decimal("0.00")


def test_admin_no_puede_modificar_otra_barberia(escenario_cobro, otra_barberia, api_de):
    barbero_ajeno = otra_barberia.barbero
    respuesta = api_de(escenario_cobro.admin).patch(
        url_comision(barbero_ajeno), {"commission_percent": "40.00"}, format="json"
    )
    assert respuesta.status_code == 404
    barbero_ajeno.refresh_from_db()
    assert barbero_ajeno.commission_percent == Decimal("0.00")


@pytest.mark.parametrize(
    "rol,codigo",
    [(None, 401), ("cliente", 403), ("barbero", 403), ("admin", 403)],
)
def test_patch_requiere_rol_admin_y_membresia(
    escenario_cobro, api_de, make_user, rol, codigo
):
    e = escenario_cobro
    actor = make_user(rol, email=f"actor-{rol}@barberflow.test") if rol else None
    if rol == "barbero":
        Membresia.objects.create(barberia=e.barberia, user=actor)
        e.barbero.user = actor
        e.barbero.save(update_fields=["user"])
    respuesta = api_de(actor).patch(
        url_comision(e.barbero), {"commission_percent": "40.00"}, format="json"
    )
    assert respuesta.status_code == codigo
    e.barbero.refresh_from_db()
    assert e.barbero.commission_percent == Decimal("0.00")

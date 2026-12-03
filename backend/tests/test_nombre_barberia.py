"""La barbería de demostración pasa a llamarse como el negocio."""

from importlib import import_module

import pytest
from django.apps import apps

from apps.barberias.models import Barberia
from apps.catalogo.context import obtener_barberia_catalogo

pytestmark = pytest.mark.django_db

migracion = import_module("apps.barberias.migrations.0002_nombre_barberia_thiago")


def test_la_migracion_renombra_la_misma_barberia_y_se_puede_revertir():
    barberia = Barberia.objects.create(name=migracion.ANTERIOR)

    migracion.aplicar(apps, None)

    assert obtener_barberia_catalogo().pk == barberia.pk
    migracion.revertir(apps, None)
    barberia.refresh_from_db()
    assert barberia.name == migracion.ANTERIOR


def test_la_migracion_no_duplica_el_nombre_si_ya_existe():
    anterior = Barberia.objects.create(name=migracion.ANTERIOR)
    Barberia.objects.create(name=migracion.NUEVO)

    migracion.aplicar(apps, None)

    anterior.refresh_from_db()
    assert anterior.name == migracion.ANTERIOR

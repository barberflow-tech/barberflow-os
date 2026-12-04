"""Modelo `Calificacion` (HU-19 / SCRUM-99): una nota por cita, de 1 a 5 y un comentario corto.

Prueban las restricciones de `apps.calificaciones.models.Calificacion`.
"""

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from apps.calificaciones.models import Calificacion

pytestmark = pytest.mark.django_db


def test_una_cita_admite_una_sola_calificacion(escenario_calificacion):
    e = escenario_calificacion
    cita = e.cita()
    e.calificar(cita)

    with pytest.raises(IntegrityError), transaction.atomic():
        e.calificar(cita, estrellas=4)

    assert Calificacion.objects.count() == 1


@pytest.mark.parametrize("estrellas", [-1, 0, 6])
def test_la_base_rechaza_estrellas_fuera_de_1_a_5(escenario_calificacion, estrellas):
    e = escenario_calificacion

    with pytest.raises(IntegrityError), transaction.atomic():
        e.calificar(e.cita(), estrellas=estrellas)


@pytest.mark.parametrize("estrellas", [1, 3, 5])
def test_las_estrellas_de_1_a_5_se_guardan(escenario_calificacion, estrellas):
    e = escenario_calificacion

    calificacion = e.calificar(e.cita(), estrellas=estrellas)

    calificacion.refresh_from_db()
    assert calificacion.stars == estrellas


def test_un_comentario_de_300_caracteres_es_valido(escenario_calificacion):
    e = escenario_calificacion
    calificacion = e.calificar(e.cita(), comentario="x" * 300)

    calificacion.full_clean()


def test_un_comentario_de_301_caracteres_no_es_valido(escenario_calificacion):
    e = escenario_calificacion
    calificacion = e.calificar(e.cita())
    calificacion.comment = "x" * 301

    with pytest.raises(ValidationError) as error:
        calificacion.full_clean()

    assert "comment" in error.value.message_dict


def test_el_comentario_es_opcional(escenario_calificacion):
    e = escenario_calificacion

    calificacion = e.calificar(e.cita())

    calificacion.refresh_from_db()
    assert calificacion.comment == ""


def test_la_calificacion_conserva_cita_cliente_y_barbero(escenario_calificacion):
    e = escenario_calificacion
    cita = e.cita()

    calificacion = e.calificar(cita)

    assert cita.rating == calificacion
    assert list(e.cliente.calificaciones_dadas.all()) == [calificacion]
    assert list(e.barbero.calificaciones.all()) == [calificacion]

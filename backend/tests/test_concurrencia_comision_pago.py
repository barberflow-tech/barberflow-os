"""Concurrencia real de la comision contra PostgreSQL (HU-12 / SCRUM-81).

Usan django_db(transaction=True): cada hilo abre su propia conexion y sus
transacciones hacen COMMIT de verdad (ver test_concurrencia_registrar_pago.py).
"""

import threading
from decimal import Decimal

import pytest
from django.db import IntegrityError, connection, transaction

from apps.barberos.models import Barbero
from apps.finanzas import services
from apps.finanzas.models import Comision, Pago

ESPERA_MAXIMA = 15
URL_PAGOS = "/api/v1/payments"

pytestmark = pytest.mark.django_db(transaction=True)


def cobrar(escenario, cita):
    return services.registrar_pago(
        cita_id=cita.pk,
        barberia=escenario.barberia,
        administrador=escenario.admin,
        metodo=Pago.Metodo.CASH,
    )


def ejecutar_a_la_vez(tareas) -> list:
    """Lanza cada tarea en su hilo, todas a la vez, y devuelve sus resultados.

    Cada resultado es el valor devuelto o la excepcion que lanzo la tarea.
    """
    barrera = threading.Barrier(len(tareas))
    resultados: list = [None] * len(tareas)

    def correr(posicion, tarea):
        try:
            barrera.wait(ESPERA_MAXIMA)
            resultados[posicion] = tarea()
        except Exception as error:  # se devuelve para comprobarlo
            resultados[posicion] = error
        finally:
            connection.close()

    hilos = [
        threading.Thread(target=correr, args=(posicion, tarea))
        for posicion, tarea in enumerate(tareas)
    ]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join(ESPERA_MAXIMA)
    return resultados


def test_dos_cobros_simultaneos_de_la_misma_cita_dejan_una_sola_comision(
    escenario_cobro,
):
    # Dado dos cobros a la vez de la misma cita, cuando ambos corren, entonces
    # uno cobra y el otro se rechaza: queda un pago y una sola comision.
    e = escenario_cobro
    Barbero.objects.filter(pk=e.barbero.pk).update(commission_percent=Decimal("40"))
    cita = e.crear_cita()

    resultados = ejecutar_a_la_vez([lambda: cobrar(e, cita), lambda: cobrar(e, cita)])

    cobrados = [r for r in resultados if isinstance(r, Pago)]
    rechazados = [
        r for r in resultados if isinstance(r, services.PagoYaRegistradoError)
    ]
    assert len(cobrados) == 1, resultados
    assert len(rechazados) == 1, resultados
    assert Pago.objects.count() == 1
    assert Comision.objects.count() == 1
    assert services.saldo_pendiente(e.barbero) == Decimal("10000")


def generar_comision_en_su_transaccion(pago, barbero):
    with transaction.atomic():
        return services._crear_comision(pago, barbero)


def test_caso_6_dos_procesos_que_generan_la_comision_del_mismo_pago_dejan_una_sola(
    escenario_cobro,
):
    # Dado un pago sin comision, cuando dos procesos intentan generarla a la
    # vez, entonces uno la guarda y la base de datos rechaza al otro: persiste
    # una sola.
    e = escenario_cobro
    Barbero.objects.filter(pk=e.barbero.pk).update(commission_percent=Decimal("40"))
    e.barbero.refresh_from_db()
    pago = cobrar(e, e.crear_cita())
    Comision.objects.filter(payment=pago).delete()

    resultados = ejecutar_a_la_vez(
        [
            lambda: generar_comision_en_su_transaccion(pago, e.barbero),
            lambda: generar_comision_en_su_transaccion(pago, e.barbero),
        ]
    )

    creadas = [r for r in resultados if isinstance(r, Comision)]
    rechazadas = [r for r in resultados if isinstance(r, IntegrityError)]
    assert len(creadas) == 1, resultados
    assert len(rechazadas) == 1, resultados
    assert Comision.objects.filter(payment=pago).count() == 1
    assert services.saldo_pendiente(e.barbero) == Decimal("10000")


def test_caso_6_dos_cobros_simultaneos_por_la_api_dejan_una_sola_comision(
    escenario_cobro, api_de
):
    # Dado dos peticiones de cobro de la misma cita a la vez, cuando ambas
    # llegan a la API, entonces una responde 201 y la otra 409, y persiste una
    # sola comision.
    e = escenario_cobro
    Barbero.objects.filter(pk=e.barbero.pk).update(commission_percent=Decimal("40"))
    cita = e.crear_cita()

    def cobrar_por_api():
        return api_de(e.admin).post(
            URL_PAGOS, {"appointment": cita.pk, "method": "CASH"}, format="json"
        )

    resultados = ejecutar_a_la_vez([cobrar_por_api, cobrar_por_api])

    estados = sorted(r.status_code for r in resultados if hasattr(r, "status_code"))
    assert estados == [201, 409], resultados
    assert Pago.objects.count() == 1
    assert Comision.objects.count() == 1
    assert services.saldo_pendiente(e.barbero) == Decimal("10000")


def test_cobros_simultaneos_de_dos_citas_del_mismo_barbero_suman_ambos_al_saldo(
    escenario_cobro,
):
    # Dado dos citas del mismo barbero cobradas a la vez, cuando ambas
    # terminan, entonces cada una tiene su comision y el saldo suma las dos.
    e = escenario_cobro
    Barbero.objects.filter(pk=e.barbero.pk).update(commission_percent=Decimal("40"))
    primera, segunda = e.crear_cita(), e.crear_cita()

    resultados = ejecutar_a_la_vez(
        [lambda: cobrar(e, primera), lambda: cobrar(e, segunda)]
    )

    assert all(isinstance(r, Pago) for r in resultados), resultados
    assert Comision.objects.count() == 2
    assert services.saldo_pendiente(e.barbero) == Decimal("20000")

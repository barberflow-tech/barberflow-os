"""Concurrencia real del cobro contra PostgreSQL (HU-11 / SCRUM-76).

Usan django_db(transaction=True): cada hilo abre su propia conexion y sus
transacciones hacen COMMIT de verdad (ver test_concurrencia_cancelar_cita.py).
"""

import threading
import time

import pytest
from django.db import connection

from apps.citas.models import Cita
from apps.finanzas import services
from apps.finanzas.models import ContadorRecibo, Pago

URL = "/api/v1/payments"
ESPERA_MAXIMA = 15


def cobrar(escenario, cita):
    return services.registrar_pago(
        cita_id=cita.pk,
        barberia=escenario.barberia,
        administrador=escenario.admin,
        metodo=Pago.Metodo.CASH,
    )


def ejecutar_a_la_vez(tareas) -> None:
    """Lanza cada tarea en su hilo, todas a la vez, y espera a que terminen."""
    barrera = threading.Barrier(len(tareas))

    def correr(tarea):
        try:
            barrera.wait(ESPERA_MAXIMA)
            tarea()
        finally:
            connection.close()

    hilos = [threading.Thread(target=correr, args=(tarea,)) for tarea in tareas]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join(ESPERA_MAXIMA)


def sesiones_esperando_bloqueo() -> int:
    """Sesiones de la BD de test bloqueadas esperando un lock de fila."""
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT COUNT(*) FROM pg_stat_activity "
            "WHERE datname = current_database() AND wait_event_type = 'Lock'"
        )
        return cursor.fetchone()[0]


@pytest.mark.django_db(transaction=True)
def test_segundo_cobro_concurrente_por_api_devuelve_409(
    escenario_cobro, api_de, monkeypatch
):
    """Dos POST solapados sobre la misma cita: 201 el primero y 409 el segundo.

    Ambas peticiones ejecutan el registrar_pago real. Solo se pausa la peticion A
    despues de escribir el pago, con la transaccion y los bloqueos abiertos, para
    garantizar que B llega mientras A todavia no ha confirmado.
    """
    pago_de_a_escrito = threading.Event()
    confirmar_a = threading.Event()
    hilos_que_crearon_pago: list[str] = []
    crear_pago_original = services._crear_pago
    marcar_pagada_original = services._marcar_cita_pagada

    def crear_pago_anotando_el_hilo(**datos):
        hilos_que_crearon_pago.append(threading.current_thread().name)
        return crear_pago_original(**datos)

    def marcar_pagada_con_pausa_en_a(cita):
        marcar_pagada_original(cita)
        if threading.current_thread().name == "A":
            pago_de_a_escrito.set()
            confirmar_a.wait(ESPERA_MAXIMA)

    monkeypatch.setattr(services, "_crear_pago", crear_pago_anotando_el_hilo)
    monkeypatch.setattr(services, "_marcar_cita_pagada", marcar_pagada_con_pausa_en_a)

    cita = escenario_cobro.crear_cita()
    respuestas: dict = {}

    def enviar_cobro(nombre, metodo):
        try:
            respuestas[nombre] = api_de(escenario_cobro.admin).post(
                URL, {"appointment": cita.pk, "method": metodo}, format="json"
            )
        finally:
            connection.close()

    hilo_a = threading.Thread(target=enviar_cobro, args=("A", "CASH"), name="A")
    hilo_b = threading.Thread(target=enviar_cobro, args=("B", "CARD"), name="B")

    # Dado que A ya escribio su pago y mantiene la cita bloqueada
    hilo_a.start()
    try:
        assert pago_de_a_escrito.wait(ESPERA_MAXIMA)

        # Cuando B intenta cobrar la misma cita
        hilo_b.start()

        # Entonces B queda esperando en PostgreSQL, todavia sin respuesta
        limite = time.monotonic() + ESPERA_MAXIMA
        while sesiones_esperando_bloqueo() == 0 and time.monotonic() < limite:
            time.sleep(0.05)
        assert sesiones_esperando_bloqueo() == 1
        assert "B" not in respuestas
    finally:
        confirmar_a.set()
        for hilo in (hilo_a, hilo_b):
            if hilo.ident is not None:
                hilo.join(ESPERA_MAXIMA)

    # Y al confirmar A, B se rechaza al releer la cita, sin intentar crear un pago
    assert respuestas["A"].status_code == 201, respuestas["A"].content
    assert respuestas["B"].status_code == 409, respuestas["B"].content
    assert respuestas["B"].json()["code"] == "payment_already_registered"
    assert respuestas["B"].json()["payment_status"] == "PAID"
    assert hilos_que_crearon_pago == ["A"]

    # Un solo pago (el de A) y la cita queda pagada
    pago = Pago.objects.get()
    assert pago.method == Pago.Metodo.CASH
    cita.refresh_from_db()
    assert cita.status == Cita.Estado.PAID

    # Un solo recibo: no se consumio otro numero y el cliente ve unicamente ese
    assert ContadorRecibo.objects.get().last_number == 1
    recibos = api_de(escenario_cobro.cliente).get(f"{URL}/mine").json()
    assert [recibo["id"] for recibo in recibos] == [pago.pk]
    assert recibos[0]["receipt_code"] == respuestas["A"].json()["receipt_code"]


@pytest.mark.django_db(transaction=True)
def test_dos_cobros_simultaneos_de_la_misma_cita_solo_uno_se_aplica(escenario_cobro):
    # Dado dos administradores que cobran la misma cita a la vez (doble clic)
    cita = escenario_cobro.crear_cita()
    resultados: list[str] = []

    def intentar_cobro():
        try:
            cobrar(escenario_cobro, cita)
            resultados.append("cobrado")
        except services.PagoYaRegistradoError:
            resultados.append("rechazado")

    ejecutar_a_la_vez([intentar_cobro, intentar_cobro])

    # Entonces uno cobra y el otro se rechaza, con un solo pago y un solo recibo
    assert sorted(resultados) == ["cobrado", "rechazado"]
    cita.refresh_from_db()
    assert cita.status == Cita.Estado.PAID
    assert Pago.objects.count() == 1
    assert Pago.objects.get().receipt_number == 1
    assert ContadorRecibo.objects.get().last_number == 1


@pytest.mark.django_db(transaction=True)
def test_cobros_simultaneos_de_citas_distintas_numeran_sin_saltos_ni_repetidos(
    escenario_cobro,
):
    # Dado cuatro citas completadas de la misma barberia cobradas a la vez
    citas = [escenario_cobro.crear_cita() for _ in range(4)]
    numeros: list[int] = []

    def tarea_de(cita):
        def cobrar_cita():
            numeros.append(cobrar(escenario_cobro, cita).receipt_number)

        return cobrar_cita

    ejecutar_a_la_vez([tarea_de(cita) for cita in citas])

    # Entonces los recibos son 1, 2, 3 y 4: ninguno repetido y ninguno saltado
    assert sorted(numeros) == [1, 2, 3, 4]
    assert Pago.objects.count() == 4
    assert ContadorRecibo.objects.get().last_number == 4
    assert Cita.objects.filter(status=Cita.Estado.PAID).count() == 4

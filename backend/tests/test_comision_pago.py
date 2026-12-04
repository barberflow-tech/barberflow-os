"""Comision del barbero al cobrar una cita (HU-12 / SCRUM-81).

La comision se crea dentro de la misma transaccion del pago (`registrar_pago`):
se guarda con el pago o no se guarda nada.
"""

from decimal import Decimal

import pytest
from django.db import DatabaseError, IntegrityError, transaction

from apps.barberos.models import Barbero
from apps.catalogo.models import Servicio
from apps.citas.models import Cita
from apps.finanzas import services
from apps.finanzas.models import Comision, ContadorRecibo, EstadoComision, Pago

URL = "/api/v1/payments"

pytestmark = pytest.mark.django_db


def fijar_porcentaje(barbero, porcentaje):
    Barbero.objects.filter(pk=barbero.pk).update(commission_percent=Decimal(porcentaje))


def cita_de(escenario, precio="50000.00", **extra):
    """Una cita completada de un servicio nuevo que cuesta `precio`."""
    servicio = Servicio.objects.create(
        barberia=extra.get("barberia", escenario.barberia),
        name=f"Servicio {precio}",
        price=Decimal(precio),
        duration_minutes=30,
    )
    return escenario.crear_cita(servicio=servicio, **extra)


def cobrar(escenario, cita):
    return services.registrar_pago(
        cita_id=cita.pk,
        barberia=escenario.barberia,
        administrador=escenario.admin,
        metodo=Pago.Metodo.CASH,
    )


def datos_validos(pago):
    """Los campos de una comision correcta para `pago` (50.000 al 40 %)."""
    return {
        "payment": pago,
        "barber": pago.appointment.barber,
        "barberia": pago.barberia,
        "percentage_applied": Decimal("40"),
        "base_amount": pago.amount,
        "commission_amount": Decimal("20000"),
    }


# --- Criterios de aceptacion -------------------------------------------------


def test_barbero_con_40_por_ciento_gana_20000_de_un_servicio_de_50000(escenario_cobro):
    # Dado un barbero con 40 %, cuando se paga un servicio de $50.000, entonces
    # se crea una comision de $20.000 y su saldo pendiente sube $20.000.
    e = escenario_cobro
    fijar_porcentaje(e.barbero, "40")

    pago = cobrar(e, cita_de(e))

    comision = Comision.objects.get(payment=pago)
    assert comision.commission_amount == Decimal("20000")
    assert comision.status == EstadoComision.PENDING
    assert comision.barber == e.barbero
    assert comision.barberia == e.barberia
    assert services.saldo_pendiente(e.barbero) == Decimal("20000")


def test_barbero_con_0_por_ciento_genera_una_comision_de_cero(escenario_cobro):
    # Dado un barbero con 0 %, cuando se paga un servicio, entonces se crea
    # una comision de $0.
    e = escenario_cobro

    pago = cobrar(e, cita_de(e))

    comision = Comision.objects.get(payment=pago)
    assert comision.commission_amount == Decimal("0")
    assert services.saldo_pendiente(e.barbero) == Decimal("0")


def test_repetir_el_cobro_no_crea_una_segunda_comision(escenario_cobro):
    # Dado un pago, cuando se repite la operacion, entonces no se crea una
    # segunda comision.
    e = escenario_cobro
    fijar_porcentaje(e.barbero, "40")
    cita = cita_de(e)
    cobrar(e, cita)

    with pytest.raises(services.PagoYaRegistradoError):
        cobrar(e, cita)

    assert Comision.objects.count() == 1
    assert services.saldo_pendiente(e.barbero) == Decimal("20000")


# --- Valores congelados ------------------------------------------------------


def test_la_comision_guarda_la_base_y_el_porcentaje_del_pago(escenario_cobro):
    # Dado un barbero con 40 %, cuando se cobra, entonces la comision guarda el
    # monto del pago y el porcentaje vigente en ese momento.
    e = escenario_cobro
    fijar_porcentaje(e.barbero, "40")

    pago = cobrar(e, cita_de(e))

    comision = Comision.objects.get(payment=pago)
    assert comision.base_amount == pago.amount == Decimal("50000.00")
    assert comision.percentage_applied == Decimal("40.00")


def test_cambiar_el_porcentaje_no_altera_las_comisiones_anteriores(escenario_cobro):
    # Dado una comision ya creada, cuando el barbero cambia de porcentaje,
    # entonces la anterior no cambia y solo la nueva usa el porcentaje nuevo.
    e = escenario_cobro
    fijar_porcentaje(e.barbero, "40")
    primero = cobrar(e, cita_de(e))
    fijar_porcentaje(e.barbero, "10")

    segundo = cobrar(e, cita_de(e))

    antes = Comision.objects.get(payment=primero)
    despues = Comision.objects.get(payment=segundo)
    assert (antes.percentage_applied, antes.commission_amount) == (
        Decimal("40.00"),
        Decimal("20000"),
    )
    assert (despues.percentage_applied, despues.commission_amount) == (
        Decimal("10.00"),
        Decimal("5000"),
    )
    assert services.saldo_pendiente(e.barbero) == Decimal("25000")


def test_la_comision_redondea_la_mitad_hacia_arriba(escenario_cobro):
    # Dado un resultado de 6.172,5, cuando se cobra, entonces la comision es
    # 6.173 (no 6.172, que daria redondear al par).
    e = escenario_cobro
    fijar_porcentaje(e.barbero, "50")

    pago = cobrar(e, cita_de(e, precio="12345.00"))

    assert Comision.objects.get(payment=pago).commission_amount == Decimal("6173")


# --- Atomicidad --------------------------------------------------------------


def test_un_fallo_al_crear_la_comision_deshace_todo_el_cobro(
    escenario_cobro, monkeypatch
):
    # Dado un fallo al crear la comision, cuando se cobra, entonces no queda
    # pago, comision, numero de recibo consumido ni cita pagada.
    def fallar(pago, barbero):
        raise DatabaseError("fallo simulado")

    monkeypatch.setattr(services, "_crear_comision", fallar)
    e = escenario_cobro
    cita = cita_de(e)

    with pytest.raises(DatabaseError):
        cobrar(e, cita)

    cita.refresh_from_db()
    assert cita.status == Cita.Estado.COMPLETED
    assert not Pago.objects.exists()
    assert not Comision.objects.exists()
    assert not ContadorRecibo.objects.exists()


# --- Quien cobra comision ----------------------------------------------------


def test_barbero_desactivado_conserva_su_comision(escenario_cobro):
    # Dado un barbero desactivado con una cita completada, cuando se cobra,
    # entonces igual recibe su comision.
    e = escenario_cobro
    cita = cita_de(e)
    Barbero.objects.filter(pk=e.barbero.pk).update(
        is_active=False, commission_percent=Decimal("40")
    )

    pago = cobrar(e, cita)

    assert Comision.objects.get(payment=pago).commission_amount == Decimal("20000")


def test_cita_de_visitante_sin_cuenta_tambien_genera_comision(escenario_cobro):
    # Dado un cliente que reservo sin cuenta, cuando se cobra, entonces el
    # barbero recibe su comision.
    e = escenario_cobro
    fijar_porcentaje(e.barbero, "40")

    pago = cobrar(e, cita_de(e, visitante=True))

    assert Comision.objects.get(payment=pago).commission_amount == Decimal("20000")


# --- Saldo pendiente ---------------------------------------------------------


def test_barbero_sin_comisiones_tiene_saldo_cero(escenario_cobro):
    assert services.saldo_pendiente(escenario_cobro.barbero) == Decimal("0")


def test_el_saldo_suma_solo_las_comisiones_del_barbero(escenario_cobro):
    # Dado dos barberos con comisiones, cuando se consulta el saldo, entonces
    # cada uno ve solo las suyas.
    e = escenario_cobro
    otro = Barbero.objects.create(
        barberia=e.barberia, name="Luis", commission_percent=Decimal("50")
    )
    fijar_porcentaje(e.barbero, "40")
    cobrar(e, cita_de(e))
    cobrar(e, cita_de(e))
    cobrar(e, cita_de(e, barbero=otro))

    assert services.saldo_pendiente(e.barbero) == Decimal("40000")
    assert services.saldo_pendiente(otro) == Decimal("25000")
    assert services.saldos_pendientes_por_barbero(e.barberia) == {
        e.barbero.pk: Decimal("40000"),
        otro.pk: Decimal("25000"),
    }


def test_el_saldo_por_barberia_no_mezcla_otros_negocios(escenario_cobro, otra_barberia):
    # Dado comisiones en dos barberias, cuando se consulta el saldo de una,
    # entonces no aparecen los barberos de la otra.
    e, o = escenario_cobro, otra_barberia
    fijar_porcentaje(e.barbero, "40")
    fijar_porcentaje(o.barbero, "40")
    cita_otra = e.crear_cita(
        barberia=o.barberia, barbero=o.barbero, servicio=o.servicio
    )
    services.registrar_pago(
        cita_id=cita_otra.pk,
        barberia=o.barberia,
        administrador=o.admin,
        metodo=Pago.Metodo.CASH,
    )
    cobrar(e, cita_de(e))

    assert services.saldos_pendientes_por_barbero(e.barberia) == {
        e.barbero.pk: Decimal("20000")
    }
    assert services.saldos_pendientes_por_barbero(o.barberia) == {
        o.barbero.pk: Decimal("12000")
    }


# --- Respaldo en la base de datos --------------------------------------------


def test_la_base_de_datos_rechaza_una_segunda_comision_por_pago(escenario_cobro):
    # Dado un pago con comision, cuando se inserta otra, entonces PostgreSQL
    # la rechaza aunque algun camino se salte el servicio.
    e = escenario_cobro
    fijar_porcentaje(e.barbero, "40")
    pago = cobrar(e, cita_de(e))

    with pytest.raises(IntegrityError), transaction.atomic():
        Comision.objects.create(**datos_validos(pago))


@pytest.mark.parametrize(
    "cambios",
    [
        {"percentage_applied": Decimal("101")},
        {"percentage_applied": Decimal("-1")},
        {"base_amount": Decimal("-1")},
        {"commission_amount": Decimal("-1")},
        {"commission_amount": Decimal("19999")},
        {"status": "OTRO"},
    ],
)
def test_la_base_de_datos_rechaza_comisiones_invalidas(escenario_cobro, cambios):
    # Dado una comision con un valor fuera de regla, cuando se inserta,
    # entonces PostgreSQL la rechaza.
    e = escenario_cobro
    fijar_porcentaje(e.barbero, "40")
    pago = cobrar(e, cita_de(e))
    Comision.objects.filter(payment=pago).delete()

    with pytest.raises(IntegrityError), transaction.atomic():
        Comision.objects.create(**{**datos_validos(pago), **cambios})


# --- API: la comision no se expone al cliente --------------------------------


def sin_datos_de_comision(datos) -> bool:
    return not any("commission" in clave or "comision" in clave for clave in datos)


def test_cobrar_por_api_crea_la_comision_y_no_la_expone(escenario_cobro, api_de):
    # Dado un cobro por la API, cuando responde 201, entonces la comision
    # existe en base de datos pero ni el recibo ni "mis pagos" la muestran.
    e = escenario_cobro
    fijar_porcentaje(e.barbero, "40")
    cita = cita_de(e)

    respuesta = api_de(e.admin).post(
        URL, {"appointment": cita.pk, "method": "CASH"}, format="json"
    )

    assert respuesta.status_code == 201, respuesta.content
    datos = respuesta.json()
    assert sin_datos_de_comision(datos)
    comision = Comision.objects.get(payment__appointment=cita)
    assert comision.commission_amount == Decimal("20000")

    recibo = api_de(e.cliente).get(f"{URL}/{datos['id']}/receipt")
    assert recibo.status_code == 200
    assert sin_datos_de_comision(recibo.json())
    mios = api_de(e.cliente).get(f"{URL}/mine")
    assert all(sin_datos_de_comision(pago) for pago in mios.json())


def test_repetir_el_cobro_por_api_devuelve_409_con_una_sola_comision(
    escenario_cobro, api_de
):
    e = escenario_cobro
    fijar_porcentaje(e.barbero, "40")
    cita = cita_de(e)
    cuerpo = {"appointment": cita.pk, "method": "CASH"}
    api_de(e.admin).post(URL, cuerpo, format="json")

    respuesta = api_de(e.admin).post(URL, cuerpo, format="json")

    assert respuesta.status_code == 409
    assert Comision.objects.count() == 1

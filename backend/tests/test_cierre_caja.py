"""Cierre de caja y liquidación de comisiones (HU-15 / SCRUM-109)."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from decimal import Decimal
from threading import Barrier, Event
from time import monotonic, sleep

import pytest
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import PermissionDenied
from django.db import DatabaseError, IntegrityError, connection, transaction
from django.utils import timezone

from apps.barberias.models import Membresia
from apps.barberos.jornada import ZONA_HORARIA_BARBERIA
from apps.barberos.models import Barbero
from apps.citas.models import Cita
from apps.finanzas import services
from apps.finanzas.cierre_caja import (
    CajaSinMovimientosError,
    FechaCierreInvalidaError,
    cerrar_caja,
)
from apps.finanzas.models import CierreCaja, Comision, EstadoComision, Pago
from apps.pagos.models import Abono, EstadoAbono

pytestmark = pytest.mark.django_db
DIA = date(2026, 3, 10)
SIGUIENTE = date(2026, 3, 11)


def momento(dia=DIA, hora=12, minuto=0):
    return datetime(
        dia.year, dia.month, dia.day, hora, minuto, tzinfo=ZONA_HORARIA_BARBERIA
    )


def cobrar(negocio, cita=None, *, cuando=None, metodo=Pago.Metodo.CASH):
    cita = cita or negocio.crear_cita()
    return services.registrar_pago(
        cita_id=cita.pk,
        barberia=negocio.barberia,
        administrador=negocio.admin,
        metodo=metodo,
        ahora=cuando or momento(),
    )


def cerrar(negocio, dia=DIA):
    return cerrar_caja(administrador=negocio.admin, dia=dia, ahora=momento(SIGUIENTE))


def test_consolida_pagos_y_comisiones_por_barbero_con_precision(escenario_cobro):
    e = escenario_cobro
    e.barbero.commission_percent = Decimal("50")
    e.barbero.save(update_fields=["commission_percent"])
    otro = Barbero.objects.create(
        barberia=e.barberia, name="Luis", commission_percent=Decimal("25")
    )
    primera = e.crear_cita()
    primera.price = Decimal("20000.10")
    primera.save(update_fields=["price"])
    pago = cobrar(e, primera)
    tarjeta = cobrar(e, e.crear_cita(barbero=otro), metodo=Pago.Metodo.CARD)

    cierre = cerrar(e)

    assert cierre.total_ingresos == Decimal("45000.10")
    assert cierre.total_comisiones == Decimal("16250")
    assert cierre.comisiones_por_barbero == [
        {"barber_id": e.barbero.pk, "barber_name": "Juan", "amount": "10000"},
        {"barber_id": otro.pk, "barber_name": "Luis", "amount": "6250"},
    ]
    assert set(cierre.pagos.values_list("pk", flat=True)) == {pago.pk, tarjeta.pk}
    assert cierre.comisiones.count() == 2
    assert set(cierre.comisiones.values_list("status", flat=True)) == {
        EstadoComision.SETTLED
    }
    assert services.saldo_pendiente(e.barbero) == 0


def test_solo_pagos_definitivos_del_tenant_y_dia_local(escenario_cobro, otra_barberia):
    e = escenario_cobro
    previo = cobrar(e, cuando=momento(date(2026, 3, 9), 23, 59))
    inicio = cobrar(e, cuando=momento(DIA, 0))
    noche = cobrar(e, cuando=momento(DIA, 23, 59))
    siguiente = cobrar(e, cuando=momento(SIGUIENTE, 0))
    ajeno = cobrar(
        otra_barberia,
        e.crear_cita(
            barberia=otra_barberia.barberia,
            barbero=otra_barberia.barbero,
            servicio=otra_barberia.servicio,
        ),
    )
    cita_sin_pago = e.crear_cita(estado=Cita.Estado.CANCELLED)
    for cita, estado in [
        (inicio.appointment, EstadoAbono.APPROVED),
        (e.crear_cita(), EstadoAbono.APPROVED),
        (cita_sin_pago, EstadoAbono.REJECTED),
    ]:
        Abono.objects.create(
            cita=cita,
            status=estado,
            amount=Decimal("12500"),
            reference=f"cierre-{cita.pk}",
            expires_at=momento(SIGUIENTE),
        )

    cierre = cerrar(e)

    assert cierre.total_ingresos == Decimal("50000.00")
    assert set(cierre.pagos.values_list("pk", flat=True)) == {inicio.pk, noche.pk}
    for pago in (previo, siguiente, ajeno):
        assert pago.commission.status == EstadoComision.PENDING
    nuevo = cerrar(e, SIGUIENTE)
    assert list(nuevo.pagos.values_list("pk", flat=True)) == [siguiente.pk]
    assert list(nuevo.comisiones.values_list("payment_id", flat=True)) == [siguiente.pk]
    assert set(cierre.comisiones.values_list("payment_id", flat=True)) == {
        inicio.pk,
        noche.pk,
    }


def test_reintento_reutiliza_el_cierre_historico(escenario_cobro, make_user):
    e = escenario_cobro
    cobrar(e)
    original = cerrar(e)
    otro_admin = make_user("admin", email="otro-admin@barberflow.test")
    Membresia.objects.create(user=otro_admin, barberia=e.barberia)

    repetido = cerrar_caja(administrador=otro_admin, dia=DIA, ahora=momento(SIGUIENTE))

    assert repetido.pk == original.pk
    assert repetido.administrador_id == e.admin.pk
    assert repetido.comisiones.count() == 1
    assert CierreCaja.objects.count() == 1


def test_error_al_liquidar_revierte_todo(escenario_cobro):
    pago = cobrar(escenario_cobro)

    def fallar_al_actualizar(execute, sql, params, many, context):
        if sql.startswith('UPDATE "finanzas_comision"'):
            raise IntegrityError("Error de prueba al liquidar")
        return execute(sql, params, many, context)

    with connection.execute_wrapper(fallar_al_actualizar):
        with pytest.raises(IntegrityError, match="Error de prueba al liquidar"):
            cerrar(escenario_cobro)

    assert not CierreCaja.objects.exists()
    assert pago.commission.status == EstadoComision.PENDING
    pago.refresh_from_db()
    assert pago.cierre_id is None
    assert cerrar(escenario_cobro).comisiones.count() == 1


def test_cambios_de_catalogo_no_alteran_importes_ni_nombre(escenario_cobro):
    e = escenario_cobro
    e.barbero.commission_percent = Decimal("50")
    e.barbero.save(update_fields=["commission_percent"])
    pago = cobrar(e)
    cierre = cerrar(e)
    Barbero.objects.filter(pk=e.barbero.pk).update(name="Otro", commission_percent=0)
    type(e.servicio).objects.filter(pk=e.servicio.pk).update(price=1)

    cierre.refresh_from_db()

    assert cierre.total_ingresos == Decimal("25000")
    assert cierre.total_comisiones == Decimal("12500")
    assert cierre.comisiones_por_barbero[0]["barber_name"] == "Juan"
    assert Comision.objects.get(payment=pago).commission_amount == Decimal("12500")


@pytest.mark.parametrize("operacion", ["editar", "eliminar"])
def test_cierre_inmutable_incluso_por_sql(escenario_cobro, operacion):
    cobrar(escenario_cobro)
    cierre = cerrar(escenario_cobro)
    # El SQL directo evita la protección de ORM y sus relaciones PROTECT.
    sql = {
        "editar": "UPDATE finanzas_cierrecaja SET total_ingresos = 1 WHERE id = %s",
        "eliminar": "DELETE FROM finanzas_cierrecaja WHERE id = %s",
    }[operacion]
    with (
        pytest.raises(DatabaseError),
        transaction.atomic(),
        connection.cursor() as cursor,
    ):
        cursor.execute(sql, [cierre.pk])

    cierre.refresh_from_db()
    assert cierre.total_ingresos == Decimal("25000")


def test_pago_y_comision_no_pueden_desvincularse(escenario_cobro):
    pago = cobrar(escenario_cobro)
    cierre = cerrar(escenario_cobro)

    with pytest.raises(DatabaseError), transaction.atomic():
        Pago.objects.filter(pk=pago.pk).update(cierre=None)
    with pytest.raises(DatabaseError), transaction.atomic():
        Comision.objects.filter(payment=pago).update(
            status=EstadoComision.PENDING, cierre=None
        )

    assert cierre.pagos.count() == cierre.comisiones.count() == 1


def test_no_se_pueden_anexar_cobros_a_un_cierre_confirmado(escenario_cobro):
    cobrar(escenario_cobro)
    cierre = cerrar(escenario_cobro)
    nuevo = cobrar(escenario_cobro, cuando=momento(SIGUIENTE))

    with pytest.raises(DatabaseError), transaction.atomic():
        Pago.objects.filter(pk=nuevo.pk).update(cierre=cierre, paid_at=momento())

    assert cierre.pagos.count() == 1


@pytest.mark.django_db(transaction=True)
def test_la_base_rechaza_un_cierre_incompleto_al_confirmar_transaccion(escenario_cobro):
    e = escenario_cobro
    with (
        pytest.raises(IntegrityError, match="El cierre debe confirmarse"),
        transaction.atomic(),
    ):
        CierreCaja.objects.create(
            barberia=e.barberia,
            administrador=e.admin,
            dia=DIA,
            cerrado_at=momento(),
            total_ingresos=0,
            total_comisiones=0,
            comisiones_por_barbero=[],
        )

    assert not CierreCaja.objects.exists()


@pytest.mark.parametrize("rol", [None, "cliente", "barbero", "admin"])
def test_solo_admin_con_barberia_activa_puede_cerrar(escenario_cobro, make_user, rol):
    e = escenario_cobro
    usuario = (
        AnonymousUser() if rol is None else make_user(rol, email="sin-acceso@test.co")
    )
    if rol in ("cliente", "barbero"):
        Membresia.objects.create(user=usuario, barberia=e.barberia)
    cobrar(e)

    with pytest.raises(PermissionDenied):
        cerrar_caja(administrador=usuario, dia=DIA)

    assert not CierreCaja.objects.exists()


def test_caja_vacia_no_bloquea_el_dia(escenario_cobro):
    with pytest.raises(CajaSinMovimientosError):
        cerrar(escenario_cobro)
    assert not CierreCaja.objects.exists()
    cobrar(escenario_cobro)
    assert cerrar(escenario_cobro).pagos.count() == 1


def test_no_se_puede_cerrar_un_dia_futuro(escenario_cobro):
    with pytest.raises(FechaCierreInvalidaError):
        cerrar_caja(administrador=escenario_cobro.admin, dia=SIGUIENTE, ahora=momento())


def test_pos_devuelve_conflicto_si_el_dia_ya_cerro(
    escenario_cobro, api_de, monkeypatch
):
    e = escenario_cobro
    monkeypatch.setattr(timezone, "now", momento)
    cobrar(e)
    cerrar_caja(administrador=e.admin, dia=DIA)
    pendiente = e.crear_cita()

    respuesta = api_de(e.admin).post(
        "/api/v1/payments",
        {"appointment": pendiente.pk, "method": "CASH"},
        format="json",
    )

    assert respuesta.status_code == 409
    assert respuesta.json()["code"] == "cash_day_closed"
    pendiente.refresh_from_db()
    assert pendiente.status == Cita.Estado.COMPLETED


@pytest.mark.django_db(transaction=True)
def test_dos_cierres_concurrentes_solo_liquidan_una_vez(escenario_cobro):
    cobrar(escenario_cobro)
    inicio = Barrier(2)

    def ejecutar():
        try:
            inicio.wait(timeout=10)
            return cerrar(escenario_cobro).pk
        finally:
            connection.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        solicitudes = [pool.submit(ejecutar) for _ in range(2)]
        ids = [solicitud.result(timeout=15) for solicitud in solicitudes]

    assert ids[0] == ids[1]
    assert CierreCaja.objects.get().comisiones.count() == 1


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("primero", ["pago", "cierre"])
def test_pago_y_cierre_concurrentes_se_coordinan(escenario_cobro, primero):
    e = escenario_cobro
    inicial = cobrar(e)
    pendiente = e.crear_cita()
    primero_listo = Event()
    confirmar_primero = Event()

    def ejecutar(accion):
        if accion == "cierre":
            return cerrar(e)
        return cobrar(e, pendiente)

    def tomar_bloqueo():
        try:
            with transaction.atomic():
                resultado = ejecutar(primero)
                primero_listo.set()
                assert confirmar_primero.wait(10)
                return resultado
        finally:
            connection.close()

    def competir():
        try:
            assert primero_listo.wait(10)
            return ejecutar("cierre" if primero == "pago" else "pago")
        finally:
            connection.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        primera = pool.submit(tomar_bloqueo)
        segunda = pool.submit(competir)
        try:
            assert primero_listo.wait(10)
            limite = monotonic() + 5
            while monotonic() < limite:
                with connection.cursor() as cursor:
                    cursor.execute(
                        "SELECT EXISTS(SELECT 1 FROM pg_stat_activity "
                        "WHERE datname = current_database() AND wait_event_type = 'Lock')"
                    )
                    if cursor.fetchone()[0]:
                        break
                sleep(0.05)
            else:
                pytest.fail("La segunda operación no esperó el bloqueo de PostgreSQL")
        finally:
            confirmar_primero.set()
        resultado = primera.result(timeout=15)
        if primero == "cierre":
            with pytest.raises(services.JornadaCerradaError):
                segunda.result(timeout=15)
            assert list(resultado.pagos.values_list("pk", flat=True)) == [inicial.pk]
            assert not Pago.objects.filter(appointment=pendiente).exists()
        else:
            cierre = segunda.result(timeout=15)
            assert set(cierre.pagos.values_list("pk", flat=True)) == {
                inicial.pk,
                resultado.pk,
            }
            assert cierre.comisiones.count() == 2

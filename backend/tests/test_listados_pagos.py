"""Listados de finanzas (HU-11 / SCRUM-76): por cobrar, pagos del dia y mis recibos."""

from datetime import datetime, timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.barberos.jornada import ZONA_HORARIA_BARBERIA
from apps.citas.models import Cita
from apps.finanzas import services
from apps.finanzas.models import Pago

PENDIENTES = "/api/v1/payments/pending"
DEL_DIA = "/api/v1/payments"
MIOS = "/api/v1/payments/mine"

pytestmark = pytest.mark.django_db


def cobrar(escenario, cita, ahora=None, metodo=Pago.Metodo.CASH):
    return services.registrar_pago(
        cita_id=cita.pk,
        barberia=escenario.barberia,
        administrador=escenario.admin,
        metodo=metodo,
        ahora=ahora,
    )


def hora_local(dia: int, hora: int, minuto: int = 0) -> datetime:
    return datetime(2026, 3, dia, hora, minuto, tzinfo=ZONA_HORARIA_BARBERIA)


# --- GET /payments/pending (por cobrar) ----------------------------------------


def test_por_cobrar_lista_solo_las_citas_completadas_de_la_barberia(
    escenario_cobro, otra_barberia, api_de
):
    por_cobrar = escenario_cobro.crear_cita()
    for estado in (Cita.Estado.PENDING, Cita.Estado.CANCELLED, Cita.Estado.NO_SHOW):
        escenario_cobro.crear_cita(estado=estado)
    cobrar(escenario_cobro, escenario_cobro.crear_cita())  # ya pagada
    escenario_cobro.crear_cita(  # completada, pero de otro negocio
        barberia=otra_barberia.barberia,
        barbero=otra_barberia.barbero,
        servicio=otra_barberia.servicio,
    )

    respuesta = api_de(escenario_cobro.admin).get(PENDIENTES)

    assert respuesta.status_code == 200
    assert [cita["id"] for cita in respuesta.json()] == [por_cobrar.pk]


def test_por_cobrar_devuelve_los_datos_de_la_caja_y_el_estado_pendiente(
    escenario_cobro, api_de
):
    escenario_cobro.crear_cita()

    (cita,) = api_de(escenario_cobro.admin).get(PENDIENTES).json()

    assert cita["client_name"] == escenario_cobro.cliente.email
    assert cita["service_name"] == "Corte Clasico"
    assert cita["barber_name"] == "Juan"
    assert cita["price"] == "25000.00"
    assert cita["payment_status"] == "PENDING"


def test_por_cobrar_muestra_el_codigo_de_abono_si_hay_un_abono(
    escenario_cobro, api_de, monkeypatch
):
    monkeypatch.setattr(services, "monto_abonado", lambda cita: Decimal("12500"))
    escenario_cobro.crear_cita()

    (cita,) = api_de(escenario_cobro.admin).get(PENDIENTES).json()

    assert cita["payment_status"] == "PARTIAL"


def test_por_cobrar_una_cita_cobrada_sale_de_la_lista(escenario_cobro, api_de):
    cita = escenario_cobro.crear_cita()
    api = api_de(escenario_cobro.admin)
    assert len(api.get(PENDIENTES).json()) == 1

    cobrar(escenario_cobro, cita)

    assert api.get(PENDIENTES).json() == []


@pytest.mark.parametrize("ruta", [PENDIENTES, DEL_DIA])
@pytest.mark.parametrize("rol", ["barbero", "cliente"])
def test_las_listas_de_caja_devuelven_403_sin_rol_de_administrador(
    api_de, make_user, rol, ruta
):
    usuario = make_user(rol, email=f"{rol}-caja@barberflow.test")

    assert api_de(usuario).get(ruta).status_code == 403


@pytest.mark.parametrize("ruta", [PENDIENTES, DEL_DIA, MIOS])
def test_las_listas_sin_sesion_devuelven_401(api_de, ruta):
    assert api_de().get(ruta).status_code == 401


# --- GET /payments (pagos del dia) ----------------------------------------------


def test_pagos_del_dia_incluye_los_de_hoy_y_deja_fuera_los_de_otros_dias(
    escenario_cobro, api_de
):
    hoy = cobrar(escenario_cobro, escenario_cobro.crear_cita())
    cobrar(
        escenario_cobro,
        escenario_cobro.crear_cita(),
        ahora=timezone.now() - timedelta(days=3),
    )

    respuesta = api_de(escenario_cobro.admin).get(DEL_DIA)

    assert respuesta.status_code == 200
    assert [pago["id"] for pago in respuesta.json()] == [hoy.pk]


def test_pagos_del_dia_respeta_la_hora_local_de_la_barberia(escenario_cobro, api_de):
    # 23:30 y 00:30 hora de Bogota caen en dias distintos (04:30 UTC es del dia siguiente).
    noche = cobrar(
        escenario_cobro, escenario_cobro.crear_cita(), ahora=hora_local(10, 23, 30)
    )
    madrugada = cobrar(
        escenario_cobro, escenario_cobro.crear_cita(), ahora=hora_local(11, 0, 30)
    )
    api = api_de(escenario_cobro.admin)

    del_10 = api.get(DEL_DIA, {"date": "2026-03-10"}).json()
    del_11 = api.get(DEL_DIA, {"date": "2026-03-11"}).json()

    assert [pago["id"] for pago in del_10] == [noche.pk]
    assert [pago["id"] for pago in del_11] == [madrugada.pk]


def test_pagos_del_dia_trae_la_referencia_y_quien_cobro(escenario_cobro, api_de):
    cita = escenario_cobro.crear_cita()
    services.registrar_pago(
        cita_id=cita.pk,
        barberia=escenario_cobro.barberia,
        administrador=escenario_cobro.admin,
        metodo=Pago.Metodo.CARD,
        referencia="VOUCHER-7",
    )

    (pago,) = api_de(escenario_cobro.admin).get(DEL_DIA).json()

    assert pago["card_reference"] == "VOUCHER-7"
    assert pago["collected_by"] == escenario_cobro.admin.pk
    assert pago["receipt_code"] == "R-000001"
    assert pago["payment_status"] == "PAID"


def test_pagos_del_dia_no_incluye_los_de_otra_barberia(
    escenario_cobro, otra_barberia, api_de
):
    cita_ajena = escenario_cobro.crear_cita(
        barberia=otra_barberia.barberia,
        barbero=otra_barberia.barbero,
        servicio=otra_barberia.servicio,
    )
    services.registrar_pago(
        cita_id=cita_ajena.pk,
        barberia=otra_barberia.barberia,
        administrador=otra_barberia.admin,
        metodo=Pago.Metodo.CASH,
    )

    respuesta = api_de(escenario_cobro.admin).get(DEL_DIA)

    assert respuesta.json() == []


def test_pagos_del_dia_con_fecha_invalida_devuelve_400(escenario_cobro, api_de):
    respuesta = api_de(escenario_cobro.admin).get(DEL_DIA, {"date": "no-es-fecha"})

    assert respuesta.status_code == 400


# --- GET /payments/mine (mis recibos) -------------------------------------------


def test_mis_recibos_lista_solo_los_del_propio_usuario(
    escenario_cobro, api_de, make_user
):
    otro = make_user("cliente", email="otro-cliente@barberflow.test")
    mio = cobrar(escenario_cobro, escenario_cobro.crear_cita())
    cobrar(escenario_cobro, escenario_cobro.crear_cita(cliente=otro))
    cobrar(escenario_cobro, escenario_cobro.crear_cita(visitante=True))

    respuesta = api_de(escenario_cobro.cliente).get(MIOS)

    assert respuesta.status_code == 200
    assert [pago["id"] for pago in respuesta.json()] == [mio.pk]


def test_mis_recibos_no_expone_la_referencia_ni_quien_cobro(escenario_cobro, api_de):
    cobrar(escenario_cobro, escenario_cobro.crear_cita(), metodo=Pago.Metodo.CARD)

    (pago,) = api_de(escenario_cobro.cliente).get(MIOS).json()

    assert pago["payment_status"] == "PAID"
    assert "card_reference" not in pago
    assert "collected_by" not in pago


def test_mis_recibos_sin_pagos_devuelve_una_lista_vacia(escenario_cobro, api_de):
    assert api_de(escenario_cobro.cliente).get(MIOS).json() == []

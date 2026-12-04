"""El administrador registra a mano un abono recibido fuera de la pasarela.

(HU-20 / SCRUM-92). Prueban `apps.pagos.services_abono.registrar_abono_manual`,
`POST /api/v1/deposits/{reference}/register` y su efecto en el estado de pago de
finanzas (`monto_abonado`, `estado_de_pago`).
"""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.citas.models import BloqueoAgenda, Cita
from apps.finanzas.models import EstadoPago
from apps.finanzas.services import estado_de_pago, monto_abonado
from apps.pagos.models import Abono, EstadoAbono, OrigenAbono
from apps.pagos.services_abono import (
    AbonoNoEncontradoError,
    AbonoNoRegistrableError,
    AbonoVencidoError,
    registrar_abono_manual,
)

pytestmark = pytest.mark.django_db
URL = "/api/v1/deposits/{}/register"


def registrar(e, abono, barberia=None, administrador=None):
    return registrar_abono_manual(
        referencia=abono.reference,
        barberia=barberia or e.barberia,
        administrador=administrador or e.admin,
    )


def test_el_administrador_registra_el_abono_y_la_cita_queda_confirmada(
    escenario_abono,
):
    e = escenario_abono
    _, cita, abono = e.retener()

    registrado = registrar(e, abono)

    cita.refresh_from_db()
    assert registrado.status == EstadoAbono.APPROVED
    assert registrado.source == OrigenAbono.MANUAL
    assert registrado.registered_by == e.admin
    assert cita.status == Cita.Estado.CONFIRMED


def test_el_abono_registrado_pasa_la_cita_a_abonada_en_finanzas(escenario_abono):
    e = escenario_abono
    _, cita, abono = e.retener()
    assert monto_abonado(cita) == Decimal("0")  # pendiente: aun no cuenta

    registrar(e, abono)

    cita.refresh_from_db()
    assert monto_abonado(cita) == Decimal("12500")
    assert estado_de_pago(cita) == EstadoPago.PARTIAL


def test_registrar_dos_veces_no_cambia_nada(escenario_abono, make_user):
    e = escenario_abono
    _, _, abono = e.retener()
    registrar(e, abono)
    otro_admin = make_user("admin", email="segundo-admin@barberflow.test")

    repetido = registrar(e, abono, administrador=otro_admin)

    assert repetido.status == EstadoAbono.APPROVED
    assert repetido.registered_by == e.admin


def test_un_abono_vencido_no_se_registra(escenario_abono):
    e = escenario_abono
    _, cita, abono = e.retener()
    e.vencer(abono)

    with pytest.raises(AbonoVencidoError):
        registrar(e, abono)

    cita.refresh_from_db()
    assert cita.status != Cita.Estado.CONFIRMED


@pytest.mark.parametrize(
    "estado", [EstadoAbono.EXPIRED, EstadoAbono.REJECTED, EstadoAbono.CANCELLED]
)
def test_un_abono_ya_cerrado_no_se_registra(escenario_abono, estado):
    e = escenario_abono
    _, _, abono = e.retener()
    Abono.objects.filter(pk=abono.pk).update(status=estado)

    with pytest.raises(AbonoNoRegistrableError):
        registrar(e, abono)


def test_una_referencia_de_otra_barberia_no_existe(escenario_abono, otra_barberia):
    e = escenario_abono
    _, _, abono = e.retener()

    with pytest.raises(AbonoNoEncontradoError):
        registrar(e, abono, barberia=otra_barberia.barberia)


def test_si_el_horario_quedo_bloqueado_el_abono_se_rechaza(escenario_abono):
    e = escenario_abono
    _, cita, abono = e.retener()
    BloqueoAgenda.objects.create(
        barber=e.barbero,
        start_at=cita.start_at - timedelta(minutes=5),
        end_at=cita.end_at + timedelta(minutes=5),
        reason="Incapacidad",
    )

    resultado = registrar(e, abono)

    cita.refresh_from_db()
    assert resultado.status == EstadoAbono.REJECTED
    assert cita.status == Cita.Estado.CANCELLED


# --- API -------------------------------------------------------------------


def test_la_api_registra_el_abono_del_administrador(escenario_abono, api_de):
    e = escenario_abono
    _, cita, abono = e.retener()

    respuesta = api_de(e.admin).post(URL.format(abono.reference))

    assert respuesta.status_code == 200, respuesta.content
    datos = respuesta.json()
    assert datos["status"] == "APPROVED"
    assert datos["source"] == "MANUAL"
    cita.refresh_from_db()
    assert cita.status == Cita.Estado.CONFIRMED


def test_la_api_rechaza_sin_sesion_y_al_cliente(escenario_abono, api_de):
    e = escenario_abono
    cliente, _, abono = e.retener()

    assert api_de().post(URL.format(abono.reference)).status_code == 401
    assert api_de(cliente).post(URL.format(abono.reference)).status_code == 403


def test_la_api_responde_404_a_una_referencia_desconocida(escenario_abono, api_de):
    e = escenario_abono

    respuesta = api_de(e.admin).post(URL.format("sim-no-existe"))

    assert respuesta.status_code == 404


def test_la_api_responde_404_al_administrador_de_otra_barberia(
    escenario_abono, otra_barberia, api_de
):
    e = escenario_abono
    _, _, abono = e.retener()

    respuesta = api_de(otra_barberia.admin).post(URL.format(abono.reference))

    assert respuesta.status_code == 404


def test_la_api_responde_409_si_el_abono_esta_vencido(escenario_abono, api_de):
    e = escenario_abono
    _, _, abono = e.retener()
    e.vencer(abono)

    respuesta = api_de(e.admin).post(URL.format(abono.reference))

    assert respuesta.status_code == 409


def test_la_api_responde_409_si_el_horario_quedo_bloqueado(escenario_abono, api_de):
    e = escenario_abono
    _, cita, abono = e.retener()
    BloqueoAgenda.objects.create(
        barber=e.barbero,
        start_at=cita.start_at - timedelta(minutes=5),
        end_at=cita.end_at + timedelta(minutes=5),
        reason="Incapacidad",
    )

    respuesta = api_de(e.admin).post(URL.format(abono.reference))

    assert respuesta.status_code == 409
    assert timezone.now() < abono.expires_at

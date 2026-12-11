"""Fixtures compartidas de las pruebas de finanzas (HU-11).

Solo agregan fixtures con nombre propio (`escenario_cobro`, `otra_barberia`,
`api_de`, `escenario_inventario`, `escenario_metricas`...): no cambian ni reemplazan ninguno de los
fixtures de otras pruebas.
"""

from datetime import datetime, time, timedelta
from decimal import Decimal
from itertools import count
from types import SimpleNamespace

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.barberias.models import Barberia, Membresia
from apps.barberos.jornada import ZONA_HORARIA_BARBERIA
from apps.barberos.models import Barbero
from apps.calificaciones.models import Calificacion
from apps.catalogo.context import obtener_barberia_catalogo
from apps.catalogo.models import Servicio
from apps.citas.models import Cita
from apps.citas.services import crear_cita
from apps.finanzas.models import Pago
from apps.finanzas.services import registrar_pago
from apps.inventario.models import InsumoServicio, Producto
from apps.pagos.models import Abono


def _fabrica_de_citas(barberia, barbero, servicio, cliente):
    """Devuelve `crear_cita(...)`: citas pasadas, de 30 min, que nunca se solapan."""
    horas_atras = count(1)

    def crear_cita(
        *,
        estado=Cita.Estado.COMPLETED,
        cliente=cliente,
        visitante=False,
        barberia=barberia,
        barbero=barbero,
        servicio=servicio,
    ):
        inicio = timezone.now() - timedelta(hours=2 * next(horas_atras))
        return Cita.objects.create(
            barberia=barberia,
            client=None if visitante else cliente,
            contact_name="Visitante Uno" if visitante else "",
            contact_phone="3001234567" if visitante else "",
            barber=barbero,
            service=servicio,
            start_at=inicio,
            end_at=inicio + timedelta(minutes=30),
            status=estado,
            price=servicio.price,
        )

    return crear_cita


@pytest.fixture
def escenario_cobro(make_user):
    """La barberia del catalogo con su administrador, un cliente, un barbero y un servicio."""
    barberia = obtener_barberia_catalogo()
    admin = make_user("admin")
    Membresia.objects.create(user=admin, barberia=barberia)
    cliente = make_user("cliente")
    barbero = Barbero.objects.create(barberia=barberia, name="Juan")
    servicio = Servicio.objects.create(
        barberia=barberia,
        name="Corte Clasico",
        price=Decimal("25000.00"),
        duration_minutes=30,
    )
    return SimpleNamespace(
        barberia=barberia,
        admin=admin,
        cliente=cliente,
        barbero=barbero,
        servicio=servicio,
        crear_cita=_fabrica_de_citas(barberia, barbero, servicio, cliente),
    )


TOKEN_PASARELA = "token-ficticio-scrum92"


def _inicio_local(dias: int = 2, hora: int = 10, minuto: int = 0) -> datetime:
    """Hora de la barberia dentro de `dias` dias: siempre futura y sin solaparse."""
    dia = timezone.localdate(timezone=ZONA_HORARIA_BARBERIA) + timedelta(days=dias)
    return datetime.combine(dia, time(hora, minuto), tzinfo=ZONA_HORARIA_BARBERIA)


def _cancelaciones_tardias(e, cliente, veces: int) -> None:
    """Historial real: `veces` cancelaciones tardias recientes (15 puntos cada una)."""
    for n in range(1, veces + 1):
        inicio = timezone.now() - timedelta(days=n, hours=n)
        Cita.objects.create(
            barberia=e.barberia,
            client=cliente,
            barber=e.barbero,
            service=e.servicio,
            start_at=inicio,
            end_at=inicio + timedelta(minutes=30),
            price=e.servicio.price,
            status=Cita.Estado.CANCELLED,
            cancelled_at=inicio - timedelta(minutes=30),
            late_cancellation=True,
        )


@pytest.fixture
def escenario_abono(escenario_cobro, make_user, settings):
    """`escenario_cobro` listo para reservar con abono (SmartGuard, SCRUM-92).

    Configura el token de la pasarela simulada y agrega: `inicio(dias, hora)`,
    `con_riesgo(cliente, cancelaciones)` (3 cancelaciones tardias dan 45 puntos,
    2 dan exactamente 30), `nuevo_cliente(nombre)`, `otro_barbero()` y
    `reservar(cliente, ...)`, que llama a `crear_cita` del servicio.
    """
    settings.PASARELA_WEBHOOK_TOKEN = TOKEN_PASARELA
    e = escenario_cobro

    def con_riesgo(cliente=None, cancelaciones: int = 3):
        cliente = cliente or e.cliente
        _cancelaciones_tardias(e, cliente, cancelaciones)
        return cliente

    def nuevo_cliente(nombre: str):
        return make_user("cliente", email=f"{nombre}@barberflow.test")

    def otro_barbero():
        return Barbero.objects.create(barberia=e.barberia, name="Pedro")

    def reservar(cliente, *, inicio=None, barbero=None, servicio=None, **contacto):
        return crear_cita(
            cliente=cliente,
            barberia=e.barberia,
            barbero_id=(barbero or e.barbero).pk,
            servicio_id=(servicio or e.servicio).pk,
            inicio=inicio or _inicio_local(),
            **contacto,
        )

    def retener(cliente=None, **kwargs):
        """Reserva con riesgo alto: devuelve (cliente, cita en espera, su abono)."""
        cliente = cliente or con_riesgo()
        cita = reservar(cliente, **kwargs)
        return cliente, cita, Abono.objects.get(cita=cita)

    def vencer(abono) -> None:
        """Simula que ya pasaron los 15 minutos sin que nadie corra la expiracion."""
        vencimiento = timezone.now() - timedelta(minutes=1)
        Abono.objects.filter(pk=abono.pk).update(expires_at=vencimiento)

    e.inicio = _inicio_local
    e.retener = retener
    e.vencer = vencer
    e.con_riesgo = con_riesgo
    e.nuevo_cliente = nuevo_cliente
    e.otro_barbero = otro_barbero
    e.reservar = reservar
    return e


@pytest.fixture
def escenario_calificacion(escenario_cobro, make_user):
    """`escenario_cobro` listo para calificar barberos (HU-19 / SCRUM-99).

    Agrega la cuenta del barbero (`barbero_user`, vinculada a `barbero` y con
    membresia) y estos ayudantes: `cita(estado, cliente, visitante)`,
    `calificar(cita, estrellas, comentario)` (directo en la base, sin pasar por el
    servicio), `con_notas(notas, barbero, barberia)`, `nuevo_cliente(nombre)` y
    `otro_barbero(nombre, activo)`.
    """
    e = escenario_cobro
    barbero_user = make_user("barbero")
    Membresia.objects.create(user=barbero_user, barberia=e.barberia)
    e.barbero.user = barbero_user
    e.barbero.save(update_fields=["user"])

    def cita(estado=Cita.Estado.COMPLETED, *, cliente=None, visitante=False):
        return e.crear_cita(
            estado=estado, cliente=cliente or e.cliente, visitante=visitante
        )

    def calificar(cita, estrellas=5, comentario=""):
        return Calificacion.objects.create(
            appointment=cita,
            client=cita.client,
            barber=cita.barber,
            stars=estrellas,
            comment=comentario,
        )

    def con_notas(notas, *, barbero=None, barberia=None):
        """Una cita finalizada y su calificacion por cada nota; comentario `nota-<n>`."""
        for n, estrellas in enumerate(notas):
            finalizada = e.crear_cita(
                barberia=barberia or e.barberia, barbero=barbero or e.barbero
            )
            calificar(finalizada, estrellas, f"nota-{n}")

    def nuevo_cliente(nombre: str):
        return make_user("cliente", email=f"{nombre}@barberflow.test")

    def otro_barbero(nombre="Pedro", activo=True):
        return Barbero.objects.create(
            barberia=e.barberia, name=nombre, is_active=activo
        )

    e.barbero_user = barbero_user
    e.cita = cita
    e.calificar = calificar
    e.con_notas = con_notas
    e.nuevo_cliente = nuevo_cliente
    e.otro_barbero = otro_barbero
    return e


@pytest.fixture
def escenario_inventario(escenario_cobro):
    """`escenario_cobro` con inventario (HU-14 / SCRUM-105).

    Agrega el servicio `mascarilla`, que consume 1 `mascarilla_negra` (10 en
    existencia), y estos ayudantes: `producto(nombre, stock)`,
    `servicio(nombre)`, `insumo(servicio, producto, cantidad)`,
    `cita_de(servicio)` (cita completada de ese servicio) y `cobrar(cita)`, que
    llama al `registrar_pago` real.
    """
    e = escenario_cobro

    def producto(nombre="Mascarilla Negra", stock=10):
        return Producto.objects.create(barberia=e.barberia, name=nombre, stock=stock)

    def servicio(nombre="Mascarilla"):
        return Servicio.objects.create(
            barberia=e.barberia,
            name=nombre,
            price=Decimal("20000.00"),
            duration_minutes=30,
        )

    def insumo(servicio, producto, cantidad=1):
        return InsumoServicio.objects.create(
            servicio=servicio, producto=producto, quantity=cantidad
        )

    def cita_de(servicio):
        return e.crear_cita(servicio=servicio)

    def cobrar(cita):
        return registrar_pago(
            cita_id=cita.pk,
            barberia=e.barberia,
            administrador=e.admin,
            metodo=Pago.Metodo.CASH,
        )

    e.producto = producto
    e.servicio_nuevo = servicio
    e.insumo = insumo
    e.cita_de = cita_de
    e.cobrar = cobrar
    e.mascarilla = servicio()
    e.mascarilla_negra = producto()
    insumo(e.mascarilla, e.mascarilla_negra)
    return e


@pytest.fixture
def escenario_metricas(escenario_cobro):
    """Cobros en momentos exactos para medir el dashboard analítico (HU-16)."""
    e = escenario_cobro

    def nuevo_barbero(nombre):
        return Barbero.objects.create(barberia=e.barberia, name=nombre)

    def nuevo_servicio(nombre, precio="25000.00"):
        return Servicio.objects.create(
            barberia=e.barberia,
            name=nombre,
            price=Decimal(precio),
            duration_minutes=30,
        )

    def cobrar_cita(cita, momento):
        return registrar_pago(
            cita_id=cita.pk,
            barberia=e.barberia,
            administrador=e.admin,
            metodo=Pago.Metodo.CASH,
            ahora=momento,
        )

    def cobrar_en(momento, *, servicio=None, barbero=None):
        cita = e.crear_cita(
            servicio=servicio or e.servicio, barbero=barbero or e.barbero
        )
        return cobrar_cita(cita, momento)

    e.nuevo_barbero = nuevo_barbero
    e.nuevo_servicio = nuevo_servicio
    e.cobrar_cita = cobrar_cita
    e.cobrar_en = cobrar_en
    return e


@pytest.fixture
def otra_barberia(make_user):
    """Un segundo negocio, con su administrador, para probar el aislamiento."""
    barberia = Barberia.objects.create(name="Otra Barberia")
    admin = make_user("admin", email="admin-otra@barberflow.test")
    Membresia.objects.create(user=admin, barberia=barberia)
    barbero = Barbero.objects.create(barberia=barberia, name="Pedro")
    servicio = Servicio.objects.create(
        barberia=barberia,
        name="Corte Otra",
        price=Decimal("30000.00"),
        duration_minutes=30,
    )
    return SimpleNamespace(
        barberia=barberia, admin=admin, barbero=barbero, servicio=servicio
    )


@pytest.fixture
def api_de():
    """Devuelve `api_de(usuario)`: un APIClient autenticado (o anonimo si es None)."""

    def _api_de(usuario=None):
        api = APIClient()
        if usuario is not None:
            api.force_authenticate(user=usuario)
        return api

    return _api_de

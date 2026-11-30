from collections import defaultdict

from django.contrib.auth import get_user_model
from django.db import DEFAULT_DB_ALIAS, transaction
from django.db.models import Exists, OuterRef, Q
from django.utils import timezone

from apps.barberias.models import Membresia
from apps.citas.models import Cita
from apps.usuarios.models import Rol

from .models import PuntajeCliente
from .scoring import VENTANA, calcular_riesgo, nivel_cliente

Estado = Cita.Estado
EVENTOS_POR_ESTADO = {
    Estado.CANCELLED: "late_cancellation",
    Estado.NO_SHOW: "no_show",
    Estado.COMPLETED: "completed",
    Estado.PAID: "completed",
}
# Campos que modifican la pertenencia o la interpretación de un evento.
CAMPOS_HISTORIAL = (
    "client_id",
    "barberia_id",
    "status",
    "start_at",
    "cancelled_at",
    "late_cancellation",
    "affected_by_block_id",
)


def ambito_puntuable(cita):
    if cita is None or cita.client_id is None or cita.status not in EVENTOS_POR_ESTADO:
        return None
    return cita.client_id, cita.barberia_id


def historial(ahora, *, using=DEFAULT_DB_ALIAS, **filtros):
    limite = ahora - VENTANA
    cancelacion_en_ventana = Q(cancelled_at__range=(limite, ahora)) | Q(
        cancelled_at__isnull=True, start_at__range=(limite, ahora)
    )
    tardias = cancelacion_en_ventana & Q(
        status=Estado.CANCELLED, late_cancellation=True, affected_by_block__isnull=True
    )
    asistencia = Q(
        status__in=[Estado.NO_SHOW, Estado.COMPLETED, Estado.PAID],
        start_at__range=(limite, ahora),
    )
    return (
        Cita.objects.using(using)
        .filter(tardias | asistencia, **filtros)
        .order_by()
        .values("pk", "client_id", "status", "start_at", "cancelled_at")
    )


def evento_de(fila):
    fecha = fila["start_at"]
    if fila["status"] == Estado.CANCELLED and fila["cancelled_at"] is not None:
        fecha = fila["cancelled_at"]
    return {
        "appointment_id": fila["pk"],
        "type": EVENTOS_POR_ESTADO[fila["status"]],
        "date": fecha,
    }


def recalcular_puntaje_cliente(cliente_id, barberia_id=None, *, using=DEFAULT_DB_ALIAS):
    """Serializa el recálculo del ámbito antes de leer el historial efectivo."""
    with transaction.atomic(using=using):
        puntaje, _ = (
            PuntajeCliente.objects.using(using)
            .select_for_update()
            .get_or_create(cliente_id=cliente_id, barberia_id=barberia_id)
        )
        ahora = timezone.now()
        filtros = {"client_id": cliente_id}
        if barberia_id is not None:
            filtros["barberia_id"] = barberia_id
        eventos = sorted(
            (evento_de(fila) for fila in historial(ahora, using=using, **filtros)),
            key=lambda evento: (evento["date"], evento["appointment_id"]),
            reverse=True,
        )
        puntaje.valor = calcular_riesgo(eventos, ahora)
        puntaje.nivel = nivel_cliente(puntaje.valor)
        puntaje.fecha_calculo = ahora
        puntaje.save(update_fields=["valor", "nivel", "fecha_calculo"])
    return puntaje, eventos


def recalcular_ambitos(ambitos, *, using):
    barberias_por_cliente = defaultdict(list)
    for cliente, barberia in sorted(ambitos):
        barberias_por_cliente[cliente].append(barberia)
    usuarios = get_user_model().objects.using(using)
    clientes = (
        usuarios.filter(pk__in=barberias_por_cliente)
        .filter(Q(perfil__role=Rol.CLIENTE) | Q(perfil__isnull=True))
        .order_by("pk")
        .values_list("pk", flat=True)
    )
    for cliente in clientes:
        recalcular_puntaje_cliente(cliente, using=using)
        for barberia in barberias_por_cliente[cliente]:
            recalcular_puntaje_cliente(cliente, barberia, using=using)


def listar_puntajes(barberia, nivel):
    """Calcula por lote en el ámbito local, incluyendo cuentas sin citas puntuables."""
    ahora = timezone.now()
    citas = Cita.objects.filter(barberia=barberia, client_id=OuterRef("pk"))
    membresias = Membresia.objects.filter(barberia=barberia, user_id=OuterRef("pk"))
    clientes = list(
        get_user_model()
        .objects.filter(Exists(citas) | Exists(membresias))
        .filter(Q(perfil__role=Rol.CLIENTE) | Q(perfil__isnull=True))
        .order_by("pk")
        .values("pk", "email")
    )
    eventos_por_cliente = defaultdict(list)
    for fila in historial(
        ahora, barberia=barberia, client_id__in=[cliente["pk"] for cliente in clientes]
    ):
        eventos_por_cliente[fila["client_id"]].append(evento_de(fila))

    resultados = []
    for cliente in clientes:
        valor = calcular_riesgo(eventos_por_cliente[cliente["pk"]], ahora)
        nivel_cliente_actual = nivel_cliente(valor)
        if nivel is None or nivel == nivel_cliente_actual:
            resultados.append(
                {
                    "client_id": cliente["pk"],
                    "email": cliente["email"],
                    "score": valor,
                    "level": nivel_cliente_actual,
                }
            )
    return resultados

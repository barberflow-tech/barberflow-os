from datetime import datetime

from django.conf import settings
from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import DateTimeRangeField, RangeOperators
from django.db import models, router, transaction
from django.utils import timezone


class TsTzRange(models.Func):
    """TSTZRANGE(inicio, fin) con limites [) de PostgreSQL."""

    function = "TSTZRANGE"
    output_field = DateTimeRangeField()


class CitaQuerySet(models.QuerySet):
    def activas(self):
        """Citas que ocupan su franja en la agenda (todas menos canceladas)."""
        return self.exclude(status=Cita.Estado.CANCELLED)

    @staticmethod
    def retencion_vencida() -> models.Q:
        """Cita en espera de abono cuyo plazo ya paso (HU-20).

        Aunque el job de expiracion aun no la cancele, su franja ya esta libre: la
        agenda y la disponibilidad no deben mostrarla como ocupada.
        """
        return models.Q(
            status="AWAITING_DEPOSIT", abono__expires_at__lte=timezone.now()
        )

    def solapadas(
        self, barbero, inicio: datetime, fin: datetime, excluyendo: int | None = None
    ):
        """Citas activas del barbero que se cruzan con [inicio, fin).

        `excluyendo` (ID de cita) deja fuera a la cita que se está moviendo:
        sin eso, reprogramarla 15 min chocaría con su propia franja anterior.
        """
        solapadas = (
            self.activas()
            .exclude(self.retencion_vencida())
            .filter(barber=barbero, start_at__lt=fin, end_at__gt=inicio)
        )
        if excluyendo is not None:
            solapadas = solapadas.exclude(pk=excluyendo)
        return solapadas


class Cita(models.Model):
    class Estado(models.TextChoices):
        PENDING = "PENDING", "Pendiente"
        AWAITING_DEPOSIT = "AWAITING_DEPOSIT", "En espera de abono"
        CONFIRMED = "CONFIRMED", "Confirmada"
        CANCELLED = "CANCELLED", "Cancelada"
        COMPLETED = "COMPLETED", "Completada"
        NO_SHOW = "NO_SHOW", "No asistio"
        # HU-11: la cita completada ya cobrada. Estado terminal: solo lo asigna
        # `finanzas.services.registrar_pago`, junto con la creacion del Pago.
        PAID = "PAID", "Pagada"

    barberia = models.ForeignKey(
        "barberias.Barberia", on_delete=models.PROTECT, related_name="citas"
    )
    # Nulo cuando la cita la agenda un visitante sin cuenta: entonces el
    # contacto va en contact_name / contact_phone.
    client = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="citas",
        null=True,
        blank=True,
    )
    contact_name = models.CharField(max_length=80, blank=True, default="")
    contact_phone = models.CharField(max_length=20, blank=True, default="")
    barber = models.ForeignKey(
        "barberos.Barbero", on_delete=models.PROTECT, related_name="citas"
    )
    service = models.ForeignKey(
        "catalogo.Servicio", on_delete=models.PROTECT, related_name="citas"
    )
    start_at = models.DateTimeField()
    end_at = models.DateTimeField()
    status = models.CharField(
        max_length=16, choices=Estado.choices, default=Estado.PENDING
    )
    # Copia del precio del servicio al reservar: cambiar el catalogo no
    # altera el historico (HU-10).
    price = models.DecimalField(max_digits=10, decimal_places=2)
    # Cancelacion por el cliente (HU-03). `late_cancellation` congela la
    # decision con la regla vigente ese dia (antelacion minima o menos) para
    # que HU-19 (SmartGuard) la cuente sin recalcularla. Las citas canceladas
    # antes de existir estos campos quedan con cancelled_at nulo.
    cancelled_at = models.DateTimeField(null=True, blank=True)
    late_cancellation = models.BooleanField(default=False)
    # Bloqueo de agenda que afecto a la cita (HU-04): sigue activa, solo marcada,
    # y el cliente decide si la reprograma o la cancela. HU-19 puede usar la marca
    # para no contarle al cliente una cancelacion que no provoco.
    # `block_notice_sent_at` queda nulo hasta que el aviso sale bien: afectada con
    # cliente y sin fecha = aviso pendiente.
    affected_by_block = models.ForeignKey(
        "citas.BloqueoAgenda",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="citas_afectadas",
    )
    block_notice_sent_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = CitaQuerySet.as_manager()

    class Meta:
        ordering = ["start_at"]
        indexes = [
            models.Index(fields=["barber", "start_at"], name="cita_barbero_inicio_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(end_at__gt=models.F("start_at")),
                name="cita_fin_posterior_inicio",
            ),
            models.CheckConstraint(
                condition=models.Q(price__gte=0),
                name="cita_precio_no_negativo",
            ),
            # Toda cita tiene dueño: una cuenta o un contacto de visitante.
            models.CheckConstraint(
                condition=models.Q(client__isnull=False)
                | (~models.Q(contact_name="") & ~models.Q(contact_phone="")),
                name="cita_con_cliente_o_contacto",
            ),
            # La marca de cancelacion tardia solo existe en citas canceladas.
            models.CheckConstraint(
                condition=models.Q(late_cancellation=False)
                | models.Q(status="CANCELLED"),
                name="cita_tardia_solo_si_cancelada",
            ),
            # Respaldo en BD: aunque algun camino se salte el bloqueo del
            # servicio, PostgreSQL rechaza dos citas activas solapadas del
            # mismo barbero.
            # HU-20: un cliente retiene una sola franja por barberia a la vez
            # mientras espera su abono. Al pagar, vencer o cancelar la cita deja de
            # estar en espera y puede volver a retener. Es el respaldo en BD de la
            # revision de `crear_cita` ante dos reservas simultaneas.
            models.UniqueConstraint(
                fields=["client", "barberia"],
                condition=models.Q(status="AWAITING_DEPOSIT"),
                name="cita_una_retencion_por_cliente_barberia",
            ),
            ExclusionConstraint(
                name="cita_sin_solapamiento_por_barbero",
                expressions=[
                    (TsTzRange("start_at", "end_at"), RangeOperators.OVERLAPS),
                    ("barber", RangeOperators.EQUAL),
                ],
                condition=~models.Q(status="CANCELLED"),
            ),
        ]

    def save(
        self, force_insert=False, force_update=False, using=None, update_fields=None
    ):
        # Cancelación y POS escriben desde servicios distintos. Este punto común
        # cubre también cambios de estado hechos desde Django Admin.
        from apps.puntajes.services import (
            CAMPOS_HISTORIAL,
            ambito_puntuable,
            recalcular_ambitos,
        )

        using = using or router.db_for_write(type(self), instance=self)
        campos = None if update_fields is None else frozenset(update_fields)
        historial = set(CAMPOS_HISTORIAL) | {
            "client",
            "barberia",
            "affected_by_block",
        }
        opciones = {
            "force_insert": force_insert,
            "force_update": force_update,
            "using": using,
            "update_fields": campos,
        }
        actualizacion_ajena = campos is not None and campos.isdisjoint(historial)
        insercion_sin_evento = self.pk is None and ambito_puntuable(self) is None
        if actualizacion_ajena or insercion_sin_evento:
            return super().save(**opciones)

        citas = type(self).objects.using(using).only(*CAMPOS_HISTORIAL)
        with transaction.atomic(using=using):
            anterior = None
            if self.pk is not None and not force_insert:
                anterior = citas.select_for_update().filter(pk=self.pk).first()
            super().save(**opciones)
            actual = citas.get(pk=self.pk)
            if anterior is None or any(
                getattr(anterior, campo) != getattr(actual, campo)
                for campo in CAMPOS_HISTORIAL
            ):
                ambitos = {
                    ambito_puntuable(anterior),
                    ambito_puntuable(actual),
                } - {None}
                if ambitos:
                    recalcular_ambitos(ambitos, using=using)

    def __str__(self) -> str:
        return f"{self.barber} {self.start_at:%Y-%m-%d %H:%M} ({self.status})"


class BloqueoAgendaQuerySet(models.QuerySet):
    def solapados(self, barbero, inicio: datetime, fin: datetime):
        """Bloqueos del barbero que se cruzan con [inicio, fin)."""
        return self.filter(barber=barbero, start_at__lt=fin, end_at__gt=inicio)

    def con_citas_afectadas(self):
        """Trae las citas afectadas y su cliente en 2 consultas, no una por bloqueo."""
        return self.prefetch_related(
            models.Prefetch(
                "citas_afectadas",
                queryset=Cita.objects.select_related("client").order_by("start_at"),
            )
        )


class BloqueoAgenda(models.Model):
    barber = models.ForeignKey(
        "barberos.Barbero", on_delete=models.CASCADE, related_name="bloqueos_agenda"
    )
    start_at = models.DateTimeField()
    end_at = models.DateTimeField()
    reason = models.CharField(max_length=255)

    objects = BloqueoAgendaQuerySet.as_manager()

    class Meta:
        ordering = ["start_at", "pk"]
        indexes = [
            models.Index(
                fields=["barber", "start_at"], name="bloqueo_barbero_inicio_idx"
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(end_at__gt=models.F("start_at")),
                name="bloqueo_fin_posterior_inicio",
            ),
        ]


class RecordatorioCita(models.Model):
    """Aviso de recordatorio de una cita (HU-05): evidencia y control de duplicados.

    Hay una fila por (cita, tipo, hora de la cita). `sent_at` queda nulo hasta que
    el correo sale bien: con la fila pero sin fecha, el aviso esta pendiente de
    reintento. Guardar la hora de la cita en la clave hace que una cita
    reprogramada vuelva a recibir sus avisos para la hora nueva, sin tocar
    `reprogramar_cita`. El detalle de cada intento (destinatario, estado, codigo
    de error) vive en el `EmailDelivery` vinculado.
    """

    class Tipo(models.TextChoices):
        REMINDER_24H = "REMINDER_24H", "Recordatorio de 24 horas"
        REMINDER_2H = "REMINDER_2H", "Recordatorio de 2 horas"

    appointment = models.ForeignKey(
        Cita, on_delete=models.PROTECT, related_name="recordatorios"
    )
    reminder_type = models.CharField(max_length=16, choices=Tipo.choices)
    # La `start_at` de la cita al momento de avisar.
    appointment_start_at = models.DateTimeField()
    # Ultimo intento de envio; su estado dice si salio o fallo.
    delivery = models.ForeignKey(
        "notificaciones.EmailDelivery",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="recordatorios_cita",
    )
    attempts = models.PositiveSmallIntegerField(default=0)
    sent_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["appointment", "reminder_type", "appointment_start_at"],
                name="recordatorio_unico_por_cita_tipo_inicio",
            ),
        ]

    def __str__(self) -> str:
        estado = "enviado" if self.sent_at else "pendiente"
        return f"{self.reminder_type} cita {self.appointment_id} ({estado})"


class NotaCliente(models.Model):
    """Nota interna sobre un cliente (HU-17): la ven barbero y admin, nunca el cliente.

    Es de la barberia donde se escribio: otra barberia no la lee. Ningun
    serializer de cara al cliente debe incluirla.
    """

    barberia = models.ForeignKey(
        "barberias.Barberia", on_delete=models.PROTECT, related_name="notas_cliente"
    )
    client = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notas_recibidas",
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="notas_escritas",
    )
    text = models.CharField(max_length=500)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        indexes = [models.Index(fields=["barberia", "client"], name="nota_cliente_idx")]

    def __str__(self) -> str:
        return f"Nota {self.pk} de {self.client}"

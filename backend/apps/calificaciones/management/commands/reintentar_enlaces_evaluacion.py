"""Reintenta los enlaces de evaluación fallidos: python manage.py reintentar_enlaces_evaluacion.

Se ejecuta a mano o con un cron externo, sin horario fijo. Solo toca los envíos
fallidos que ya esperaron lo suficiente y no pasaron del máximo de intentos; nunca
reenvía uno que ya salió. Avisa de los que se quedaron enviando (no se sabe si el
correo salió) para que alguien los revise. Termina con error solo si hubo fallos
de base de datos, para que el cron falle de forma visible.
"""

from django.core.management.base import BaseCommand, CommandError

from apps.calificaciones.services_enlace import (
    ResultadoEnvio,
    contar_atascados,
    reintentar_envios,
)


class Command(BaseCommand):
    help = "Reintenta los enlaces de evaluación cuyo envío falló."

    def handle(self, *args, **options):
        resumen = reintentar_envios()

        self.stdout.write(f"Enviados: {resumen[ResultadoEnvio.ENVIADO]}")
        self.stdout.write(f"Fallidos otra vez: {resumen[ResultadoEnvio.FALLIDO]}")
        self.stdout.write(f"Omitidos: {resumen[ResultadoEnvio.OMITIDO]}")
        self.stdout.write(f"Sin correo: {resumen[ResultadoEnvio.SIN_CANAL]}")
        self.stdout.write(f"Atascados para revisar: {contar_atascados()}")

        errores = resumen[ResultadoEnvio.ERROR]
        if errores:
            raise CommandError(
                f"{errores} envío(s) fallaron por errores de base de datos."
            )

from django.core.management.base import BaseCommand

from apps.pagos.services_abono import expirar_abonos


class Command(BaseCommand):
    help = "Expira abonos vencidos y libera sus citas retenidas."

    def handle(self, *args, **options):
        expiradas = expirar_abonos()
        self.stdout.write(f"Abonos expirados: {expiradas}")

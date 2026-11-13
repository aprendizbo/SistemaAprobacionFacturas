
from django.core.management.base import BaseCommand

from facturas.services.vencimientos import (
    procesar_solicitudes_vencidas,
)


class Command(BaseCommand):

    help = "Procesa las solicitudes de aprobación que han vencido."

    def handle(self, *args, **options):

        cantidad = procesar_solicitudes_vencidas()

        if cantidad > 0:
            self.stdout.write(
                self.style.SUCCESS(
                    f"Proceso finalizado. "
                    f"Se procesaron {cantidad} solicitudes vencidas."
                )
            )
        else:
            self.stdout.write(
                self.style.SUCCESS(
                    "Proceso finalizado. "
                    "No hay solicitudes pendientes vencidas."
                )
            )

from django.core.management import call_command
from django.core.management.base import BaseCommand

from informes.motor import hay_trabajador, reserva_motor
from informes.tasks import RESEARCH_QUEUE


class Command(BaseCommand):
    help = "Inicia un único motor continuo para la cola de investigación de ARANEA."

    def handle(self, *args, **options):
        with reserva_motor() as acquired:
            if not acquired or hay_trabajador():
                return
            call_command(
                "procrastinate", "worker", "--queues", RESEARCH_QUEUE,
                "--concurrency", "1", "--wait",
            )

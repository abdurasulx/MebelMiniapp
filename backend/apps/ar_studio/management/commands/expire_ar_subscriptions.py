from django.core.management.base import BaseCommand

from apps.ar_studio import services


class Command(BaseCommand):
    help = "Muddati tugagan AR Studio PRO obunalarini 'expired' deb belgilaydi (cron: kuniga 1 marta)"

    def handle(self, *args, **opts):
        self.stdout.write(self.style.SUCCESS(f"Yopildi: {services.expire_due()}"))

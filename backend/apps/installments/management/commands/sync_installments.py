from django.core.management.base import BaseCommand

from apps.installments import services


class Command(BaseCommand):
    help = (
        "Provayderda kutilayotgan nasiya shartnomalarini yangilaydi (imzo, tasdiq, muddat). "
        "Provayder webhook yubormaydi, shuning uchun har ~60 soniyada ishga tushirilishi kerak (cron)."
    )

    def handle(self, *args, **opts):
        self.stdout.write(f"Yangilandi: {services.sync_all()} ta shartnoma")

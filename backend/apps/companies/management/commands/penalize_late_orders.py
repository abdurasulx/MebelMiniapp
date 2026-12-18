from django.core.management.base import BaseCommand

from apps.companies.scoring import evaluate_pending_orders


class Command(BaseCommand):
    help = "Buyurtmaga muddatida javob bermagan firmalar balini yangilaydi (cron: har 10-15 daqiqada)."

    def handle(self, *args, **options):
        stats = evaluate_pending_orders()
        self.stdout.write(f"kech: {stats['late']}, o'z vaqtida: {stats['on_time']}")

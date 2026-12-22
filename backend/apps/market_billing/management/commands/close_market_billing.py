from datetime import date

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.companies.models import Company
from apps.market_billing import services


class Command(BaseCommand):
    help = (
        "Oy yakunida har bir firma uchun Market tarifini hisoblab, hisob (MarketInvoice) yaratadi. "
        "Standart: o'tgan oy. Idempotent: ikki marta ishga tushsa dublikat yaratmaydi. "
        "Pul YECHMAYDI va e'lonlarni YASHIRMAYDI (faqat hisob). Cron: har oyning 1-kuni 00:10."
    )

    def add_arguments(self, parser):
        parser.add_argument("--month", help="YYYY-MM (standart: o'tgan oy)")
        parser.add_argument("--dry-run", action="store_true", help="Saqlamasdan natijani ko'rsatadi")

    def handle(self, *args, **opts):
        if opts["month"]:
            try:
                y, m = (int(x) for x in opts["month"].split("-"))
                period = date(y, m, 1)
            except ValueError:
                raise CommandError("--month YYYY-MM ko'rinishida bo'lsin")
        else:
            today = timezone.localtime(timezone.now()).date()
            period = date(today.year - 1, 12, 1) if today.month == 1 else date(today.year, today.month - 1, 1)
        created = skipped = 0
        for company in Company.objects.filter(is_deleted=False, is_active=True):
            if opts["dry_run"]:
                r = services.compute(company, period)
                self.stdout.write(f"{company.name}: {r['status']} aylanma={r['turnover']} jami={r['total']}")
                continue
            inv, is_new = services.close_period(company, period)
            created += is_new
            skipped += not is_new
            if is_new:
                self.stdout.write(f"{company.name}: {inv.status} aylanma={inv.turnover} jami={inv.total}")
        self.stdout.write(self.style.SUCCESS(f"{period:%Y-%m}: yangi {created}, mavjud {skipped}"))

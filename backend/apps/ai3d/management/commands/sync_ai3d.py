from django.core.management.base import BaseCommand

from apps.ai3d import services
from apps.ai3d.models import Generation


class Command(BaseCommand):
    help = "Tugamagan AI 3D topshiriqlar holatini yangilaydi (cron: har daqiqada; GPU ishlatmaydi)."

    def handle(self, *args, **options):
        pending = list(Generation.objects.filter(status__in=Generation.ACTIVE))
        for gen in pending:
            services.sync(gen)
        b = services.budget()
        self.stdout.write(f"tekshirildi: {len(pending)}, budjet: {b['spent_uzs']:,} / {b['limit_uzs']:,} so'm")

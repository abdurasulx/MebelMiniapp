from django.core.management.base import BaseCommand

from apps.filestore import services
from apps.filestore.models import StorageMigration


class Command(BaseCommand):
    help = "Fayllarni yangi omborga ko'chiradi (odatda super admin sahifasidan ishga tushadi)."

    def add_arguments(self, parser):
        parser.add_argument("migration_id")

    def handle(self, *args, **options):
        job = StorageMigration.objects.select_related("target").get(pk=options["migration_id"])
        services.run(job)
        self.stdout.write(f"{job.status}: {job.done}/{job.total}, xato {job.failed}")

from django.core.management.base import BaseCommand

from apps.assets.models import Model3D


class Command(BaseCommand):
    help = "Avval yuklangan 3D modellarda VIDA AI belgisini qidirib, is_ai_generated'ni qo'yadi."

    def handle(self, *args, **options):
        found = 0
        for model in Model3D.objects.filter(is_deleted=False, is_ai_generated=False).iterator():
            for field in (model.glb_file, model.usdz_file):
                if not field:
                    continue
                try:
                    with field.open("rb") as f:
                        is_ai = Model3D.file_is_ai(f)
                except OSError:
                    continue
                if is_ai:
                    Model3D.objects.filter(pk=model.pk).update(is_ai_generated=True)
                    found += 1
                    break
        self.stdout.write(self.style.SUCCESS(f"AI deb belgilandi: {found}"))

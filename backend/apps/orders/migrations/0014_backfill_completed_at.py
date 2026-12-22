from django.db import migrations
from django.db.models import F


def backfill(apps, schema_editor):
    Order = apps.get_model("orders", "Order")
    # Eski yakunlangan buyurtmalarda aniq vaqt yo'q — oxirgi o'zgarish vaqti yaqin qiymat.
    Order.objects.filter(status="completed", completed_at__isnull=True).update(completed_at=F("updated_at"))


class Migration(migrations.Migration):
    dependencies = [("orders", "0013_order_completed_at")]
    operations = [migrations.RunPython(backfill, migrations.RunPython.noop)]

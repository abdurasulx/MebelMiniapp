from django.db import migrations

FEATURES = ["tile", "wallpaper", "grout", "pattern", "projects", "calculator", "estimate"]


def seed(apps, schema_editor):
    ARPlan = apps.get_model("ar_studio", "ARPlan")
    # Boshlang'ich narx TASDIQLANMAGAN: tariflar nofaol va narxsiz yaratiladi — superadmin narx qo'yib yoqadi.
    for code, name, period, order in (
        ("pro-month", "AR Studio PRO — oylik", "month", 1),
        ("pro-year", "AR Studio PRO — yillik", "year", 2),
    ):
        ARPlan.objects.get_or_create(
            code=code,
            defaults=dict(
                name=name, billing_period=period, price=0, is_active=False, sort_order=order,
                features=FEATURES, limits={"projects": 50},
            ),
        )


class Migration(migrations.Migration):
    dependencies = [("ar_studio", "0001_initial")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]

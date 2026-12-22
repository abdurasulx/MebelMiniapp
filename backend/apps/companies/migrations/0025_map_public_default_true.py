from django.db import migrations, models


def enable_existing(apps, schema_editor):
    # Do'kon xaritasi standart ko'rinadigan bo'ldi: mavjud firmalar uchun ham yoqiladi (sozlamalarda o'chirish mumkin).
    apps.get_model("companies", "Company").objects.filter(map_public=False).update(map_public=True)


class Migration(migrations.Migration):
    dependencies = [("companies", "0024_company_map_public")]
    operations = [
        migrations.AlterField(model_name="company", name="map_public", field=models.BooleanField(default=True)),
        migrations.RunPython(enable_existing, migrations.RunPython.noop),
    ]

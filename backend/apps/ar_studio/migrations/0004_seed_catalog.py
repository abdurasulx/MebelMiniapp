from django.db import migrations

from apps.ar_studio import catalog_seed


def seed(apps, schema_editor):
    ARMaterial = apps.get_model("ar_studio", "ARMaterial")
    for name, w, h, pack, finish, style, grout in catalog_seed.TILES:
        ARMaterial.objects.get_or_create(
            kind="tile", name=name, source="test",
            defaults=dict(width_mm=w, height_mm=h, pack_qty=pack, finish=finish, style=style,
                          grout_default_mm=grout, price_unit=0),
        )
    for name, rw, rl, repeat, match, finish, style in catalog_seed.WALLPAPERS:
        ARMaterial.objects.get_or_create(
            kind="wallpaper", name=name, source="test",
            defaults=dict(width_mm=rw, roll_length_mm=rl, pattern_repeat_mm=repeat, match_type=match,
                          finish=finish, style=style, pack_qty=1, price_unit=0),
        )


class Migration(migrations.Migration):
    dependencies = [("ar_studio", "0003_material_catalog_fields")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]

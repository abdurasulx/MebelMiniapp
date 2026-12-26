from django.db import migrations

# Sinov materiallari: ambientCG (CC0) teksturalari — https://ambientcg.com. Mahalliy brend/SKU emas.
# O'lchamlar sinov uchun (docs/ar_test_materials_ambientcg.json); `style.texture` — mijoz ilovasiga biriktirilgan rasm nomi.
TILES = [("Kulrang marmar (ambientCG)", "Marble012"), ("Qora marmar (ambientCG)", "Marble006")]
WALLS = [("Oboy 1A", "Wallpaper001A"), ("Oboy 1B", "Wallpaper001B"), ("Oboy 1C", "Wallpaper001C"),
         ("Oboy 2A", "Wallpaper002A"), ("Oboy 2B", "Wallpaper002B"), ("Oboy 2C", "Wallpaper002C")]


def seed(apps, schema_editor):
    M = apps.get_model("ar_studio", "ARMaterial")
    for name, tex in TILES:
        M.objects.get_or_create(kind="tile", name=name, source="test", defaults=dict(
            width_mm=600, height_mm=1200, grout_default_mm=3, pack_qty=2, finish="glossy", price_unit=0,
            style={"pattern": "marble", "base": "#B8B9BA", "accent": "#6E7072", "texture": tex, "license": "CC0 ambientCG"}))
    for name, tex in WALLS:
        M.objects.get_or_create(kind="wallpaper", name=name, source="test", defaults=dict(
            width_mm=1060, roll_length_mm=10050, pattern_repeat_mm=1060, match_type="straight", finish="mat", pack_qty=1,
            price_unit=0, style={"pattern": "solid", "base": "#E4D9C3", "accent": "#D6C9AE", "texture": tex, "license": "CC0 ambientCG"}))


class Migration(migrations.Migration):
    dependencies = [("ar_studio", "0005_arproject")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]

from django.db import migrations

# Sinov: katalog FOTOLARI (glotr.uz — ZHIFA plitka, dastyorbozor.uz — ParI oboy). Rasm egasidan ruxsat olinmagan — FAQAT ichki sinov.
# Ommaviy katalogga chiqarishdan oldin ruxsat va original tekstura so'rang. O'lchamlar sinov masshtabi, rulon eni/rapport tasdiqlanmagan.
ROWS = [('ZHIFA N906', 'ZHIFA_N906', 'tile', 600, 1200, 'https://glotr.uz/keramogranitnaya-plitka-zhifa-ceramics-n906-6001200-mm-svetlo-bejevaya-glyantsevaya-pod-naturalniy-mramor-p-1183225/', '#E2DCD5'), ('ZHIFA ZF612026F', 'ZHIFA_ZF612026F', 'tile', 600, 1200, 'https://glotr.uz/uz/zhifa-ceramics-zf612026f-6001200-mm-olchamli-mat-keramik-granit-plitka-p-1183172/', '#818185'), ('ZHIFA N912', 'ZHIFA_N912', 'tile', 600, 1200, 'https://glotr.uz/keramogranitnaya-plitka-zhifa-ceramics-n912-6001200-mm-belaya-pod-mramor-glyantsevaya-p-1183237/', '#EAE7E8'), ('ParI 9055-12', 'ParI_9055_12', 'wallpaper', 530, 604, 'https://dastyorbozor.uz/p/0367241c-7a99-4432-8658-474acb1be9a1', '#A0A09A'), ('ParI 9055-1', 'ParI_9055_1', 'wallpaper', 530, 563, 'https://dastyorbozor.uz/p/ec341b9c-b095-402e-835c-e894e1a778ec', '#ABAAA3'), ('ParI 9055-13', 'ParI_9055_13', 'wallpaper', 530, 564, 'https://dastyorbozor.uz/p/51e67558-36fb-4052-8416-fe475e93f03b', '#9C9C9A'), ('ParI 290713', 'ParI_290713', 'wallpaper', 530, 597, 'https://dastyorbozor.uz/p/d34abbe3-2d38-434b-ad11-68a18358af8a', '#9BA09C'), ('ParI 9056-1', 'ParI_9056_1', 'wallpaper', 530, 605, 'https://dastyorbozor.uz/p/aaed5e32-7462-4e4c-8999-78588fecc0de', '#90918E'), ('ParI 9056-2', 'ParI_9056_2', 'wallpaper', 530, 616, 'https://dastyorbozor.uz/p/6e7adb36-4dda-440b-9fd4-d586dae52bf4', '#969591'), ('ParI 9056-7', 'ParI_9056_7', 'wallpaper', 530, 613, 'https://dastyorbozor.uz/p/b77a7b7c-497a-49c5-8c9c-4eaba1326966', '#959590')]


def seed(apps, schema_editor):
    M = apps.get_model("ar_studio", "ARMaterial")
    for name, tex, kind, w, h, src, avg in ROWS:
        style = {"pattern": "solid", "base": avg, "accent": avg, "texture": tex, "uv": "full",
                 "license": "unverified_photo_test_only", "source_url": src}
        if kind == "tile":
            M.objects.get_or_create(kind="tile", name=name, source="test", defaults=dict(
                width_mm=w, height_mm=h, grout_default_mm=2, pack_qty=2, finish="glossy", price_unit=0, style=style))
        else:
            M.objects.get_or_create(kind="wallpaper", name=name, source="test", defaults=dict(
                width_mm=w, roll_length_mm=10050, pattern_repeat_mm=h, match_type="straight", finish="mat", pack_qty=1,
                price_unit=0, style=style))


class Migration(migrations.Migration):
    dependencies = [("ar_studio", "0006_seed_ambientcg_test")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]

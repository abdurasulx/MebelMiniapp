from datetime import date

from django.db import migrations

TIERS = [
    (1_000_000, 50_000), (2_000_000, 80_000), (3_000_000, 110_000), (5_000_000, 150_000),
    (10_000_000, 250_000), (20_000_000, 400_000), (30_000_000, 550_000), (50_000_000, 750_000),
    (100_000_000, 1_200_000), (200_000_000, 2_000_000), (500_000_000, 4_000_000), (1_000_000_000, 6_000_000),
]


def seed(apps, schema_editor):
    Version = apps.get_model("market_billing", "TariffVersion")
    Tier = apps.get_model("market_billing", "TariffTier")
    v, created = Version.objects.get_or_create(effective_from=date(2026, 1, 1), defaults={"note": "Boshlang'ich tarif jadvali (v1.0)"})
    if created:
        for limit, total in TIERS:
            Tier.objects.create(version=v, upper_limit=limit, total_fee=total)


class Migration(migrations.Migration):
    dependencies = [("market_billing", "0001_initial")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("ar_studio", "0002_seed_plans")]

    operations = [
        migrations.AddField("armaterial", "brand", models.CharField(blank=True, max_length=100)),
        migrations.AddField("armaterial", "source", models.CharField(default="test", max_length=20)),
        migrations.AddField("armaterial", "style", models.JSONField(blank=True, default=dict)),
        migrations.CreateModel(
            name="ARSession",
            fields=[
                ("id", models.UUIDField(default=__import__("uuid").uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("is_deleted", models.BooleanField(default=False)),
                ("status", models.CharField(choices=[("active", "Faol"), ("ended", "Tugagan")], default="active", max_length=8)),
                ("started_at", models.DateTimeField(default=__import__("django.utils.timezone", fromlist=["now"]).now)),
                ("ended_at", models.DateTimeField(blank=True, null=True)),
                ("frames", models.PositiveIntegerField(default=0)),
                ("gpu_ms", models.PositiveBigIntegerField(default=0)),
                ("user", models.ForeignKey(on_delete=models.deletion.CASCADE, related_name="ar_sessions", to="users.user")),
            ],
            options={"ordering": ("-started_at",)},
        ),
    ]

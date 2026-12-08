from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("missions", "0002_cartography")]

    operations = [
        migrations.AddField(model_name="observation", name="certainty", field=models.FloatField(blank=True, null=True)),
        migrations.AddField(model_name="observation", name="rejected", field=models.BooleanField(default=False)),
    ]

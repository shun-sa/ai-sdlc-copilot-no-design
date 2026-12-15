# Creates the single order number counter row used by FR-030 (order
# numbers PO- + 8 digits).
from django.db import migrations


def create_counter(apps, schema_editor):
    counter = apps.get_model("orders", "OrderNumberCounter")
    counter.objects.get_or_create(name="order", defaults={"last_value": 0})


class Migration(migrations.Migration):
    dependencies = [("orders", "0001_initial")]

    operations = [migrations.RunPython(create_counter, migrations.RunPython.noop)]

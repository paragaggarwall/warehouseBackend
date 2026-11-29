"""Fixed reference data every install needs: the 24 storage locations and the shuttle."""
from django.db import migrations

from warehouse.layout import COLUMNS, ROWS, TRANSFER_POINT


def create_layout(apps, schema_editor):
    # apps.get_model gives the model as it was at this point in migration history.
    StorageLocation = apps.get_model("warehouse", "StorageLocation")
    Shuttle = apps.get_model("warehouse", "Shuttle")
    db = schema_editor.connection.alias

    StorageLocation.objects.using(db).bulk_create(
        StorageLocation(code=f"{column}{row}", column=column, row=row)
        for row in ROWS
        for column in COLUMNS
        if f"{column}{row}" != TRANSFER_POINT
    )
    Shuttle.objects.using(db).create(code="SHUTTLE-01", status="idle", battery_percent=87)


def remove_layout(apps, schema_editor):
    db = schema_editor.connection.alias
    apps.get_model("warehouse", "Shuttle").objects.using(db).all().delete()
    apps.get_model("warehouse", "StorageLocation").objects.using(db).all().delete()


class Migration(migrations.Migration):
    dependencies = [("warehouse", "0001_initial")]

    operations = [migrations.RunPython(create_layout, remove_layout)]

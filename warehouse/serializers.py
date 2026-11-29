from django.core.validators import RegexValidator
from rest_framework import serializers

from warehouse.layout import MAX_QUANTITY, MIN_QUANTITY, TRANSFER_POINT
from warehouse.models import Pallet, Shuttle, StorageLocation


class LoadPalletSerializer(serializers.Serializer):
    """Validates input only. Whether things are free or unique is decided by the database."""

    # CharField trims surrounding whitespace before any other rule runs.
    pallet_number = serializers.CharField(
        max_length=32,
        validators=[
            RegexValidator(r"\A[A-Za-z0-9_-]+\Z", "Use only letters, digits, '-' and '_'.")
        ],
    )
    barcode = serializers.CharField(
        min_length=4,
        max_length=64,
        validators=[RegexValidator(r"\A\S+\Z", "Barcode cannot contain spaces.")],
    )
    item_name = serializers.CharField(max_length=120)
    quantity = serializers.IntegerField(min_value=MIN_QUANTITY, max_value=MAX_QUANTITY)
    location = serializers.CharField(max_length=2)

    def validate_pallet_number(self, value):
        return value.upper()  # "pal-1" and "PAL-1" are the same pallet

    def validate_location(self, value):
        code = value.upper()
        if code == TRANSFER_POINT:
            raise serializers.ValidationError(
                f"{TRANSFER_POINT} is the transfer point and cannot store a pallet."
            )
        location = StorageLocation.objects.filter(code=code).first()
        if location is None:
            raise serializers.ValidationError("Unknown storage location.")
        return location  # the service receives the object, not the text


class PalletSerializer(serializers.ModelSerializer):
    """Response shape for a pallet. Users and locations appear as readable names."""

    location = serializers.CharField(source="location.code")
    loaded_by = serializers.CharField(source="loaded_by.username")
    unloaded_by = serializers.CharField(
        source="unloaded_by.username", default=None, allow_null=True
    )

    class Meta:
        model = Pallet
        fields = [
            "id",
            "pallet_number",
            "barcode",
            "item_name",
            "quantity",
            "location",
            "loaded_at",
            "loaded_by",
            "unloaded_at",
            "unloaded_by",
        ]


class ShuttleSerializer(serializers.ModelSerializer):
    status_label = serializers.CharField(source="get_status_display")

    class Meta:
        model = Shuttle
        fields = ["code", "status", "status_label", "battery_percent", "updated_at"]

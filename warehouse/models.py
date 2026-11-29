from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.utils import timezone

from warehouse.layout import COLUMNS, MAX_QUANTITY, MIN_QUANTITY, ROWS, TRANSFER_POINT

# A pallet is in stock until it has an unload time.
IN_STOCK = Q(unloaded_at__isnull=True)


class StorageLocation(models.Model):
    """One of the 24 places that can hold a pallet. A1 is deliberately not stored."""

    code = models.CharField(max_length=2, unique=True)
    column = models.CharField(max_length=1)
    row = models.PositiveSmallIntegerField()

    class Meta:
        ordering = ["row", "column"]
        constraints = [
            models.UniqueConstraint(fields=["column", "row"], name="location_position_unique"),
            models.CheckConstraint(
                condition=Q(column__in=COLUMNS, row__in=ROWS), name="location_on_grid"
            ),
            models.CheckConstraint(
                condition=~(Q(code=TRANSFER_POINT) | Q(column="A", row=1)),
                name="location_not_transfer_point",
            ),
        ]

    def __str__(self):
        return self.code


class Pallet(models.Model):
    """One stay in the warehouse. Unloading fills in unloaded_at; rows are not deleted.

    The same table therefore answers "what is here now" and "what was here then".
    """

    pallet_number = models.CharField(max_length=32)
    barcode = models.CharField(max_length=64)
    item_name = models.CharField(max_length=120)
    quantity = models.PositiveIntegerField()
    location = models.ForeignKey(
        StorageLocation, on_delete=models.PROTECT, related_name="pallets"
    )
    # default (not auto_now_add) so that sample history can be dated in the past.
    loaded_at = models.DateTimeField(default=timezone.now)
    # PROTECT: a user who moved stock cannot be deleted, only deactivated.
    loaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="pallets_loaded"
    )
    unloaded_at = models.DateTimeField(null=True, blank=True)
    unloaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="pallets_unloaded",
        null=True,
        blank=True,
    )

    class Meta:
        ordering = ["-loaded_at", "-id"]
        constraints = [
            # Partial unique indexes: they apply only to rows that are still in stock.
            models.UniqueConstraint(
                fields=["location"], condition=IN_STOCK, name="one_pallet_per_location"
            ),
            models.UniqueConstraint(
                fields=["pallet_number"], condition=IN_STOCK, name="pallet_number_in_stock_unique"
            ),
            models.UniqueConstraint(
                fields=["barcode"], condition=IN_STOCK, name="barcode_in_stock_unique"
            ),
            models.CheckConstraint(
                condition=Q(quantity__gte=MIN_QUANTITY, quantity__lte=MAX_QUANTITY),
                name="pallet_quantity_in_range",
            ),
            # Unload time and user are set together, and never before the load time.
            models.CheckConstraint(
                condition=(
                    Q(unloaded_at__isnull=True, unloaded_by__isnull=True)
                    | Q(
                        unloaded_at__isnull=False,
                        unloaded_by__isnull=False,
                        unloaded_at__gte=F("loaded_at"),
                    )
                ),
                name="pallet_unload_consistent",
            ),
        ]

    def __str__(self):
        return self.pallet_number


class Shuttle(models.Model):
    class Status(models.TextChoices):
        IDLE = "idle", "Idle"
        BUSY = "busy", "Busy"
        CHARGING = "charging", "Charging"
        MAINTENANCE = "maintenance", "Maintenance"
        OFFLINE = "offline", "Offline"

    code = models.CharField(max_length=32, unique=True)
    status = models.CharField(max_length=16, choices=Status.choices)
    battery_percent = models.PositiveSmallIntegerField()
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=["idle", "busy", "charging", "maintenance", "offline"]),
                name="shuttle_status_valid",
            ),
            models.CheckConstraint(
                condition=Q(battery_percent__lte=100), name="shuttle_battery_max_100"
            ),
        ]

    def __str__(self):
        return self.code

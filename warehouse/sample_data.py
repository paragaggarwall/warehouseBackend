"""Synthetic pallet history, dated relative to the day the database is first seeded."""
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.utils import timezone

from warehouse.models import Pallet, StorageLocation

# (location, item, quantity, loaded days ago, unloaded days ago or None if still in stock)
# Every event is at least one day old, so nothing is ever dated in the future.
SAMPLE_STAYS = [
    ("B1", "Steel brackets", 400, 9, None),
    ("C1", "Packing tape", 960, 8, 4),
    ("E1", "Safety gloves", 250, 8, 5),
    ("D2", "LED panels", 60, 7, None),
    ("E3", "Cable reels", 35, 6, 2),
    ("B3", "Ball bearings", 1200, 6, None),
    ("A4", "Paper cartons", 500, 5, None),
    ("C5", "Hand tools", 80, 5, 1),
    ("D4", "PVC fittings", 750, 4, None),
    ("C1", "Label rolls", 300, 3, None),
    ("E5", "Filter cartridges", 140, 2, None),
    ("B2", "Hex bolts", 5000, 2, None),
    ("A2", "Work boots", 48, 1, None),
    ("D3", "Battery packs", 90, 1, None),
]


def create_sample_history(user):
    zone = ZoneInfo(settings.WAREHOUSE_TIME_ZONE)
    today = timezone.localtime(timezone.now(), zone).date()

    def at(days_ago, hour):
        return datetime.combine(today - timedelta(days=days_ago), time(hour), tzinfo=zone)

    locations = {location.code: location for location in StorageLocation.objects.all()}
    pallets = []
    for number, (code, item, quantity, loaded, unloaded) in enumerate(SAMPLE_STAYS, start=1):
        pallets.append(
            Pallet(
                pallet_number=f"DEMO-{number:03d}",
                barcode=f"DEMO-BC-{number:04d}",
                item_name=item,
                quantity=quantity,
                location=locations[code],
                loaded_at=at(loaded, 10),
                loaded_by=user,
                unloaded_at=None if unloaded is None else at(unloaded, 16),
                unloaded_by=None if unloaded is None else user,
            )
        )
    Pallet.objects.bulk_create(pallets)

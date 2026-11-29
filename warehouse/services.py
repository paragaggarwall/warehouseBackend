"""Business logic and database work. Views call these functions."""
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone

from config.exceptions import Conflict
from warehouse.layout import COLUMNS, ROWS, TRANSFER_POINT
from warehouse.models import IN_STOCK, Pallet, Shuttle, StorageLocation
from warehouse.serializers import PalletSerializer

HISTORY_DAYS = 7
RECENT_MOVEMENTS = 10


def _pallets():
    # select_related joins these tables, avoiding one extra query per pallet.
    return Pallet.objects.select_related("location", "loaded_by", "unloaded_by")


def get_map():
    in_stock = {pallet.location_id: pallet for pallet in _pallets().filter(IN_STOCK)}
    locations = []
    for location in StorageLocation.objects.all():
        pallet = in_stock.get(location.id)
        locations.append(
            {
                "code": location.code,
                "column": location.column,
                "row": location.row,
                "pallet": PalletSerializer(pallet).data if pallet else None,
            }
        )
    return {
        "columns": COLUMNS,
        "rows": ROWS,
        "transfer_point": TRANSFER_POINT,
        "locations": locations,
    }


def get_shuttle():
    shuttle = Shuttle.objects.order_by("id").first()
    if shuttle is None:
        raise Http404("No shuttle is configured.")
    return shuttle


def load_pallet(*, user, pallet_number, barcode, item_name, quantity, location):
    """Insert first and let the unique constraints decide.

    Checking "is it free?" before inserting would let two technicians both pass the
    check and then both load the same location.
    """
    try:
        with transaction.atomic():
            return Pallet.objects.create(
                pallet_number=pallet_number,
                barcode=barcode,
                item_name=item_name,
                quantity=quantity,
                location=location,
                loaded_by=user,
            )
    except IntegrityError:
        # The insert was rejected. Now look up why, to give a useful message.
        raise Conflict(_load_conflicts(location, pallet_number, barcode)) from None


def _load_conflicts(location, pallet_number, barcode):
    in_stock = Pallet.objects.filter(IN_STOCK)
    errors = {}
    if in_stock.filter(location=location).exists():
        errors["location"] = [f"{location.code} is already occupied."]
    if in_stock.filter(pallet_number=pallet_number).exists():
        errors["pallet_number"] = ["A pallet with this number is already in stock."]
    if in_stock.filter(barcode=barcode).exists():
        errors["barcode"] = ["A pallet with this barcode is already in stock."]
    # Empty means the clashing pallet was unloaded between the insert and this lookup.
    return errors or {"detail": "The warehouse changed while loading. Please try again."}


def unload_pallet(*, user, pallet_id):
    """Identified by pallet, not location, so a stale screen cannot remove a newer pallet."""
    get_object_or_404(Pallet, pk=pallet_id)
    # One UPDATE ... WHERE unloaded_at IS NULL. Of two simultaneous requests,
    # only one can change the row; the other updates nothing.
    updated = Pallet.objects.filter(IN_STOCK, pk=pallet_id).update(
        unloaded_at=timezone.now(), unloaded_by=user
    )
    if not updated:
        raise Conflict({"detail": "This pallet has already been unloaded."})
    return _pallets().get(pk=pallet_id)


def get_dashboard():
    total = StorageLocation.objects.count()
    stock = _pallets().filter(IN_STOCK).order_by("location__row", "location__column")
    occupied = len(stock)
    return {
        "generated_at": timezone.now(),
        "time_zone": settings.WAREHOUSE_TIME_ZONE,
        "current": {
            "total": total,
            "occupied": occupied,
            "free": total - occupied,
            "total_quantity": sum(pallet.quantity for pallet in stock),
        },
        "history": _occupancy_history(total),
        "pallets": PalletSerializer(stock, many=True).data,
        "recent_movements": _recent_movements(),
    }


def _occupancy_history(total):
    """For each of the last 7 days: pallets in stock at the end of that day.

    Today has not ended, so its value is the current occupancy.
    """
    zone = ZoneInfo(settings.WAREHOUSE_TIME_ZONE)
    today = timezone.localtime(timezone.now(), zone).date()
    history = []
    for days_ago in range(HISTORY_DAYS - 1, -1, -1):
        day = today - timedelta(days=days_ago)
        # Midnight that closes this day.
        day_end = datetime.combine(day + timedelta(days=1), time.min, tzinfo=zone)
        occupied = Pallet.objects.filter(
            Q(unloaded_at__isnull=True) | Q(unloaded_at__gte=day_end),
            loaded_at__lt=day_end,
        ).count()
        history.append({"date": day.isoformat(), "occupied": occupied, "free": total - occupied})
    return history


def _recent_movements():
    """The latest loads and unloads, newest first."""
    movements = []
    loads = _pallets().order_by("-loaded_at")[:RECENT_MOVEMENTS]
    unloads = _pallets().exclude(IN_STOCK).order_by("-unloaded_at")[:RECENT_MOVEMENTS]
    for kind, pallets in (("load", loads), ("unload", unloads)):
        for pallet in pallets:
            is_load = kind == "load"
            movements.append(
                {
                    "type": kind,
                    "pallet_id": pallet.id,
                    "pallet_number": pallet.pallet_number,
                    "item_name": pallet.item_name,
                    "location": pallet.location.code,
                    "at": pallet.loaded_at if is_load else pallet.unloaded_at,
                    "by": (pallet.loaded_by if is_load else pallet.unloaded_by).username,
                }
            )
    movements.sort(key=lambda movement: movement["at"], reverse=True)
    return movements[:RECENT_MOVEMENTS]

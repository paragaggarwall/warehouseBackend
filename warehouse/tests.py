import os
from datetime import timedelta
from io import StringIO
from unittest import mock

from django.core.management import CommandError, call_command
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from accounts.models import Role, User
from warehouse.models import IN_STOCK, Pallet, Shuttle, StorageLocation
from warehouse.services import get_dashboard

DEMO_ENV = {
    f"EVAL_{role}_{field}": value
    for role in ("ADMIN", "AUDITOR", "TECHNICIAN")
    for field, value in (
        ("USERNAME", f"demo_{role.lower()}"),
        ("PASSWORD", f"test-only-{role.lower()}-pass"),
    )
}


class LayoutTests(TestCase):
    def test_migrations_create_24_locations_and_one_shuttle(self):
        codes = set(StorageLocation.objects.values_list("code", flat=True))
        self.assertEqual(len(codes), 24)
        self.assertNotIn("A1", codes)
        self.assertEqual(Shuttle.objects.count(), 1)

    def test_database_rejects_a1(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            StorageLocation.objects.create(code="A1", column="A", row=1)


class PalletConstraintTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("tech", role=Role.TECHNICIAN)
        self.b2 = StorageLocation.objects.get(code="B2")
        self.c3 = StorageLocation.objects.get(code="C3")
        self.pallet = self.make()

    def make(self, **overrides):
        fields = {
            "pallet_number": "PAL-1",
            "barcode": "BAR-0001",
            "item_name": "Widgets",
            "quantity": 5,
            "location": self.b2,
            "loaded_by": self.user,
        }
        return Pallet.objects.create(**{**fields, **overrides})

    def assert_rejected(self, **overrides):
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.make(**overrides)

    def test_one_pallet_per_location(self):
        self.assert_rejected(pallet_number="PAL-2", barcode="BAR-0002")

    def test_number_and_barcode_unique_while_in_stock(self):
        self.assert_rejected(location=self.c3, barcode="BAR-0002")
        self.assert_rejected(location=self.c3, pallet_number="PAL-2")

    def test_everything_is_reusable_after_unload(self):
        self.pallet.unloaded_at = timezone.now()
        self.pallet.unloaded_by = self.user
        self.pallet.save()
        self.make()  # same location, number and barcode
        self.assertEqual(Pallet.objects.count(), 2)

    def test_quantity_bounds(self):
        for quantity in (0, 100_001):
            self.assert_rejected(
                pallet_number="PAL-2", barcode="BAR-0002", location=self.c3, quantity=quantity
            )

    def test_unload_fields_must_be_consistent(self):
        before = self.pallet.loaded_at - timedelta(minutes=1)
        for changes in (
            {"unloaded_at": timezone.now()},  # no user
            {"unloaded_at": before, "unloaded_by": self.user},  # before it was loaded
        ):
            with self.assertRaises(IntegrityError), transaction.atomic():
                Pallet.objects.filter(pk=self.pallet.pk).update(**changes)


@mock.patch.dict(os.environ, DEMO_ENV)
class SeedDemoTests(TestCase):
    def seed(self):
        call_command("seed_demo", stdout=StringIO())

    def test_adds_sample_history_once(self):
        self.seed()
        self.seed()
        self.assertEqual(Pallet.objects.count(), 14)
        self.assertEqual(Pallet.objects.filter(IN_STOCK).count(), 10)
        self.assertFalse(Pallet.objects.filter(loaded_at__gt=timezone.now()).exists())
        self.assertFalse(Pallet.objects.filter(unloaded_at__gt=timezone.now()).exists())
        occupied = [day["occupied"] for day in get_dashboard()["history"]]
        self.assertEqual(occupied, [6, 7, 7, 8, 9, 10, 10])

    def test_existing_pallets_are_left_alone(self):
        user = User.objects.create_user("someone_else", role=Role.TECHNICIAN)
        Pallet.objects.create(
            pallet_number="REAL-1",
            barcode="REAL-0001",
            item_name="Real stock",
            quantity=1,
            location=StorageLocation.objects.get(code="B1"),
            loaded_by=user,
        )
        self.seed()
        self.assertEqual(
            list(Pallet.objects.values_list("pallet_number", flat=True)), ["REAL-1"]
        )

    def test_repeating_does_not_duplicate_or_touch_other_users(self):
        User.objects.create_user("someone_else", role=Role.AUDITOR)
        self.seed()
        self.seed()
        self.assertEqual(User.objects.count(), 4)
        admin = User.objects.get(username="demo_admin")
        self.assertEqual(admin.role, Role.ADMIN)
        self.assertTrue(admin.check_password("test-only-admin-pass"))

    def test_rerun_restores_access_and_applies_new_password(self):
        self.seed()
        User.objects.filter(username="demo_auditor").update(is_active=False)
        with mock.patch.dict(os.environ, {"EVAL_AUDITOR_PASSWORD": "a-brand-new-password"}):
            self.seed()
        auditor = User.objects.get(username="demo_auditor")
        self.assertTrue(auditor.is_active)
        self.assertTrue(auditor.check_password("a-brand-new-password"))

    def test_missing_variable_writes_nothing(self):
        with mock.patch.dict(os.environ, {"EVAL_TECHNICIAN_PASSWORD": ""}):
            with self.assertRaisesMessage(CommandError, "EVAL_TECHNICIAN_PASSWORD"):
                self.seed()
        self.assertEqual(User.objects.count(), 0)

    def test_weak_password_is_rejected_without_echoing_it(self):
        with mock.patch.dict(os.environ, {"EVAL_ADMIN_PASSWORD": "has space inside"}):
            with self.assertRaises(CommandError) as caught:
                self.seed()
        self.assertNotIn("has space inside", str(caught.exception))
        self.assertEqual(User.objects.count(), 0)

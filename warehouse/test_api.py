from datetime import datetime
from unittest import mock
from zoneinfo import ZoneInfo

from rest_framework.test import APITestCase

from accounts.models import Role, User
from warehouse.models import Pallet, StorageLocation

IST = ZoneInfo("Asia/Kolkata")


class ApiTestCase(APITestCase):
    def setUp(self):
        self.users = {
            role: User.objects.create_user(f"{role}_user", role=role) for role in Role
        }
        self.sign_in(Role.TECHNICIAN)

    def sign_in(self, role):
        # Skips the token step; token handling is covered in accounts/tests.py.
        self.client.force_authenticate(self.users[role])

    def load(self, **overrides):
        body = {
            "pallet_number": "PAL-1",
            "barcode": "BAR-0001",
            "item_name": "Widgets",
            "quantity": 5,
            "location": "B2",
        }
        return self.client.post("/api/pallets/", {**body, **overrides}, format="json")

    def unload(self, pallet_id):
        return self.client.post(f"/api/pallets/{pallet_id}/unload/")

    def cell(self, code):
        locations = self.client.get("/api/map/").data["locations"]
        return next(location for location in locations if location["code"] == code)


class AccessTests(ApiTestCase):
    def test_every_endpoint_needs_a_signed_in_user(self):
        self.client = self.client_class()  # a fresh client with no user
        for path in ("/api/map/", "/api/shuttle/", "/api/dashboard/"):
            self.assertEqual(self.client.get(path).status_code, 401, path)
        self.assertEqual(self.load().status_code, 401)
        self.assertEqual(self.unload(1).status_code, 401)

    def test_all_roles_can_see_map_and_shuttle(self):
        for role in Role:
            self.sign_in(role)
            self.assertEqual(self.client.get("/api/map/").status_code, 200, role)
            self.assertEqual(self.client.get("/api/shuttle/").status_code, 200, role)

    def test_auditor_cannot_change_stock(self):
        pallet_id = self.load().data["id"]
        self.sign_in(Role.AUDITOR)
        self.assertEqual(self.load(location="C3").status_code, 403)
        self.assertEqual(self.unload(pallet_id).status_code, 403)
        self.assertEqual(Pallet.objects.get().unloaded_at, None)

    def test_admin_can_load_and_unload(self):
        self.sign_in(Role.ADMIN)
        response = self.load()
        self.assertEqual(response.status_code, 201)
        self.assertEqual(self.unload(response.data["id"]).status_code, 200)

    def test_dashboard_is_for_auditor_and_admin(self):
        expected = {Role.ADMIN: 200, Role.AUDITOR: 200, Role.TECHNICIAN: 403}
        for role, status in expected.items():
            self.sign_in(role)
            self.assertEqual(self.client.get("/api/dashboard/").status_code, status, role)


class MapAndShuttleTests(ApiTestCase):
    def test_empty_map_has_24_free_locations_and_names_the_transfer_point(self):
        data = self.client.get("/api/map/").data
        self.assertEqual(data["transfer_point"], "A1")
        self.assertEqual(len(data["locations"]), 24)
        self.assertTrue(all(location["pallet"] is None for location in data["locations"]))
        self.assertNotIn("A1", [location["code"] for location in data["locations"]])

    def test_map_uses_a_fixed_number_of_queries(self):
        self.load()
        self.load(pallet_number="PAL-2", barcode="BAR-0002", location="C3")
        with self.assertNumQueries(2):
            self.client.get("/api/map/")

    def test_shuttle_shows_stored_values(self):
        data = self.client.get("/api/shuttle/").data
        self.assertEqual(data["code"], "SHUTTLE-01")
        self.assertEqual(data["status"], "idle")
        self.assertEqual(data["status_label"], "Idle")
        self.assertEqual(data["battery_percent"], 87)


class LoadTests(ApiTestCase):
    def test_load_stores_pallet_and_shows_it_on_the_map(self):
        response = self.load(pallet_number="  pal-1 ", location="b2", item_name="  Widgets ")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["pallet_number"], "PAL-1")
        self.assertEqual(response.data["location"], "B2")
        self.assertEqual(response.data["item_name"], "Widgets")
        self.assertEqual(response.data["loaded_by"], "technician_user")
        self.assertIsNone(response.data["unloaded_by"])
        self.assertEqual(self.cell("B2")["pallet"]["id"], response.data["id"])

    def test_invalid_fields_are_reported_by_name(self):
        cases = {
            "pallet_number": ["", "   ", "has space", "x" * 33, "bad/slash"],
            "barcode": ["", "abc", "has space", "x" * 65],
            "item_name": ["", "   ", "x" * 121],
            "quantity": [0, -1, 100_001, 1.5, "many", None],
            "location": ["", "A1", "a1", "F1", "A6", "B22"],
        }
        for field, values in cases.items():
            for value in values:
                with self.subTest(field=field, value=value):
                    response = self.load(**{field: value})
                    self.assertEqual(response.status_code, 400)
                    self.assertIn(field, response.data)
        self.assertEqual(Pallet.objects.count(), 0)

    def test_missing_fields_are_all_reported(self):
        response = self.client.post("/api/pallets/", {}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            set(response.data),
            {"pallet_number", "barcode", "item_name", "quantity", "location"},
        )

    def test_boundary_values_are_accepted(self):
        response = self.load(pallet_number="x" * 32, barcode="y" * 64, quantity=100_000)
        self.assertEqual(response.status_code, 201)

    def test_occupied_location_is_409(self):
        self.load()
        response = self.load(pallet_number="PAL-2", barcode="BAR-0002")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data, {"location": ["B2 is already occupied."]})

    def test_duplicate_number_and_barcode_are_both_reported(self):
        self.load()
        response = self.load(pallet_number="pal-1", location="C3")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(set(response.data), {"pallet_number", "barcode"})
        self.assertEqual(Pallet.objects.count(), 1)

    def test_client_cannot_choose_who_or_when(self):
        response = self.load(loaded_by="admin_user", loaded_at="2000-01-01T00:00:00Z")
        pallet = Pallet.objects.get(pk=response.data["id"])
        self.assertEqual(pallet.loaded_by, self.users[Role.TECHNICIAN])
        self.assertGreater(pallet.loaded_at.year, 2000)


class UnloadTests(ApiTestCase):
    def test_unload_frees_the_location_and_keeps_the_record(self):
        pallet_id = self.load().data["id"]
        response = self.unload(pallet_id)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["unloaded_by"], "technician_user")
        self.assertIsNotNone(response.data["unloaded_at"])
        self.assertIsNone(self.cell("B2")["pallet"])
        self.assertEqual(Pallet.objects.count(), 1)

    def test_second_unload_is_409_and_changes_nothing(self):
        pallet_id = self.load().data["id"]
        first = self.unload(pallet_id).data["unloaded_at"]
        self.sign_in(Role.ADMIN)
        self.assertEqual(self.unload(pallet_id).status_code, 409)
        again = Pallet.objects.get()
        self.assertEqual(again.unloaded_by, self.users[Role.TECHNICIAN])
        self.assertEqual(again.unloaded_at, datetime.fromisoformat(first))

    def test_stale_unload_does_not_remove_the_new_pallet(self):
        old_id = self.load().data["id"]
        self.unload(old_id)
        new_id = self.load(pallet_number="PAL-2", barcode="BAR-0002").data["id"]
        self.assertEqual(self.unload(old_id).status_code, 409)
        self.assertEqual(self.cell("B2")["pallet"]["id"], new_id)

    def test_unknown_pallet_is_404(self):
        for pallet_id in (999999, 10**30):
            self.assertEqual(self.unload(pallet_id).status_code, 404, pallet_id)


class DashboardTests(ApiTestCase):
    NOW = datetime(2026, 11, 28, 0, 30, tzinfo=IST)  # still 27 November in UTC

    def stay(self, code, loaded, unloaded=None):
        return Pallet.objects.create(
            pallet_number=f"P-{code}",
            barcode=f"BC-{code}",
            item_name="Widgets",
            quantity=10,
            location=StorageLocation.objects.get(code=code),
            loaded_at=loaded,
            loaded_by=self.users[Role.TECHNICIAN],
            unloaded_at=unloaded,
            unloaded_by=self.users[Role.ADMIN] if unloaded else None,
        )

    def dashboard(self):
        self.sign_in(Role.AUDITOR)
        with mock.patch("django.utils.timezone.now", return_value=self.NOW):
            return self.client.get("/api/dashboard/").data

    def test_days_are_split_at_midnight_in_india(self):
        def ist(day, hour, minute=0):
            return datetime(2026, 11, day, hour, minute, tzinfo=IST)

        self.stay("B1", loaded=ist(27, 23, 50))
        self.stay("B2", loaded=ist(28, 0, 10))
        self.stay("B3", loaded=ist(26, 12), unloaded=ist(27, 23, 59))
        self.stay("B4", loaded=ist(26, 12), unloaded=ist(28, 0, 0))

        history = self.dashboard()["history"]

        self.assertEqual(
            [day["date"] for day in history],
            [f"2026-11-{day}" for day in range(22, 29)],
        )
        # 26th: B3, B4.  27th: B1, B4.  28th: B1, B2.
        self.assertEqual([day["occupied"] for day in history], [0, 0, 0, 0, 2, 2, 2])
        self.assertTrue(all(day["occupied"] + day["free"] == 24 for day in history))

    def test_current_counts_pallets_and_movements(self):
        earlier = datetime(2026, 11, 27, 9, 0, tzinfo=IST)
        later = datetime(2026, 11, 27, 18, 0, tzinfo=IST)
        self.stay("C1", loaded=earlier, unloaded=later)
        self.stay("B2", loaded=datetime(2026, 11, 27, 12, 0, tzinfo=IST))

        data = self.dashboard()

        self.assertEqual(
            data["current"], {"total": 24, "occupied": 1, "free": 23, "total_quantity": 10}
        )
        self.assertEqual(data["history"][-1]["occupied"], data["current"]["occupied"])
        self.assertEqual([pallet["location"] for pallet in data["pallets"]], ["B2"])
        self.assertEqual(
            [(m["type"], m["location"], m["by"]) for m in data["recent_movements"]],
            [
                ("unload", "C1", "admin_user"),
                ("load", "B2", "technician_user"),
                ("load", "C1", "technician_user"),
            ],
        )

    def test_empty_warehouse(self):
        data = self.dashboard()
        self.assertEqual(data["current"]["occupied"], 0)
        self.assertEqual(data["current"]["total_quantity"], 0)
        self.assertEqual(len(data["history"]), 7)
        self.assertEqual(data["recent_movements"], [])

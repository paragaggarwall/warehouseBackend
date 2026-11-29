from django.core.cache import cache
from rest_framework.test import APITestCase

from accounts.models import Role, User

PASSWORD = "test-only-password-1"
NEW_PASSWORD = "test-only-password-2"


class UserAdminTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.admin = User.objects.create_user("boss", password=PASSWORD, role=Role.ADMIN)
        self.tech = User.objects.create_user("tech", password=PASSWORD, role=Role.TECHNICIAN)
        self.client.force_authenticate(self.admin)

    def create(self, **overrides):
        body = {"username": "new.user", "password": PASSWORD, "role": "auditor"}
        return self.client.post("/api/users/", {**body, **overrides}, format="json")

    def action(self, user, name, body=None):
        return self.client.post(f"/api/users/{user.pk}/{name}/", body or {}, format="json")

    def change_role(self, user, role):
        return self.client.patch(f"/api/users/{user.pk}/", {"role": role}, format="json")

    def token_for(self, username, password=PASSWORD):
        """Log in through the real endpoint, using a separate client with no user."""
        response = self.client_class().post(
            "/api/auth/login/", {"username": username, "password": password}, format="json"
        )
        return response.data.get("token")

    def me_status(self, token):
        client = self.client_class()
        return client.get("/api/auth/me/", HTTP_AUTHORIZATION=f"Token {token}").status_code

    def test_only_admins_can_use_any_user_endpoint(self):
        for role in (Role.AUDITOR, Role.TECHNICIAN):
            self.client.force_authenticate(User.objects.create_user(f"x_{role}", role=role))
            responses = [
                self.client.get("/api/users/"),
                self.create(),
                self.change_role(self.tech, "auditor"),
                self.action(self.tech, "set-password", {"password": NEW_PASSWORD}),
                self.action(self.tech, "deactivate"),
            ]
            self.assertEqual([r.status_code for r in responses], [403] * 5, role)
        self.assertEqual(self.client_class().get("/api/users/").status_code, 401)
        self.assertFalse(User.objects.filter(username="new.user").exists())

    def test_list_never_exposes_passwords(self):
        users = self.client.get("/api/users/").data
        self.assertEqual([user["username"] for user in users], ["boss", "tech"])
        self.assertEqual(
            set(users[0]), {"id", "username", "role", "is_active", "date_joined"}
        )

    def test_created_user_can_log_in(self):
        response = self.create()
        self.assertEqual(response.status_code, 201)
        self.assertNotIn("password", response.data)
        self.assertIsNotNone(self.token_for("new.user"))

    def test_admins_cannot_be_created(self):
        response = self.create(role="admin")
        self.assertEqual(response.status_code, 400)
        self.assertIn("role", response.data)

    def test_invalid_input_is_reported_by_field(self):
        cases = {
            "username": ["", "ab", "has space", "x" * 151, "nâme"],
            "password": ["", "short", "x" * 129, "has a space inside", " padded-password-1 "],
            "role": ["", "owner"],
        }
        for field, values in cases.items():
            for value in values:
                with self.subTest(field=field, value=value):
                    response = self.create(**{field: value})
                    self.assertEqual(response.status_code, 400)
                    self.assertIn(field, response.data)
        self.assertEqual(User.objects.count(), 2)

    def test_username_is_unique_ignoring_case(self):
        response = self.create(username="TECH")
        self.assertEqual(response.status_code, 409)
        self.assertIn("username", response.data)

    def test_change_role(self):
        response = self.change_role(self.tech, "auditor")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["role"], "auditor")
        self.assertEqual(self.change_role(self.tech, "admin").status_code, 400)

    def test_set_password_ends_sessions_and_replaces_password(self):
        token = self.token_for("tech")
        response = self.action(self.tech, "set-password", {"password": NEW_PASSWORD})
        self.assertEqual(response.status_code, 204)
        self.assertEqual(self.me_status(token), 401)
        self.assertIsNone(self.token_for("tech"))
        self.assertIsNotNone(self.token_for("tech", NEW_PASSWORD))

    def test_set_password_applies_the_rules(self):
        response = self.action(self.tech, "set-password", {"password": "short"})
        self.assertEqual(response.status_code, 400)
        self.assertIn("password", response.data)

    def test_deactivate_removes_access_but_keeps_the_user(self):
        token = self.token_for("tech")
        response = self.action(self.tech, "deactivate")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data["is_active"])
        self.assertEqual(self.me_status(token), 401)
        self.assertIsNone(self.token_for("tech"))
        self.assertTrue(User.objects.filter(username="tech").exists())

    def test_removed_user_cannot_be_changed(self):
        self.action(self.tech, "deactivate")
        self.assertEqual(self.action(self.tech, "deactivate").status_code, 409)
        self.assertEqual(self.change_role(self.tech, "auditor").status_code, 409)
        response = self.action(self.tech, "set-password", {"password": NEW_PASSWORD})
        self.assertEqual(response.status_code, 409)

    def test_admin_accounts_are_protected_but_password_can_change(self):
        self.assertEqual(self.action(self.admin, "deactivate").status_code, 409)
        self.assertEqual(self.change_role(self.admin, "auditor").status_code, 409)
        response = self.action(self.admin, "set-password", {"password": NEW_PASSWORD})
        self.assertEqual(response.status_code, 204)

    def test_unknown_user_is_404(self):
        for user_id in (999999, 10**30):
            response = self.client.post(f"/api/users/{user_id}/deactivate/")
            self.assertEqual(response.status_code, 404, user_id)

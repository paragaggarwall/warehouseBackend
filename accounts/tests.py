from unittest import mock

from django.core.cache import cache
from rest_framework.test import APIRequestFactory, APITestCase, force_authenticate
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import Role, User
from accounts.permissions import CanOperateStock, CanViewDashboard, IsAdmin
from accounts.throttling import LoginRateThrottle

PASSWORD = "test-only-password-1"


class AuthTests(APITestCase):
    def setUp(self):
        cache.clear()  # login throttle counts live in the cache
        self.user = User.objects.create_user("tech", password=PASSWORD, role=Role.TECHNICIAN)

    def login(self, password=PASSWORD):
        return self.client.post(
            "/api/auth/login/", {"username": "tech", "password": password}, format="json"
        )

    def me(self, token):
        return self.client.get("/api/auth/me/", HTTP_AUTHORIZATION=f"Token {token}")

    def test_login_returns_token_expiry_and_user(self):
        response = self.login()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(set(response.data), {"token", "expiry", "user"})
        self.assertEqual(response.data["user"]["role"], "technician")
        self.assertEqual(self.me(response.data["token"]).data["username"], "tech")

    def test_wrong_password_is_rejected(self):
        response = self.login("not-the-password")
        self.assertEqual(response.status_code, 400)
        self.assertNotIn("token", response.data)

    def test_missing_or_invalid_token_is_401(self):
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 401)
        self.assertEqual(self.me("not-a-token").status_code, 401)

    def test_logout_ends_only_that_session(self):
        first = self.login().data["token"]
        second = self.login().data["token"]
        response = self.client.post("/api/auth/logout/", HTTP_AUTHORIZATION=f"Token {first}")
        self.assertEqual(response.status_code, 204)
        self.assertEqual(self.me(first).status_code, 401)
        self.assertEqual(self.me(second).status_code, 200)

    def test_deactivated_user_loses_access_immediately(self):
        token = self.login().data["token"]
        self.user.is_active = False
        self.user.save()
        self.assertEqual(self.me(token).status_code, 401)
        self.assertEqual(self.login().status_code, 400)

    def test_login_is_rate_limited(self):
        with mock.patch.dict(LoginRateThrottle.THROTTLE_RATES, {"login": "2/min"}):
            self.assertEqual(self.login("wrong").status_code, 400)
            self.assertEqual(self.login("wrong").status_code, 400)
            self.assertEqual(self.login().status_code, 429)


class PermissionTests(APITestCase):
    def status_for(self, permission, role):
        class ProtectedView(APIView):
            permission_classes = [permission]

            def get(self, request):
                return Response({})

        request = APIRequestFactory().get("/")
        force_authenticate(request, user=User(username=role, role=role))
        return ProtectedView.as_view()(request).status_code

    def test_role_matrix(self):
        allowed = {
            IsAdmin: {Role.ADMIN},
            CanViewDashboard: {Role.ADMIN, Role.AUDITOR},
            CanOperateStock: {Role.ADMIN, Role.TECHNICIAN},
        }
        for permission, roles in allowed.items():
            for role in Role:
                with self.subTest(permission=permission.__name__, role=role):
                    expected = 200 if role in roles else 403
                    self.assertEqual(self.status_for(permission, role), expected)

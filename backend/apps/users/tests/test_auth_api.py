from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from apps.users.models import User


class AuthApiTests(APITestCase):
    def setUp(self) -> None:
        self.password = "Str0ng-Passw0rd!"
        self.user = User.objects.create_user(
            email="owner@example.com", password=self.password, name="Business Owner"
        )

    def login(self, email: str | None = None, password: str | None = None):
        return self.client.post(
            reverse("users:login"),
            {"email": email or self.user.email, "password": password or self.password},
            format="json",
        )

    def test_login_returns_tokens_and_user(self) -> None:
        response = self.login()

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("access", response.data)
        self.assertIn("refresh", response.data)
        self.assertEqual(response.data["user"]["email"], self.user.email)
        self.assertEqual(response.data["user"]["role"], User.Role.STAFF)

    def test_login_with_wrong_password_uses_error_envelope(self) -> None:
        response = self.login(password="wrong")

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(response.data["error"]["code"], "no_active_account")
        self.assertIsNone(response.data["error"]["details"])

    def test_login_with_missing_fields_returns_validation_error(self) -> None:
        response = self.client.post(reverse("users:login"), {}, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"]["code"], "validation_error")
        self.assertIn("email", response.data["error"]["details"])
        self.assertIn("password", response.data["error"]["details"])

    def test_me_requires_authentication(self) -> None:
        response = self.client.get(reverse("users:me"))

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(response.data["error"]["code"], "not_authenticated")

    def test_me_returns_current_user(self) -> None:
        access = self.login().data["access"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")

        response = self.client.get(reverse("users:me"))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["id"], self.user.id)
        self.assertEqual(response.data["email"], self.user.email)

    def test_refresh_rotates_tokens(self) -> None:
        refresh = self.login().data["refresh"]

        response = self.client.post(reverse("users:refresh"), {"refresh": refresh}, format="json")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("access", response.data)
        self.assertNotEqual(response.data["refresh"], refresh)

    def test_logout_blacklists_refresh_token(self) -> None:
        tokens = self.login().data
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")

        response = self.client.post(
            reverse("users:logout"), {"refresh": tokens["refresh"]}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)

        reuse = self.client.post(
            reverse("users:refresh"), {"refresh": tokens["refresh"]}, format="json"
        )
        self.assertEqual(reuse.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(reuse.data["error"]["code"], "token_not_valid")

    def test_invalid_access_token_uses_error_envelope(self) -> None:
        self.client.credentials(HTTP_AUTHORIZATION="Bearer not-a-token")

        response = self.client.get(reverse("users:me"))

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(response.data["error"]["code"], "token_not_valid")


class HealthCheckTests(APITestCase):
    def test_health_is_public(self) -> None:
        response = self.client.get(reverse("common:health"))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], "ok")

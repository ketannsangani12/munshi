from unittest.mock import patch

from django.db import IntegrityError, transaction
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from apps.companies.models import Company
from apps.job_work.models import Machine
from apps.users.models import User


class MachineApiTests(APITestCase):
    @classmethod
    def setUpTestData(cls) -> None:
        cls.company = Company.objects.create(name="Embroidery Company")
        cls.other_company = Company.objects.create(name="Other Company")
        cls.user = User.objects.create_user(
            email="operator@example.com", name="Operator", company=cls.company
        )
        cls.other_user = User.objects.create_user(
            email="other@example.com", name="Other Operator", company=cls.other_company
        )
        cls.unassigned_user = User.objects.create_superuser(
            email="unassigned@example.com", name="Unassigned", password="example-password"
        )
        cls.machine = Machine.objects.create(
            company=cls.company, machine_number="M-01", machine_name="Embroidery Head"
        )
        cls.inactive = Machine.objects.create(
            company=cls.company, machine_number="M-02", machine_name="Spare", is_active=False
        )
        cls.other_machine = Machine.objects.create(
            company=cls.other_company, machine_number="OTHER-01", machine_name="Private Machine"
        )

    def setUp(self) -> None:
        self.client.force_authenticate(self.user)
        self.list_url = reverse("job_work:machine-list")
        self.options_url = reverse("job_work:machine-options")

    def detail_url(self, machine: Machine) -> str:
        return reverse("job_work:machine-detail", args=[machine.pk])

    def assert_number_error(self, response) -> None:
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("machine_number", response.data["error"]["details"])

    def test_create_assigns_company_and_creator_and_trims_input(self) -> None:
        response = self.client.post(
            self.list_url,
            {
                "machine_number": "  01\t",
                "machine_name": "  Main machine  ",
                "notes": "  Installed last year  ",
                "company": self.other_company.pk,
                "company_id": self.other_company.pk,
                "created_by": self.other_user.pk,
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["machine_number"], "01")
        self.assertEqual(response.data["machine_name"], "Main machine")
        self.assertEqual(response.data["notes"], "Installed last year")
        self.assertTrue(response.data["is_active"])
        self.assertTrue(response.data["created_at"])
        self.assertTrue(response.data["updated_at"])
        machine = Machine.objects.get(pk=response.data["id"])
        self.assertEqual(machine.company_id, self.company.pk)
        self.assertEqual(machine.created_by_id, self.user.pk)
        self.assertEqual(machine.machine_number, "01")

    def test_machine_number_is_required_and_cannot_be_only_whitespace(self) -> None:
        for payload in ({}, {"machine_number": ""}, {"machine_number": "  \t\n  "}):
            with self.subTest(payload=payload):
                self.assert_number_error(self.client.post(self.list_url, payload, format="json"))

    def test_machine_number_and_name_have_maximum_lengths(self) -> None:
        response = self.client.post(
            self.list_url, {"machine_number": "A" * 51, "machine_name": "A" * 151}, format="json"
        )
        self.assert_number_error(response)
        self.assertIn("machine_name", response.data["error"]["details"])

    def test_machine_name_and_notes_are_optional(self) -> None:
        response = self.client.post(
            self.list_url, {"machine_number": "0002", "is_active": False}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["machine_name"], "")
        self.assertEqual(response.data["notes"], "")
        self.assertFalse(response.data["is_active"])

    def test_duplicate_number_is_rejected_even_if_inactive_or_case_differs(self) -> None:
        for number in ("M-01", "m-01", " m-02 "):
            with self.subTest(number=number):
                self.assert_number_error(
                    self.client.post(self.list_url, {"machine_number": number}, format="json")
                )

    def test_database_enforces_case_insensitive_uniqueness_and_valid_number(self) -> None:
        for number in ("m-01", "", " \t ", " TRIM ", "\tTRIM", "TRIM\t"):
            with (
                self.subTest(number=number),
                self.assertRaises(IntegrityError),
                transaction.atomic(),
            ):
                Machine.objects.bulk_create([Machine(company=self.company, machine_number=number)])

    def test_database_conflict_after_api_validation_returns_a_field_error(self) -> None:
        with patch(
            "apps.job_work.serializers.MachineSerializer.validate_machine_number",
            return_value="m-01",
        ):
            self.assert_number_error(
                self.client.post(self.list_url, {"machine_number": "m-01"}, format="json")
            )

    def test_same_machine_number_is_allowed_in_other_company(self) -> None:
        self.client.force_authenticate(self.other_user)
        response = self.client.post(self.list_url, {"machine_number": "m-01"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(
            Machine.objects.filter(company=self.other_company, machine_number="m-01").exists()
        )

    def test_machine_can_be_updated_without_overwriting_company_or_audit(self) -> None:
        response = self.client.patch(
            self.detail_url(self.machine),
            {
                "machine_number": " m-01 ",
                "machine_name": "Renamed",
                "notes": "New notes",
                "company_id": self.other_company.pk,
                "created_by": self.other_user.pk,
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.machine.refresh_from_db()
        self.assertEqual(self.machine.machine_number, "m-01")
        self.assertEqual(self.machine.machine_name, "Renamed")
        self.assertEqual(self.machine.notes, "New notes")
        self.assertEqual(self.machine.company_id, self.company.pk)
        self.assertIsNone(self.machine.created_by_id)

    def test_full_update_and_duplicate_update_validation(self) -> None:
        url = self.detail_url(self.machine)
        self.assert_number_error(self.client.patch(url, {"machine_number": "m-02"}, format="json"))
        self.assert_number_error(self.client.put(url, {"notes": "Missing number"}, format="json"))
        response = self.client.put(url, {"machine_number": "EMB-001"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["machine_number"], "EMB-001")

    def test_deactivation_and_reactivation_preserve_detail(self) -> None:
        url = self.detail_url(self.machine)
        for is_active in (False, True):
            with self.subTest(is_active=is_active):
                response = self.client.patch(url, {"is_active": is_active}, format="json")
                self.assertEqual(response.status_code, status.HTTP_200_OK)
                detail = self.client.get(url)
                self.assertEqual(detail.status_code, status.HTTP_200_OK)
                self.assertEqual(detail.data["is_active"], is_active)
                self.assertEqual(detail.data["machine_number"], self.machine.machine_number)

    def test_search_matches_number_and_name_within_company(self) -> None:
        for search, expected in (
            ("m-01", [self.machine.pk]),
            ("head", [self.machine.pk]),
            ("Private", []),
        ):
            with self.subTest(search=search):
                response = self.client.get(self.list_url, {"search": search})
                self.assertEqual(response.status_code, status.HTTP_200_OK)
                self.assertEqual([row["id"] for row in response.data["results"]], expected)

    def test_status_filters(self) -> None:
        for active, machine in (("true", self.machine), ("false", self.inactive)):
            with self.subTest(active=active):
                response = self.client.get(self.list_url, {"is_active": active})
                self.assertEqual([row["id"] for row in response.data["results"]], [machine.pk])

    def test_list_is_paginated_and_ordered(self) -> None:
        first = self.client.get(self.list_url, {"page_size": 1})
        self.assertEqual(first.data["count"], 2)
        self.assertEqual(first.data["results"][0]["id"], self.machine.pk)
        self.assertIsNotNone(first.data["next"])
        second = self.client.get(self.list_url, {"page_size": 1, "page": 2})
        self.assertEqual(second.data["results"][0]["id"], self.inactive.pk)
        reversed_page = self.client.get(
            self.list_url, {"ordering": "-machine_number", "page_size": 1}
        )
        self.assertEqual(reversed_page.data["results"][0]["id"], self.inactive.pk)

    def test_options_include_only_active_machines_in_company(self) -> None:
        response = self.client.get(
            self.options_url, {"company_id": self.other_company.pk, "is_active": "false"}
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response.data,
            [{"id": self.machine.pk, "machine_number": "M-01", "machine_name": "Embroidery Head"}],
        )

    def test_endpoints_require_authentication_and_company_membership(self) -> None:
        for user, expected in (
            (None, status.HTTP_401_UNAUTHORIZED),
            (self.unassigned_user, status.HTTP_403_FORBIDDEN),
        ):
            with self.subTest(user=user):
                self.client.force_authenticate(user)
                url = self.detail_url(self.machine)
                self.assertEqual(self.client.get(self.list_url).status_code, expected)
                self.assertEqual(self.client.get(self.options_url).status_code, expected)
                self.assertEqual(self.client.get(url).status_code, expected)
                self.assertEqual(self.client.post(self.list_url, {}).status_code, expected)
                self.assertEqual(self.client.patch(url, {"is_active": False}).status_code, expected)

    def test_cross_company_detail_and_updates_return_not_found(self) -> None:
        url = self.detail_url(self.other_machine)
        self.assertEqual(self.client.get(url).status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(
            self.client.put(url, {"machine_number": "TEST"}).status_code, status.HTTP_404_NOT_FOUND
        )
        self.assertEqual(
            self.client.patch(url, {"is_active": False}).status_code, status.HTTP_404_NOT_FOUND
        )
        self.other_machine.refresh_from_db()
        self.assertTrue(self.other_machine.is_active)
        self.assertEqual(self.other_machine.machine_number, "OTHER-01")

    def test_machines_cannot_be_deleted_through_api(self) -> None:
        response = self.client.delete(self.detail_url(self.machine))
        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)
        self.assertTrue(Machine.objects.filter(pk=self.machine.pk).exists())

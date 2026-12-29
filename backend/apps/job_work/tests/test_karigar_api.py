from django.urls import reverse
from rest_framework.test import APITestCase

from apps.companies.models import Company
from apps.job_work.models import Karigar
from apps.users.models import User


class KarigarApiTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.company = Company.objects.create(name="Embroidery Unit")
        cls.other_company = Company.objects.create(name="Other Unit")
        cls.user = User.objects.create_user(
            email="karigar-operator@example.com", name="Operator", company=cls.company
        )
        cls.unassigned = User.objects.create_user(email="unassigned@example.com", name="Unassigned")
        cls.ramesh = Karigar.objects.create(
            company=cls.company, name="Ramesh", mobile_number="+91 98765-43210"
        )
        cls.mahesh = Karigar.objects.create(company=cls.company, name="Mahesh", is_active=False)
        cls.external = Karigar.objects.create(
            company=cls.other_company, name="Private Karigar", mobile_number="9123456789"
        )

    def setUp(self):
        self.client.force_authenticate(self.user)
        self.list_url = reverse("job_work:karigar-list")
        self.options_url = reverse("job_work:karigar-options")

    def detail(self, karigar):
        return reverse("job_work:karigar-detail", args=[karigar.pk])

    def test_create_assigns_current_company_and_creator_and_trims_values(self):
        response = self.client.post(
            self.list_url,
            {
                "name": "  Suresh  ",
                "mobile_number": "  +91 (99887) 76655  ",
                "notes": "  Embroidery work  ",
                "company": self.other_company.pk,
                "company_id": self.other_company.pk,
                "created_by": self.unassigned.pk,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        data = response.data
        self.assertEqual(data["name"], "Suresh")
        self.assertEqual(data["mobile_number"], "+91 (99887) 76655")
        self.assertEqual(data["notes"], "Embroidery work")
        self.assertTrue(data["is_active"])
        self.assertTrue(data["created_at"])
        self.assertTrue(data["updated_at"])
        saved = Karigar.objects.get(pk=data["id"])
        self.assertEqual(saved.company, self.company)
        self.assertEqual(saved.created_by, self.user)

    def test_name_is_required_and_whitespace_is_rejected(self):
        for payload in ({}, {"name": ""}, {"name": " \t\n "}, {"name": "a" * 151}):
            with self.subTest(payload=payload):
                response = self.client.post(self.list_url, payload, format="json")
                self.assertEqual(response.status_code, 400)
                self.assertIn("name", response.data["error"]["details"])

    def test_mobile_and_notes_are_optional(self):
        response = self.client.post(self.list_url, {"name": "Suresh"}, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["mobile_number"], "")
        self.assertEqual(response.data["notes"], "")

    def test_mobile_validation_preserves_local_and_international_strings(self):
        for number in ("09876543210", "+919876543210", "+44 7700-900123"):
            with self.subTest(number=number):
                response = self.client.post(
                    self.list_url, {"name": "Suresh", "mobile_number": number}, format="json"
                )
                self.assertEqual(response.status_code, 201)
                self.assertEqual(response.data["mobile_number"], number)
        for number in ("phone", "------", "12345", "987+6543210", "1" * 21):
            with self.subTest(number=number):
                response = self.client.post(
                    self.list_url, {"name": "Suresh", "mobile_number": number}, format="json"
                )
                self.assertEqual(response.status_code, 400)
                self.assertIn("mobile_number", response.data["error"]["details"])

    def test_duplicate_names_and_mobile_numbers_are_allowed(self):
        response = self.client.post(
            self.list_url,
            {"name": self.ramesh.name, "mobile_number": self.ramesh.mobile_number},
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        self.assertNotEqual(response.data["id"], self.ramesh.pk)
        options = self.client.get(self.options_url)
        self.assertEqual(
            options.data,
            [
                {"id": self.ramesh.pk, "name": self.ramesh.name},
                {"id": response.data["id"], "name": self.ramesh.name},
            ],
        )

    def test_view_and_edit_use_the_same_validation(self):
        url = self.detail(self.ramesh)
        detail = self.client.get(url)
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.data["id"], self.ramesh.pk)

        invalid = self.client.patch(url, {"mobile_number": "letters"}, format="json")
        self.assertEqual(invalid.status_code, 400)
        result = self.client.put(
            url,
            {
                "name": "  Ramesh Kumar  ",
                "mobile_number": "09876543210",
                "notes": "New notes",
                "company_id": self.other_company.pk,
                "created_by": self.unassigned.pk,
            },
            format="json",
        )
        self.assertEqual(result.status_code, 200)
        self.ramesh.refresh_from_db()
        self.assertEqual(self.ramesh.name, "Ramesh Kumar")
        self.assertEqual(self.ramesh.mobile_number, "09876543210")
        self.assertEqual(self.ramesh.notes, "New notes")
        self.assertEqual(self.ramesh.company, self.company)
        self.assertIsNone(self.ramesh.created_by)

    def test_activate_deactivate_and_resolve_inactive_detail(self):
        url = self.detail(self.ramesh)
        for is_active in (False, True):
            with self.subTest(is_active=is_active):
                response = self.client.patch(url, {"is_active": is_active}, format="json")
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.data["is_active"], is_active)
                detail = self.client.get(url)
                self.assertEqual(detail.status_code, 200)
                self.assertEqual(detail.data["is_active"], is_active)
                self.assertEqual(bool(self.client.get(self.options_url).data), is_active)

    def test_search_by_name_or_mobile_with_status_filter(self):
        for search in ("ramesh", "9876543210", "98765-43210"):
            with self.subTest(search=search):
                active = self.client.get(self.list_url, {"search": search, "is_active": True})
                self.assertEqual(active.status_code, 200)
                self.assertEqual(
                    [record["id"] for record in active.data["results"]], [self.ramesh.pk]
                )
                inactive = self.client.get(self.list_url, {"search": search, "is_active": False})
                self.assertEqual(inactive.data["results"], [])

    def test_status_filters_and_company_scope(self):
        for is_active, record in ((True, self.ramesh), (False, self.mahesh)):
            response = self.client.get(
                self.list_url, {"is_active": is_active, "company_id": self.other_company.pk}
            )
            self.assertEqual([item["id"] for item in response.data["results"]], [record.pk])
        response = self.client.get(self.list_url)
        self.assertEqual(response.data["count"], 2)
        self.assertNotIn(self.external.pk, [item["id"] for item in response.data["results"]])
        private = self.client.get(self.list_url, {"search": self.external.mobile_number})
        self.assertEqual(private.data["count"], 0)

    def test_pagination_and_default_and_explicit_ordering(self):
        duplicate = Karigar.objects.create(company=self.company, name=self.ramesh.name)
        for page, record in enumerate((self.mahesh, self.ramesh, duplicate), 1):
            response = self.client.get(self.list_url, {"page_size": 1, "page": page})
            self.assertEqual(response.data["count"], 3)
            self.assertEqual(response.data["results"][0]["id"], record.pk)
        reverse_name = self.client.get(self.list_url, {"ordering": "-name"})
        self.assertEqual(
            [record["id"] for record in reverse_name.data["results"]],
            [self.ramesh.pk, duplicate.pk, self.mahesh.pk],
        )

    def test_options_exclude_inactive_and_other_companies_and_only_include_id_and_name(self):
        response = self.client.get(
            self.options_url, {"company_id": self.other_company.pk, "is_active": False}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, [{"id": self.ramesh.pk, "name": self.ramesh.name}])

    def test_authentication_and_company_membership_required(self):
        for user, status_code in ((None, 401), (self.unassigned, 403)):
            with self.subTest(user=user):
                self.client.force_authenticate(user)
                url = self.detail(self.ramesh)
                self.assertEqual(self.client.get(self.list_url).status_code, status_code)
                self.assertEqual(self.client.get(self.options_url).status_code, status_code)
                self.assertEqual(self.client.post(self.list_url, {}).status_code, status_code)
                self.assertEqual(self.client.get(url).status_code, status_code)
                self.assertEqual(
                    self.client.patch(url, {"is_active": False}).status_code, status_code
                )

    def test_cross_company_detail_and_modifications_return_not_found(self):
        url = self.detail(self.external)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.put(url, {"name": "Edited"}).status_code, 404)
        self.assertEqual(self.client.patch(url, {"name": "Edited"}).status_code, 404)
        self.assertEqual(self.client.patch(url, {"is_active": False}).status_code, 404)
        self.external.refresh_from_db()
        self.assertEqual(self.external.name, "Private Karigar")
        self.assertTrue(self.external.is_active)

    def test_permanent_delete_is_unavailable(self):
        self.assertEqual(self.client.delete(self.detail(self.ramesh)).status_code, 405)
        self.assertTrue(Karigar.objects.filter(pk=self.ramesh.pk).exists())

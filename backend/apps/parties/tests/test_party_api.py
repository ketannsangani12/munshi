from decimal import Decimal

from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from apps.companies.models import Company
from apps.parties.models import Party
from apps.settings.models import PaymentTerm
from apps.users.models import User


class PartyApiTestCase(APITestCase):
    """Shared fixtures: two companies, a user in each, and a party in each."""

    def setUp(self) -> None:
        self.company = Company.objects.create(name="Munshi Test Co")
        self.other_company = Company.objects.create(name="Another Co")

        self.user = User.objects.create_user(
            email="owner@example.com",
            password="Str0ng-Passw0rd!",
            name="Business Owner",
            company=self.company,
        )
        self.other_user = User.objects.create_user(
            email="other@example.com",
            password="Str0ng-Passw0rd!",
            name="Other Owner",
            company=self.other_company,
        )

        self.party = Party.objects.create(
            company=self.company,
            name="ABC Sarees",
            party_type=Party.PartyType.CUSTOMER,
            phone="9876543210",
            opening_balance=Decimal("50000.00"),
            opening_balance_type=Party.OpeningBalanceType.RECEIVABLE,
        )
        self.other_party = Party.objects.create(
            company=self.other_company,
            name="Someone Else's Party",
            party_type=Party.PartyType.SUPPLIER,
        )

        # Company.save() seeds the standard 1/30/60/90-day terms (30 = default)
        # for every new company — see apps.settings.signals.
        self.default_term = PaymentTerm.objects.get(company=self.company, is_default=True)
        self.sixty_day_term = PaymentTerm.objects.get(company=self.company, days=60)
        self.other_company_term = PaymentTerm.objects.get(
            company=self.other_company, is_default=True
        )

        self.client.force_authenticate(user=self.user)

    def list_url(self) -> str:
        return reverse("parties:party-list")

    def detail_url(self, pk: int) -> str:
        return reverse("parties:party-detail", args=[pk])

    def ledger_url(self, pk: int) -> str:
        return reverse("parties:party-ledger", args=[pk])

    def valid_payload(self, **overrides) -> dict:
        payload = {
            "name": "XYZ Textiles",
            "party_type": Party.PartyType.SUPPLIER,
            "contact_person": "Ramesh Patel",
            "phone": "9998887777",
            "email": "xyz@example.com",
            "opening_balance": "30000.00",
            "opening_balance_type": Party.OpeningBalanceType.PAYABLE,
            "credit_limit": "10000.00",
            "is_active": True,
        }
        payload.update(overrides)
        return payload


class PartyAuthenticationTests(PartyApiTestCase):
    def test_list_requires_authentication(self) -> None:
        self.client.force_authenticate(user=None)

        response = self.client.get(self.list_url())

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(response.data["error"]["code"], "not_authenticated")

    def test_create_requires_authentication(self) -> None:
        self.client.force_authenticate(user=None)

        response = self.client.post(self.list_url(), self.valid_payload(), format="json")

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_user_without_company_is_forbidden(self) -> None:
        companyless_user = User.objects.create_user(
            email="no-company@example.com", password="Str0ng-Passw0rd!", name="No Company"
        )
        self.client.force_authenticate(user=companyless_user)

        response = self.client.get(self.list_url())

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)


class PartyCreationTests(PartyApiTestCase):
    def test_create_party_succeeds(self) -> None:
        response = self.client.post(self.list_url(), self.valid_payload(), format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["name"], "XYZ Textiles")
        self.assertEqual(response.data["opening_balance"], "30000.00")
        self.assertIn("id", response.data)
        self.assertIn("created_at", response.data)

    def test_created_party_is_scoped_to_current_user_company(self) -> None:
        response = self.client.post(self.list_url(), self.valid_payload(), format="json")

        party = Party.objects.get(id=response.data["id"])
        self.assertEqual(party.company_id, self.company.id)

    def test_company_supplied_by_client_is_ignored(self) -> None:
        """The client can never set which company a party belongs to."""
        payload = self.valid_payload()
        payload["company"] = self.other_company.id

        response = self.client.post(self.list_url(), payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        party = Party.objects.get(id=response.data["id"])
        self.assertEqual(party.company_id, self.company.id)

    def test_name_is_required(self) -> None:
        response = self.client.post(self.list_url(), self.valid_payload(name=""), format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"]["code"], "validation_error")
        self.assertIn("name", response.data["error"]["details"])

    def test_party_type_is_required(self) -> None:
        payload = self.valid_payload()
        del payload["party_type"]

        response = self.client.post(self.list_url(), payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("party_type", response.data["error"]["details"])

    def test_gstin_and_pan_are_optional(self) -> None:
        response = self.client.post(self.list_url(), self.valid_payload(), format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["gstin"], "")
        self.assertEqual(response.data["pan"], "")

    def test_invalid_gstin_format_is_rejected(self) -> None:
        response = self.client.post(
            self.list_url(), self.valid_payload(gstin="not-a-gstin"), format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("gstin", response.data["error"]["details"])

    def test_valid_gstin_is_accepted(self) -> None:
        response = self.client.post(
            self.list_url(), self.valid_payload(gstin="27AAPFU0939F1ZV"), format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["gstin"], "27AAPFU0939F1ZV")

    def test_invalid_pan_format_is_rejected(self) -> None:
        response = self.client.post(
            self.list_url(), self.valid_payload(pan="invalid"), format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("pan", response.data["error"]["details"])

    def test_invalid_email_is_rejected(self) -> None:
        response = self.client.post(
            self.list_url(), self.valid_payload(email="not-an-email"), format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("email", response.data["error"]["details"])

    def test_negative_opening_balance_is_rejected(self) -> None:
        response = self.client.post(
            self.list_url(), self.valid_payload(opening_balance="-100.00"), format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("opening_balance", response.data["error"]["details"])

    def test_negative_credit_limit_is_rejected(self) -> None:
        response = self.client.post(
            self.list_url(), self.valid_payload(credit_limit="-1"), format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("credit_limit", response.data["error"]["details"])

    def test_party_specific_payment_term_is_accepted(self) -> None:
        response = self.client.post(
            self.list_url(),
            self.valid_payload(payment_term=self.sixty_day_term.id),
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["payment_term"], self.sixty_day_term.id)
        self.assertEqual(response.data["payment_term_days"], 60)
        self.assertFalse(response.data["uses_company_default"])
        self.assertEqual(response.data["resolved_payment_term_id"], self.sixty_day_term.id)

    def test_party_without_payment_term_resolves_company_default(self) -> None:
        response = self.client.post(self.list_url(), self.valid_payload(), format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertIsNone(response.data["payment_term"])
        self.assertEqual(response.data["payment_term_days"], self.default_term.days)
        self.assertEqual(response.data["resolved_payment_term_id"], self.default_term.id)
        self.assertTrue(response.data["uses_company_default"])

    def test_another_companys_payment_term_is_rejected(self) -> None:
        """A term id belonging to a different company must never be assignable (IDOR guard)."""
        response = self.client.post(
            self.list_url(),
            self.valid_payload(payment_term=self.other_company_term.id),
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("payment_term", response.data["error"]["details"])

    def test_inactive_payment_term_cannot_be_assigned_to_a_new_party(self) -> None:
        self.sixty_day_term.is_active = False
        self.sixty_day_term.save(update_fields=["is_active"])

        response = self.client.post(
            self.list_url(),
            self.valid_payload(payment_term=self.sixty_day_term.id),
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("payment_term", response.data["error"]["details"])

    def test_invalid_billing_pincode_is_rejected(self) -> None:
        response = self.client.post(
            self.list_url(), self.valid_payload(billing_pincode="123"), format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("billing_pincode", response.data["error"]["details"])

    def test_invalid_shipping_pincode_is_rejected(self) -> None:
        response = self.client.post(
            self.list_url(), self.valid_payload(shipping_pincode="123"), format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("shipping_pincode", response.data["error"]["details"])

    def test_non_indian_pincode_format_is_not_enforced(self) -> None:
        response = self.client.post(
            self.list_url(),
            self.valid_payload(billing_country="United Kingdom", billing_pincode="SW1A 1AA"),
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["billing_pincode"], "SW1A 1AA")

    def test_opening_balance_receivable_meaning(self) -> None:
        """ABC Sarees owes the business ₹50,000 (RECEIVABLE)."""
        self.assertEqual(self.party.opening_balance, Decimal("50000.00"))
        self.assertEqual(self.party.opening_balance_type, Party.OpeningBalanceType.RECEIVABLE)

    def test_opening_balance_payable_meaning(self) -> None:
        """The business owes a supplier (PAYABLE)."""
        response = self.client.post(
            self.list_url(),
            self.valid_payload(opening_balance="30000.00", opening_balance_type="PAYABLE"),
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        party = Party.objects.get(id=response.data["id"])
        self.assertEqual(party.opening_balance, Decimal("30000.00"))
        self.assertEqual(party.opening_balance_type, Party.OpeningBalanceType.PAYABLE)


class PartyRetrievalTests(PartyApiTestCase):
    def test_retrieve_own_party_succeeds(self) -> None:
        response = self.client.get(self.detail_url(self.party.id))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["id"], self.party.id)
        self.assertEqual(response.data["name"], "ABC Sarees")

    def test_cannot_retrieve_another_companys_party(self) -> None:
        """Cross-company access must 404, not leak the party's existence."""
        response = self.client.get(self.detail_url(self.other_party.id))

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_list_only_returns_own_company_parties(self) -> None:
        response = self.client.get(self.list_url())

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        returned_ids = {row["id"] for row in response.data["results"]}
        self.assertIn(self.party.id, returned_ids)
        self.assertNotIn(self.other_party.id, returned_ids)

    def test_list_response_is_paginated(self) -> None:
        response = self.client.get(self.list_url())

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        for key in ("count", "next", "previous", "results"):
            self.assertIn(key, response.data)


class PartyUpdateTests(PartyApiTestCase):
    def test_partial_update_succeeds(self) -> None:
        response = self.client.patch(
            self.detail_url(self.party.id), {"contact_person": "New Contact"}, format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["contact_person"], "New Contact")
        self.party.refresh_from_db()
        self.assertEqual(self.party.contact_person, "New Contact")

    def test_full_update_succeeds(self) -> None:
        payload = self.valid_payload(name="ABC Sarees Updated")

        response = self.client.put(self.detail_url(self.party.id), payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["name"], "ABC Sarees Updated")

    def test_cannot_update_another_companys_party(self) -> None:
        response = self.client.patch(
            self.detail_url(self.other_party.id), {"name": "Hijacked"}, format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.other_party.refresh_from_db()
        self.assertEqual(self.other_party.name, "Someone Else's Party")

    def test_id_and_timestamps_are_read_only(self) -> None:
        original_id = self.party.id
        response = self.client.patch(
            self.detail_url(self.party.id),
            {"id": 99999, "created_at": "2000-01-01T00:00:00Z"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["id"], original_id)

    def test_deactivate_party(self) -> None:
        response = self.client.patch(
            self.detail_url(self.party.id), {"is_active": False}, format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(response.data["is_active"])
        self.party.refresh_from_db()
        self.assertFalse(self.party.is_active)

    def test_reactivate_party(self) -> None:
        self.party.is_active = False
        self.party.save(update_fields=["is_active"])

        response = self.client.patch(
            self.detail_url(self.party.id), {"is_active": True}, format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data["is_active"])

    def test_resave_succeeds_after_assigned_payment_term_goes_inactive(self) -> None:
        """
        Deactivating a term a party already points at must never break that
        party's ability to save unrelated field changes (the queryset scoping
        unions in the instance's own already-assigned term, active or not).
        """
        self.party.payment_term = self.sixty_day_term
        self.party.save(update_fields=["payment_term"])
        self.sixty_day_term.is_active = False
        self.sixty_day_term.save(update_fields=["is_active"])

        response = self.client.patch(
            self.detail_url(self.party.id), {"contact_person": "Still Works"}, format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["contact_person"], "Still Works")
        self.assertEqual(response.data["payment_term"], self.sixty_day_term.id)


class PartyDeletionTests(PartyApiTestCase):
    def test_delete_party_without_transactions_succeeds(self) -> None:
        response = self.client.delete(self.detail_url(self.party.id))

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Party.objects.filter(id=self.party.id).exists())

    def test_cannot_delete_another_companys_party(self) -> None:
        response = self.client.delete(self.detail_url(self.other_party.id))

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertTrue(Party.objects.filter(id=self.other_party.id).exists())


class PartyFilteringTests(PartyApiTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.supplier = Party.objects.create(
            company=self.company, name="XYZ Textiles", party_type=Party.PartyType.SUPPLIER
        )
        self.both = Party.objects.create(
            company=self.company, name="PQR Traders", party_type=Party.PartyType.BOTH
        )
        self.inactive = Party.objects.create(
            company=self.company,
            name="Old Contact",
            party_type=Party.PartyType.CUSTOMER,
            is_active=False,
        )

    def test_filter_by_party_type(self) -> None:
        response = self.client.get(self.list_url(), {"party_type": "SUPPLIER"})

        names = {row["name"] for row in response.data["results"]}
        self.assertEqual(names, {"XYZ Textiles"})

    def test_filter_by_party_type_accepts_comma_separated_values(self) -> None:
        response = self.client.get(self.list_url(), {"party_type": "SUPPLIER,BOTH"})

        names = {row["name"] for row in response.data["results"]}
        self.assertEqual(names, {"XYZ Textiles", "PQR Traders"})

    def test_filter_by_active_status(self) -> None:
        response = self.client.get(self.list_url(), {"is_active": "false"})

        names = {row["name"] for row in response.data["results"]}
        self.assertEqual(names, {"Old Contact"})

    def test_no_filter_returns_active_and_inactive(self) -> None:
        response = self.client.get(self.list_url())

        names = {row["name"] for row in response.data["results"]}
        self.assertIn("Old Contact", names)
        self.assertIn("ABC Sarees", names)

    def test_search_by_name(self) -> None:
        response = self.client.get(self.list_url(), {"search": "ABC"})

        names = {row["name"] for row in response.data["results"]}
        self.assertEqual(names, {"ABC Sarees"})

    def test_search_by_phone(self) -> None:
        response = self.client.get(self.list_url(), {"search": "9876543210"})

        names = {row["name"] for row in response.data["results"]}
        self.assertEqual(names, {"ABC Sarees"})

    def test_search_with_no_matches_returns_empty_results(self) -> None:
        response = self.client.get(self.list_url(), {"search": "no-such-party"})

        self.assertEqual(response.data["results"], [])
        self.assertEqual(response.data["count"], 0)

    def test_ordering_by_name_descending(self) -> None:
        response = self.client.get(self.list_url(), {"ordering": "-name"})

        names = [row["name"] for row in response.data["results"]]
        self.assertEqual(names, sorted(names, reverse=True))


class PartyLedgerTests(PartyApiTestCase):
    """
    Smoke tests for the ledger list/summary endpoints against a party with
    no real transactions yet — full ledger-content coverage (Sales
    Invoice/Payment In/Credit Note/Purchase Bill/Payment Out/Debit Note,
    date ranges, pagination, BOTH parties, company isolation) lives in
    test_party_ledger_services.py / test_party_ledger_api.py.
    """

    def ledger_summary_url(self, pk: int) -> str:
        return reverse("parties:party-ledger-summary", args=[pk])

    def test_ledger_list_returns_opening_balance_entry_for_empty_history(self) -> None:
        response = self.client.get(self.ledger_url(self.party.id))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)
        opening = response.data["results"][0]
        self.assertEqual(opening["entry_type"], "OPENING_BALANCE")
        self.assertEqual(opening["balance"], str(self.party.opening_balance))

    def test_ledger_summary_matches_opening_balance_for_empty_history(self) -> None:
        response = self.client.get(self.ledger_summary_url(self.party.id))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["opening_balance"], str(self.party.opening_balance))
        self.assertEqual(response.data["closing_balance"], str(self.party.opening_balance))
        self.assertEqual(response.data["opening_balance_label"], "Receivable")

    def test_ledger_for_another_companys_party_404s(self) -> None:
        response = self.client.get(self.ledger_url(self.other_party.id))

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_ledger_summary_for_another_companys_party_404s(self) -> None:
        response = self.client.get(self.ledger_summary_url(self.other_party.id))

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

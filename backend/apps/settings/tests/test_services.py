from datetime import date

from django.core.management import call_command
from django.test import TestCase

from apps.companies.models import Company
from apps.parties.models import Party
from apps.settings.models import PaymentTerm
from apps.settings.services import (
    DEFAULT_TERMS,
    PaymentTermValidationError,
    calculate_due_date,
    deactivate_payment_term,
    delete_payment_term,
    ensure_default_payment_terms,
    get_company_default_payment_term,
    payment_term_in_use,
    resolve_payment_term,
    set_default_payment_term,
)


class CompanySignalTests(TestCase):
    """A newly created Company should be seeded with the standard terms automatically."""

    def test_creating_a_company_seeds_default_terms(self) -> None:
        company = Company.objects.create(name="Fresh Co")

        names = set(PaymentTerm.objects.filter(company=company).values_list("name", flat=True))
        self.assertEqual(names, {entry[0] for entry in DEFAULT_TERMS})

    def test_exactly_one_default_term_is_seeded(self) -> None:
        company = Company.objects.create(name="Fresh Co")

        self.assertEqual(PaymentTerm.objects.filter(company=company, is_default=True).count(), 1)
        self.assertEqual(
            PaymentTerm.objects.get(company=company, is_default=True).name, "Due in 30 Days"
        )

    def test_saving_an_existing_company_does_not_duplicate_terms(self) -> None:
        company = Company.objects.create(name="Fresh Co")
        company.name = "Fresh Co Renamed"
        company.save()

        self.assertEqual(PaymentTerm.objects.filter(company=company).count(), len(DEFAULT_TERMS))


class EnsureDefaultPaymentTermsTests(TestCase):
    def test_running_twice_does_not_create_duplicates(self) -> None:
        company = Company.objects.create(name="Idempotent Co")

        ensure_default_payment_terms(company)
        ensure_default_payment_terms(company)

        self.assertEqual(PaymentTerm.objects.filter(company=company).count(), len(DEFAULT_TERMS))

    def test_does_not_touch_a_company_that_already_has_custom_terms(self) -> None:
        company = Company.objects.create(name="Custom Co")
        PaymentTerm.objects.filter(company=company).delete()
        PaymentTerm.objects.create(company=company, name="My Own Term", days=15, is_default=True)

        ensure_default_payment_terms(company)

        names = set(PaymentTerm.objects.filter(company=company).values_list("name", flat=True))
        self.assertEqual(names, {"My Own Term"})


class SeedDefaultPaymentTermsCommandTests(TestCase):
    def test_command_seeds_every_company_missing_terms(self) -> None:
        company = Company.objects.create(name="Predates Signal Co")
        PaymentTerm.objects.filter(company=company).delete()
        self.assertEqual(PaymentTerm.objects.filter(company=company).count(), 0)

        call_command("seed_default_payment_terms")

        self.assertEqual(PaymentTerm.objects.filter(company=company).count(), len(DEFAULT_TERMS))

    def test_command_is_safe_to_run_repeatedly(self) -> None:
        Company.objects.create(name="Another Co")

        call_command("seed_default_payment_terms")
        call_command("seed_default_payment_terms")

        for company in Company.objects.all():
            self.assertEqual(
                PaymentTerm.objects.filter(company=company).count(), len(DEFAULT_TERMS)
            )


class CalculateDueDateTests(TestCase):
    def test_zero_days_returns_the_same_date(self) -> None:
        self.assertEqual(calculate_due_date(date(2026, 3, 1), 0), date(2026, 3, 1))

    def test_adds_days_across_a_month_boundary(self) -> None:
        self.assertEqual(calculate_due_date(date(2026, 3, 1), 30), date(2026, 3, 31))
        self.assertEqual(calculate_due_date(date(2026, 3, 1), 60), date(2026, 4, 30))


class ResolvePaymentTermTests(TestCase):
    def setUp(self) -> None:
        self.company = Company.objects.create(name="Resolve Co")
        self.other_company = Company.objects.create(name="Other Co")
        self.default_term = get_company_default_payment_term(self.company)
        self.sixty_day_term = PaymentTerm.objects.get(company=self.company, days=60)
        self.party = Party.objects.create(
            company=self.company, name="Test Party", party_type=Party.PartyType.CUSTOMER
        )

    def test_no_party_returns_company_default(self) -> None:
        self.assertEqual(resolve_payment_term(self.company), self.default_term)

    def test_party_without_own_term_falls_back_to_company_default(self) -> None:
        self.assertEqual(resolve_payment_term(self.company, self.party), self.default_term)

    def test_party_with_active_own_term_overrides_company_default(self) -> None:
        self.party.payment_term = self.sixty_day_term
        self.party.save(update_fields=["payment_term"])

        self.assertEqual(resolve_payment_term(self.company, self.party), self.sixty_day_term)

    def test_party_with_deactivated_own_term_falls_back_to_company_default(self) -> None:
        self.party.payment_term = self.sixty_day_term
        self.party.save(update_fields=["payment_term"])
        self.sixty_day_term.is_active = False
        self.sixty_day_term.save(update_fields=["is_active"])

        self.assertEqual(resolve_payment_term(self.company, self.party), self.default_term)

    def test_company_with_no_terms_at_all_returns_none(self) -> None:
        PaymentTerm.objects.filter(company=self.company).delete()

        self.assertIsNone(resolve_payment_term(self.company, self.party))

    def test_companies_are_isolated(self) -> None:
        other_default = get_company_default_payment_term(self.other_company)

        self.assertNotEqual(self.default_term, other_default)
        self.assertEqual(other_default.company_id, self.other_company.id)


class SetDefaultPaymentTermTests(TestCase):
    def setUp(self) -> None:
        self.company = Company.objects.create(name="Default Co")
        self.default_term = get_company_default_payment_term(self.company)
        self.sixty_day_term = PaymentTerm.objects.get(company=self.company, days=60)

    def test_setting_a_new_default_clears_the_old_one(self) -> None:
        set_default_payment_term(self.sixty_day_term)

        self.sixty_day_term.refresh_from_db()
        self.default_term.refresh_from_db()
        self.assertTrue(self.sixty_day_term.is_default)
        self.assertFalse(self.default_term.is_default)

    def test_only_one_default_remains_per_company(self) -> None:
        set_default_payment_term(self.sixty_day_term)

        self.assertEqual(
            PaymentTerm.objects.filter(company=self.company, is_default=True).count(), 1
        )

    def test_cannot_set_an_inactive_term_as_default(self) -> None:
        self.sixty_day_term.is_active = False
        self.sixty_day_term.save(update_fields=["is_active"])

        with self.assertRaises(PaymentTermValidationError):
            set_default_payment_term(self.sixty_day_term)


class DeactivatePaymentTermTests(TestCase):
    def setUp(self) -> None:
        self.company = Company.objects.create(name="Deactivate Co")
        self.default_term = get_company_default_payment_term(self.company)
        self.sixty_day_term = PaymentTerm.objects.get(company=self.company, days=60)

    def test_deactivating_a_non_default_term_succeeds(self) -> None:
        deactivate_payment_term(self.sixty_day_term)

        self.sixty_day_term.refresh_from_db()
        self.assertFalse(self.sixty_day_term.is_active)

    def test_cannot_deactivate_the_default_term(self) -> None:
        with self.assertRaises(PaymentTermValidationError):
            deactivate_payment_term(self.default_term)


class PaymentTermInUseTests(TestCase):
    def setUp(self) -> None:
        self.company = Company.objects.create(name="InUse Co")
        self.sixty_day_term = PaymentTerm.objects.get(company=self.company, days=60)

    def test_unused_term_is_not_in_use(self) -> None:
        self.assertFalse(payment_term_in_use(self.sixty_day_term))

    def test_term_assigned_to_a_party_is_in_use(self) -> None:
        Party.objects.create(
            company=self.company,
            name="Test Party",
            party_type=Party.PartyType.CUSTOMER,
            payment_term=self.sixty_day_term,
        )

        self.assertTrue(payment_term_in_use(self.sixty_day_term))


class DeletePaymentTermTests(TestCase):
    def setUp(self) -> None:
        self.company = Company.objects.create(name="Delete Co")
        self.default_term = get_company_default_payment_term(self.company)
        self.sixty_day_term = PaymentTerm.objects.get(company=self.company, days=60)

    def test_deleting_an_unused_non_default_term_succeeds(self) -> None:
        delete_payment_term(self.sixty_day_term)

        self.assertFalse(PaymentTerm.objects.filter(pk=self.sixty_day_term.pk).exists())

    def test_cannot_delete_the_default_term(self) -> None:
        with self.assertRaises(PaymentTermValidationError):
            delete_payment_term(self.default_term)

    def test_cannot_delete_a_term_in_use(self) -> None:
        Party.objects.create(
            company=self.company,
            name="Test Party",
            party_type=Party.PartyType.CUSTOMER,
            payment_term=self.sixty_day_term,
        )

        with self.assertRaises(PaymentTermValidationError):
            delete_payment_term(self.sixty_day_term)

        self.assertTrue(PaymentTerm.objects.filter(pk=self.sixty_day_term.pk).exists())

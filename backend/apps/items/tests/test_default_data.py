from django.core.management import call_command
from django.test import TestCase

from apps.companies.models import Company
from apps.items.models import ItemCategory, Unit
from apps.items.services import (
    DEFAULT_CATEGORIES,
    DEFAULT_UNITS,
    ensure_default_categories_and_units,
)


class CompanySignalTests(TestCase):
    """A newly created Company should be seeded automatically."""

    def test_creating_a_company_seeds_default_categories(self) -> None:
        company = Company.objects.create(name="Fresh Co")

        names = set(ItemCategory.objects.filter(company=company).values_list("name", flat=True))
        self.assertEqual(names, set(DEFAULT_CATEGORIES))

    def test_creating_a_company_seeds_default_units(self) -> None:
        company = Company.objects.create(name="Fresh Co")

        names = set(Unit.objects.filter(company=company).values_list("name", flat=True))
        self.assertEqual(names, {name for name, _short in DEFAULT_UNITS})

    def test_saving_an_existing_company_does_not_duplicate_data(self) -> None:
        company = Company.objects.create(name="Fresh Co")
        company.name = "Fresh Co Renamed"
        company.save()

        self.assertEqual(
            ItemCategory.objects.filter(company=company).count(), len(DEFAULT_CATEGORIES)
        )
        self.assertEqual(Unit.objects.filter(company=company).count(), len(DEFAULT_UNITS))


class EnsureDefaultCategoriesAndUnitsTests(TestCase):
    """The underlying service function is idempotent and safe to re-run."""

    def test_running_twice_does_not_create_duplicates(self) -> None:
        company = Company.objects.create(name="Idempotent Co")

        ensure_default_categories_and_units(company)
        ensure_default_categories_and_units(company)

        self.assertEqual(
            ItemCategory.objects.filter(company=company).count(), len(DEFAULT_CATEGORIES)
        )
        self.assertEqual(Unit.objects.filter(company=company).count(), len(DEFAULT_UNITS))

    def test_existing_category_with_same_name_is_not_duplicated(self) -> None:
        company = Company.objects.create(name="Idempotent Co")
        # Already seeded by the signal; call again explicitly.
        ensure_default_categories_and_units(company)

        self.assertEqual(ItemCategory.objects.filter(company=company, name="Saree").count(), 1)


class SeedDefaultItemDataCommandTests(TestCase):
    """The management command backfills companies that predate this feature."""

    def test_command_seeds_every_company(self) -> None:
        # Bypass the signal to simulate a company that predates it, the way
        # the real "Default Company" data migration did.
        company = Company.objects.create(name="Predates Signal Co")
        ItemCategory.objects.filter(company=company).delete()
        Unit.objects.filter(company=company).delete()
        self.assertEqual(ItemCategory.objects.filter(company=company).count(), 0)

        call_command("seed_default_item_data")

        self.assertEqual(
            ItemCategory.objects.filter(company=company).count(), len(DEFAULT_CATEGORIES)
        )
        self.assertEqual(Unit.objects.filter(company=company).count(), len(DEFAULT_UNITS))

    def test_command_is_safe_to_run_repeatedly(self) -> None:
        Company.objects.create(name="Another Co")

        call_command("seed_default_item_data")
        call_command("seed_default_item_data")

        for company in Company.objects.all():
            self.assertEqual(
                ItemCategory.objects.filter(company=company).count(), len(DEFAULT_CATEGORIES)
            )

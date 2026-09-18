"""
Items-related business logic kept out of views/serializers.

``ensure_default_categories_and_units`` is the company-initialization hook
required by the Items module spec: every company should start with a
sensible default set of categories and units instead of an empty dropdown.
It's called automatically for new companies (see ``apps.items.signals``) and
can be re-run safely at any time — ``get_or_create`` makes it idempotent, so
running it twice never creates duplicates.
"""

from apps.companies.models import Company

from .models import Item, ItemCategory, Unit

DEFAULT_CATEGORIES = [
    "Saree",
    "Chundadi",
    "Les Patti",
    "Raw Material",
    "Thread",
    "Packing",
    "Services",
    "Other",
]

# (name, short_name)
DEFAULT_UNITS = [
    ("Piece", "pcs"),
    ("Meter", "m"),
    ("Kilogram", "kg"),
    ("Gram", "g"),
    ("Dozen", "dz"),
    ("Box", "box"),
]


def ensure_default_categories_and_units(company: Company) -> None:
    """Create the default categories/units for ``company`` if they don't already exist."""
    for name in DEFAULT_CATEGORIES:
        ItemCategory.objects.get_or_create(company=company, name=name)

    for name, short_name in DEFAULT_UNITS:
        Unit.objects.get_or_create(company=company, name=name, defaults={"short_name": short_name})


def item_has_transactions(item: Item) -> bool:
    """
    Whether ``item`` has any transactional history that makes hard deletion
    unsafe. Checks Sales Invoice lines today; extend this when Purchase
    Bills exist.
    """
    # Local import: apps.sales depends on apps.items (via a string FK), so
    # importing it at module level here would risk a circular import
    # during Django's app-loading order.
    from apps.sales.models import SalesInvoiceItem

    return SalesInvoiceItem.objects.filter(item=item).exists()


def category_in_use(category: ItemCategory) -> bool:
    """Whether any item still references this category (blocks deletion)."""
    return category.items.exists()


def unit_in_use(unit: Unit) -> bool:
    """Whether any item still references this unit (blocks deletion)."""
    return unit.items.exists()

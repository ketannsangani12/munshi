"""
Items module: products, services and materials the business buys and sells.

Three models:

- ``ItemCategory`` — a simple, company-scoped grouping (e.g. "Saree", "Thread").
- ``Unit`` — a simple, company-scoped unit of measure (e.g. "Piece" / "pcs").
  No conversion between units is implemented.
- ``Item`` — the product/service/material itself. References a category and
  a unit, both required and both scoped to the same company as the item.

Future integration (see docs/ITEMS_MODULE.md for the full write-up):

- Sales Invoices / Purchase Bills will reference ``Item`` by foreign key, but
  must copy a *snapshot* of name/item_code/hsn_sac/gst_rate/unit/rate onto
  the transaction line at the time it's created. Editing an Item later must
  never change historical documents — this model intentionally has no
  "locked" flag or versioning of its own; the discipline lives in the
  future invoice/bill line model, which should store its own copies of
  these fields rather than always joining through to the live Item.
- The Inventory module will introduce a ``StockMovement`` model with a
  ``movement_type`` such as OPENING / PURCHASE / SALE / SALE_RETURN /
  PURCHASE_RETURN / ADJUSTMENT_IN / ADJUSTMENT_OUT. ``opening_stock`` /
  ``opening_stock_rate`` on this model are a temporary holding place for
  that starting quantity; when Inventory ships, each existing item's
  opening stock should be converted into one OPENING ``StockMovement`` and
  these two fields become historical/display-only.
"""

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from apps.common.models import TimeStampedModel


class ItemCategory(TimeStampedModel):
    """A company-scoped grouping for items (e.g. Saree, Thread, Packing)."""

    company = models.ForeignKey(
        "companies.Company",
        on_delete=models.PROTECT,
        related_name="item_categories",
    )
    name = models.CharField(max_length=150)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "item_categories"
        verbose_name = "item category"
        verbose_name_plural = "item categories"
        ordering = ["name"]
        indexes = [
            models.Index(fields=["company", "is_active"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["company", "name"], name="category_company_name_unique"
            ),
        ]

    def __str__(self) -> str:
        return self.name


class Unit(TimeStampedModel):
    """A company-scoped unit of measure (e.g. Piece / pcs). No conversion between units."""

    company = models.ForeignKey(
        "companies.Company",
        on_delete=models.PROTECT,
        related_name="units",
    )
    name = models.CharField(max_length=100)
    short_name = models.CharField(max_length=20)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "item_units"
        verbose_name = "unit"
        verbose_name_plural = "units"
        ordering = ["name"]
        indexes = [
            models.Index(fields=["company", "is_active"]),
        ]
        constraints = [
            models.UniqueConstraint(fields=["company", "name"], name="unit_company_name_unique"),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.short_name})"


class Item(TimeStampedModel):
    class ItemType(models.TextChoices):
        PRODUCT = "PRODUCT", "Product"
        SERVICE = "SERVICE", "Service"
        MATERIAL = "MATERIAL", "Material"

    # Tenant scoping. Always derived from the authenticated user server-side
    # (see apps.items.views) — never accepted from client input.
    company = models.ForeignKey(
        "companies.Company",
        on_delete=models.PROTECT,
        related_name="items",
    )

    name = models.CharField(max_length=255)
    # Optional SKU/code. Manually entered — no auto-numbering yet (see
    # docs/ITEMS_MODULE.md). Unique within a company when provided, enforced
    # both here (partial unique index) and in the serializer (clean error
    # message instead of a raw integrity error).
    item_code = models.CharField(max_length=50, blank=True)
    item_type = models.CharField(max_length=10, choices=ItemType.choices)
    category = models.ForeignKey(ItemCategory, on_delete=models.PROTECT, related_name="items")
    unit = models.ForeignKey(Unit, on_delete=models.PROTECT, related_name="items")

    # Not validated against any government HSN/SAC database — just stored.
    hsn_sac = models.CharField("HSN/SAC", max_length=20, blank=True)
    # Default GST rate for future Sales/Purchase use. No GST calculation
    # (CGST/SGST/IGST split, e-invoice, etc.) happens in this module.
    gst_rate = models.DecimalField(
        "GST rate (%)",
        max_digits=5,
        decimal_places=2,
        default=0,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )

    sale_price = models.DecimalField(
        max_digits=12, decimal_places=2, default=0, validators=[MinValueValidator(0)]
    )
    purchase_price = models.DecimalField(
        max_digits=12, decimal_places=2, default=0, validators=[MinValueValidator(0)]
    )

    # Initial quantity/value when the business starts using this software.
    # Not a stock ledger — see the module docstring above.
    opening_stock = models.DecimalField(
        max_digits=12, decimal_places=3, default=0, validators=[MinValueValidator(0)]
    )
    opening_stock_rate = models.DecimalField(
        max_digits=12, decimal_places=2, default=0, validators=[MinValueValidator(0)]
    )

    description = models.TextField(blank=True)

    # Soft deactivation, same convention as Party: inactive items are hidden
    # from normal ItemSelect dropdowns but remain visible (and editable) in
    # historical data and the management list's "Inactive" filter.
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "items"
        verbose_name = "item"
        verbose_name_plural = "items"
        ordering = ["name"]
        indexes = [
            models.Index(fields=["company", "name"]),
            models.Index(fields=["company", "item_type"]),
            models.Index(fields=["company", "is_active"]),
            models.Index(fields=["item_code"]),
            models.Index(fields=["hsn_sac"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["company", "item_code"],
                condition=models.Q(item_code__gt=""),
                name="item_company_item_code_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(gst_rate__gte=0) & models.Q(gst_rate__lte=100),
                name="item_gst_rate_between_0_and_100",
            ),
            models.CheckConstraint(
                condition=models.Q(sale_price__gte=0), name="item_sale_price_gte_0"
            ),
            models.CheckConstraint(
                condition=models.Q(purchase_price__gte=0), name="item_purchase_price_gte_0"
            ),
            models.CheckConstraint(
                condition=models.Q(opening_stock__gte=0), name="item_opening_stock_gte_0"
            ),
            models.CheckConstraint(
                condition=models.Q(opening_stock_rate__gte=0),
                name="item_opening_stock_rate_gte_0",
            ),
        ]

    def __str__(self) -> str:
        return self.name

    @property
    def is_service(self) -> bool:
        return self.item_type == self.ItemType.SERVICE

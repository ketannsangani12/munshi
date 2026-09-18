"""
Pure, DB-free tests for ``apps.sales.services.calculate_invoice_totals``.

Covers the exact worked examples from the Sales Invoice module spec so the
calculation is verifiably correct, not just internally consistent.
"""

from decimal import Decimal

from django.test import SimpleTestCase

from apps.sales.models import SalesInvoice
from apps.sales.services import InvoiceCalculationError, calculate_invoice_totals

INTRA = SalesInvoice.TaxMode.INTRA_STATE
INTER = SalesInvoice.TaxMode.INTER_STATE
NO_TAX = SalesInvoice.TaxMode.NO_TAX
PERCENTAGE = SalesInvoice.DiscountType.PERCENTAGE
FIXED = SalesInvoice.DiscountType.FIXED


def _line(quantity, rate, gst_rate="0", discount_type=PERCENTAGE, discount_value="0"):
    return {
        "quantity": Decimal(quantity),
        "rate": Decimal(rate),
        "gst_rate": Decimal(gst_rate),
        "discount_type": discount_type,
        "discount_value": Decimal(discount_value),
    }


class InvoiceCalculationExampleTests(SimpleTestCase):
    """The three worked examples from the spec, verified exactly."""

    def test_example_1_intra_state_5_percent(self) -> None:
        """Subtotal 10,000, GST 5%, intra-state -> CGST 250, SGST 250, Grand Total 10,500."""
        result = calculate_invoice_totals(
            tax_mode=INTRA,
            discount_type=PERCENTAGE,
            discount_value=Decimal("0"),
            lines=[_line("1", "10000", gst_rate="5")],
        )

        self.assertEqual(result["subtotal"], Decimal("10000.00"))
        self.assertEqual(result["cgst_amount"], Decimal("250.00"))
        self.assertEqual(result["sgst_amount"], Decimal("250.00"))
        self.assertEqual(result["igst_amount"], Decimal("0.00"))
        self.assertEqual(result["tax_amount"], Decimal("500.00"))
        self.assertEqual(result["grand_total"], Decimal("10500.00"))

    def test_example_2_inter_state_18_percent(self) -> None:
        """Subtotal 10,000, GST 18%, inter-state -> IGST 1,800, Grand Total 11,800."""
        result = calculate_invoice_totals(
            tax_mode=INTER,
            discount_type=PERCENTAGE,
            discount_value=Decimal("0"),
            lines=[_line("1", "10000", gst_rate="18")],
        )

        self.assertEqual(result["cgst_amount"], Decimal("0.00"))
        self.assertEqual(result["sgst_amount"], Decimal("0.00"))
        self.assertEqual(result["igst_amount"], Decimal("1800.00"))
        self.assertEqual(result["grand_total"], Decimal("11800.00"))

    def test_example_3_discount_then_gst(self) -> None:
        """Subtotal 10,000, discount 1,000, taxable 9,000, GST 5% -> CGST 225, SGST 225, Grand Total 9,450."""
        result = calculate_invoice_totals(
            tax_mode=INTRA,
            discount_type=FIXED,
            discount_value=Decimal("1000"),
            lines=[_line("1", "10000", gst_rate="5")],
        )

        self.assertEqual(result["discount_amount"], Decimal("1000.00"))
        self.assertEqual(result["taxable_amount"], Decimal("9000.00"))
        self.assertEqual(result["cgst_amount"], Decimal("225.00"))
        self.assertEqual(result["sgst_amount"], Decimal("225.00"))
        self.assertEqual(result["grand_total"], Decimal("9450.00"))

    def test_module_worked_example_two_items_with_invoice_discount(self) -> None:
        """
        Item 1: 100 x Rs.50 = 5,000; Item 2: 20 x Rs.300 = 6,000; Subtotal 11,000;
        Invoice discount 500; Taxable 10,500; GST 5% = 525; Grand Total 11,025.
        """
        result = calculate_invoice_totals(
            tax_mode=INTRA,
            discount_type=FIXED,
            discount_value=Decimal("500"),
            lines=[
                _line("100", "50", gst_rate="5"),
                _line("20", "300", gst_rate="5"),
            ],
        )

        self.assertEqual(result["subtotal"], Decimal("11000.00"))
        self.assertEqual(result["discount_amount"], Decimal("500.00"))
        self.assertEqual(result["taxable_amount"], Decimal("10500.00"))
        self.assertEqual(result["tax_amount"], Decimal("525.00"))
        self.assertEqual(result["grand_total"], Decimal("11025.00"))


class ItemDiscountTests(SimpleTestCase):
    def test_percentage_item_discount(self) -> None:
        """100 x Rs.50 = 5,000; 10% discount = 500; taxable = 4,500."""
        result = calculate_invoice_totals(
            tax_mode=NO_TAX,
            discount_type=PERCENTAGE,
            discount_value=Decimal("0"),
            lines=[_line("100", "50", discount_type=PERCENTAGE, discount_value="10")],
        )

        line = result["lines"][0]
        self.assertEqual(line["line_subtotal"], Decimal("5000.00"))
        self.assertEqual(line["discount_amount"], Decimal("500.00"))
        self.assertEqual(line["taxable_amount"], Decimal("4500.00"))

    def test_fixed_item_discount(self) -> None:
        result = calculate_invoice_totals(
            tax_mode=NO_TAX,
            discount_type=PERCENTAGE,
            discount_value=Decimal("0"),
            lines=[_line("10", "100", discount_type=FIXED, discount_value="150")],
        )

        line = result["lines"][0]
        self.assertEqual(line["discount_amount"], Decimal("150.00"))
        self.assertEqual(line["taxable_amount"], Decimal("850.00"))

    def test_fixed_item_discount_cannot_exceed_line_subtotal(self) -> None:
        with self.assertRaises(InvoiceCalculationError) as ctx:
            calculate_invoice_totals(
                tax_mode=NO_TAX,
                discount_type=PERCENTAGE,
                discount_value=Decimal("0"),
                lines=[_line("1", "100", discount_type=FIXED, discount_value="150")],
            )
        self.assertIn("items.0.discount_value", ctx.exception.errors)

    def test_percentage_item_discount_cannot_exceed_100(self) -> None:
        with self.assertRaises(InvoiceCalculationError) as ctx:
            calculate_invoice_totals(
                tax_mode=NO_TAX,
                discount_type=PERCENTAGE,
                discount_value=Decimal("0"),
                lines=[_line("1", "100", discount_type=PERCENTAGE, discount_value="101")],
            )
        self.assertIn("items.0.discount_value", ctx.exception.errors)

    def test_negative_item_discount_is_rejected(self) -> None:
        with self.assertRaises(InvoiceCalculationError):
            calculate_invoice_totals(
                tax_mode=NO_TAX,
                discount_type=PERCENTAGE,
                discount_value=Decimal("0"),
                lines=[_line("1", "100", discount_type=FIXED, discount_value="-1")],
            )


class InvoiceDiscountTests(SimpleTestCase):
    def test_percentage_invoice_discount(self) -> None:
        """Subtotal 20,000, invoice discount 5% -> discount 1,000, taxable 19,000."""
        result = calculate_invoice_totals(
            tax_mode=NO_TAX,
            discount_type=PERCENTAGE,
            discount_value=Decimal("5"),
            lines=[_line("1", "20000")],
        )

        self.assertEqual(result["discount_amount"], Decimal("1000.00"))
        self.assertEqual(result["taxable_amount"], Decimal("19000.00"))

    def test_fixed_invoice_discount_cannot_exceed_subtotal(self) -> None:
        with self.assertRaises(InvoiceCalculationError) as ctx:
            calculate_invoice_totals(
                tax_mode=NO_TAX,
                discount_type=FIXED,
                discount_value=Decimal("500"),
                lines=[_line("1", "100")],
            )
        self.assertIn("discount_value", ctx.exception.errors)

    def test_negative_invoice_discount_is_rejected(self) -> None:
        with self.assertRaises(InvoiceCalculationError):
            calculate_invoice_totals(
                tax_mode=NO_TAX,
                discount_type=FIXED,
                discount_value=Decimal("-1"),
                lines=[_line("1", "100")],
            )


class MultiRateProrationTests(SimpleTestCase):
    """Invoice-level discount is prorated across lines with different GST rates."""

    def test_discount_prorated_across_differing_gst_rates(self) -> None:
        # Line A: 6,000 taxable at 5% GST. Line B: 4,000 taxable at 18% GST.
        # Invoice discount: 1,000 fixed, prorated 600/400 by taxable share.
        result = calculate_invoice_totals(
            tax_mode=INTRA,
            discount_type=FIXED,
            discount_value=Decimal("1000"),
            lines=[
                _line("1", "6000", gst_rate="5"),
                _line("1", "4000", gst_rate="18"),
            ],
        )

        self.assertEqual(result["subtotal"], Decimal("10000.00"))
        self.assertEqual(result["taxable_amount"], Decimal("9000.00"))
        # Line A effective taxable: 6000 - 600 = 5400; 5% -> 270 total (135/135)
        # Line B effective taxable: 4000 - 400 = 3600; 18% -> 648 total (IGST=0, intra so split)
        self.assertEqual(result["cgst_amount"], Decimal("135.00") + Decimal("324.00"))
        self.assertEqual(result["sgst_amount"], Decimal("135.00") + Decimal("324.00"))
        self.assertEqual(result["tax_amount"], result["cgst_amount"] + result["sgst_amount"])
        self.assertEqual(result["grand_total"], result["taxable_amount"] + result["tax_amount"])


class NoTaxAndValidationTests(SimpleTestCase):
    def test_no_tax_mode_zeroes_all_tax(self) -> None:
        result = calculate_invoice_totals(
            tax_mode=NO_TAX,
            discount_type=PERCENTAGE,
            discount_value=Decimal("0"),
            lines=[_line("1", "1000", gst_rate="18")],
        )

        self.assertEqual(result["cgst_amount"], Decimal("0.00"))
        self.assertEqual(result["sgst_amount"], Decimal("0.00"))
        self.assertEqual(result["igst_amount"], Decimal("0.00"))
        self.assertEqual(result["grand_total"], Decimal("1000.00"))

    def test_zero_gst_rate_produces_zero_tax_even_in_intra_state(self) -> None:
        result = calculate_invoice_totals(
            tax_mode=INTRA,
            discount_type=PERCENTAGE,
            discount_value=Decimal("0"),
            lines=[_line("1", "1000", gst_rate="0")],
        )
        self.assertEqual(result["tax_amount"], Decimal("0.00"))

    def test_no_lines_is_rejected(self) -> None:
        with self.assertRaises(InvoiceCalculationError) as ctx:
            calculate_invoice_totals(
                tax_mode=NO_TAX, discount_type=PERCENTAGE, discount_value=Decimal("0"), lines=[]
            )
        self.assertIn("items", ctx.exception.errors)

    def test_zero_quantity_is_rejected(self) -> None:
        with self.assertRaises(InvoiceCalculationError) as ctx:
            calculate_invoice_totals(
                tax_mode=NO_TAX,
                discount_type=PERCENTAGE,
                discount_value=Decimal("0"),
                lines=[_line("0", "100")],
            )
        self.assertIn("items.0.quantity", ctx.exception.errors)

    def test_negative_rate_is_rejected(self) -> None:
        with self.assertRaises(InvoiceCalculationError) as ctx:
            calculate_invoice_totals(
                tax_mode=NO_TAX,
                discount_type=PERCENTAGE,
                discount_value=Decimal("0"),
                lines=[_line("1", "-10")],
            )
        self.assertIn("items.0.rate", ctx.exception.errors)

    def test_zero_rate_is_allowed(self) -> None:
        result = calculate_invoice_totals(
            tax_mode=NO_TAX,
            discount_type=PERCENTAGE,
            discount_value=Decimal("0"),
            lines=[_line("5", "0")],
        )
        self.assertEqual(result["grand_total"], Decimal("0.00"))

    def test_gst_rate_above_100_is_rejected(self) -> None:
        with self.assertRaises(InvoiceCalculationError) as ctx:
            calculate_invoice_totals(
                tax_mode=INTRA,
                discount_type=PERCENTAGE,
                discount_value=Decimal("0"),
                lines=[_line("1", "100", gst_rate="101")],
            )
        self.assertIn("items.0.gst_rate", ctx.exception.errors)


class DecimalRoundingTests(SimpleTestCase):
    def test_line_amount_equals_taxable_plus_tax(self) -> None:
        """Per-line identity: amount == taxable_amount + tax_amount, always."""
        result = calculate_invoice_totals(
            tax_mode=INTRA,
            discount_type=PERCENTAGE,
            discount_value=Decimal("0"),
            lines=[_line("3", "33.33", gst_rate="12.5")],
        )
        line = result["lines"][0]
        self.assertEqual(line["amount"], line["taxable_amount"] + line["tax_amount"])

    def test_rounding_uses_two_decimal_places(self) -> None:
        result = calculate_invoice_totals(
            tax_mode=INTRA,
            discount_type=PERCENTAGE,
            discount_value=Decimal("0"),
            lines=[_line("3", "33.333", gst_rate="5")],
        )
        line = result["lines"][0]
        # 3 * 33.333 = 99.999 -> rounds to 100.00
        self.assertEqual(line["line_subtotal"], Decimal("100.00"))

import type { DiscountType, TaxMode } from "@/types/sales";

/**
 * Client-side mirror of apps.sales.services.calculate_invoice_totals, used
 * ONLY to render a live preview as the user fills in the invoice form.
 * Plain JS numbers are fine here since nothing computed by this module is
 * ever sent to the server — the backend always recalculates from scratch
 * (with Decimal arithmetic) and is the sole source of truth on save.
 */

export interface CalculationLineInput {
  quantity: number;
  rate: number;
  discount_type: DiscountType;
  discount_value: number;
  gst_rate: number;
}

export interface CalculatedLine {
  taxable_amount: number;
  cgst_amount: number;
  sgst_amount: number;
  igst_amount: number;
  tax_amount: number;
  amount: number;
}

export interface CalculatedTotals {
  lines: CalculatedLine[];
  subtotal: number;
  discount_amount: number;
  taxable_amount: number;
  cgst_amount: number;
  sgst_amount: number;
  igst_amount: number;
  tax_amount: number;
  grand_total: number;
}

function round2(value: number): number {
  return Math.round((value + Number.EPSILON) * 100) / 100;
}

function computeDiscountAmount(type: DiscountType, value: number, basis: number): number {
  if (type === "PERCENTAGE") {
    return basis * (value / 100);
  }
  return Math.min(value, basis);
}

function computeLineTax(
  taxableAmount: number,
  gstRate: number,
  taxMode: TaxMode,
): { cgst: number; sgst: number; igst: number } {
  if (taxMode === "NO_TAX" || gstRate <= 0 || taxableAmount <= 0) {
    return { cgst: 0, sgst: 0, igst: 0 };
  }
  const taxTotal = taxableAmount * (gstRate / 100);
  if (taxMode === "INTRA_STATE") {
    const half = taxTotal / 2;
    return { cgst: half, sgst: half, igst: 0 };
  }
  return { cgst: 0, sgst: 0, igst: taxTotal };
}

/**
 * Mirrors calculate_invoice_totals: each line's own ``amount`` is
 * independent of the invoice-level discount, which is then applied on the
 * subtotal and prorated back across lines (by taxable-amount share) only
 * to estimate the invoice's aggregate CGST/SGST/IGST split.
 */
export function calculateInvoiceTotals(
  taxMode: TaxMode,
  discountType: DiscountType,
  discountValue: number,
  lines: CalculationLineInput[],
): CalculatedTotals {
  const computedLines: CalculatedLine[] = lines.map((line) => {
    const lineSubtotal = (line.quantity || 0) * (line.rate || 0);
    const discountAmount = round2(
      computeDiscountAmount(line.discount_type, line.discount_value || 0, lineSubtotal),
    );
    const taxableAmount = round2(lineSubtotal - discountAmount);
    const { cgst, sgst, igst } = computeLineTax(taxableAmount, line.gst_rate || 0, taxMode);
    const taxAmount = round2(cgst + sgst + igst);
    return {
      taxable_amount: taxableAmount,
      cgst_amount: round2(cgst),
      sgst_amount: round2(sgst),
      igst_amount: round2(igst),
      tax_amount: taxAmount,
      amount: round2(taxableAmount + taxAmount),
    };
  });

  const subtotal = round2(computedLines.reduce((sum, line) => sum + line.taxable_amount, 0));
  const invoiceDiscount = round2(computeDiscountAmount(discountType, discountValue || 0, subtotal));
  const taxableAmount = round2(subtotal - invoiceDiscount);

  let cgstTotal = 0;
  let sgstTotal = 0;
  let igstTotal = 0;
  if (subtotal > 0) {
    lines.forEach((line, index) => {
      const computedLine = computedLines[index];
      const share = computedLine.taxable_amount / subtotal;
      const proratedTaxable = round2(computedLine.taxable_amount - invoiceDiscount * share);
      const { cgst, sgst, igst } = computeLineTax(proratedTaxable, line.gst_rate || 0, taxMode);
      cgstTotal += cgst;
      sgstTotal += sgst;
      igstTotal += igst;
    });
  }
  cgstTotal = round2(cgstTotal);
  sgstTotal = round2(sgstTotal);
  igstTotal = round2(igstTotal);
  const taxAmount = round2(cgstTotal + sgstTotal + igstTotal);
  const grandTotal = round2(taxableAmount + taxAmount);

  return {
    lines: computedLines,
    subtotal,
    discount_amount: invoiceDiscount,
    taxable_amount: taxableAmount,
    cgst_amount: cgstTotal,
    sgst_amount: sgstTotal,
    igst_amount: igstTotal,
    tax_amount: taxAmount,
    grand_total: grandTotal,
  };
}

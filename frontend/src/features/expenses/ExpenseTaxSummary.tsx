import { calculateInvoiceTotals } from "@/features/sales/calculations";
import type { TaxMode } from "@/types/sales";

function formatMoney(amount: number): string {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
  }).format(amount);
}

interface ExpenseTaxSummaryProps {
  gstApplicable: boolean;
  taxMode: TaxMode;
  gstRate: number;
  amount: number;
}

/**
 * Read-only, live-recomputed tax breakdown (Taxable Amount / CGST / SGST /
 * IGST / Total), shown as the user fills in the expense form. Reuses
 * features/sales/calculations.ts's ``calculateInvoiceTotals`` — the same
 * client-side preview engine Purchase Bill/Sales Invoice use — called with
 * one synthetic line representing the whole expense (quantity 1, rate =
 * amount), exactly mirroring how the backend's
 * ``apps.expenses.services.calculate_expense_totals`` reuses the
 * equivalent server-side function. Nothing computed here is ever sent to
 * the API; the backend always recalculates from scratch and is the sole
 * source of truth on save.
 */
export function ExpenseTaxSummary({
  gstApplicable,
  taxMode,
  gstRate,
  amount,
}: ExpenseTaxSummaryProps) {
  const effectiveTaxMode: TaxMode = gstApplicable ? taxMode : "NO_TAX";
  const effectiveGstRate = gstApplicable ? gstRate : 0;

  const totals = calculateInvoiceTotals(effectiveTaxMode, "FIXED", 0, [
    { quantity: 1, rate: amount || 0, discount_type: "FIXED", discount_value: 0, gst_rate: effectiveGstRate },
  ]);

  return (
    <div className="bg-muted/40 max-w-sm space-y-1.5 rounded-lg border p-4 text-sm">
      <div className="flex items-center justify-between">
        <span className="text-muted-foreground">Taxable Amount</span>
        <span>{formatMoney(totals.taxable_amount)}</span>
      </div>
      {totals.cgst_amount > 0 && (
        <div className="flex items-center justify-between">
          <span className="text-muted-foreground">CGST</span>
          <span>{formatMoney(totals.cgst_amount)}</span>
        </div>
      )}
      {totals.sgst_amount > 0 && (
        <div className="flex items-center justify-between">
          <span className="text-muted-foreground">SGST</span>
          <span>{formatMoney(totals.sgst_amount)}</span>
        </div>
      )}
      {totals.igst_amount > 0 && (
        <div className="flex items-center justify-between">
          <span className="text-muted-foreground">IGST</span>
          <span>{formatMoney(totals.igst_amount)}</span>
        </div>
      )}
      {totals.tax_amount > 0 && (
        <div className="flex items-center justify-between">
          <span className="text-muted-foreground">Tax</span>
          <span>{formatMoney(totals.tax_amount)}</span>
        </div>
      )}
      <div className="mt-2 flex items-center justify-between border-t pt-2 text-base font-semibold">
        <span>Total</span>
        <span>{formatMoney(totals.grand_total)}</span>
      </div>
    </div>
  );
}

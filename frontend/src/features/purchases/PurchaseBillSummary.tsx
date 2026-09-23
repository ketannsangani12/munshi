import { Controller, type Control, type UseFormRegister } from "react-hook-form";

import { Label } from "@/components/ui/label";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";

import type { CalculatedTotals } from "@/features/sales/calculations";
import type { PurchaseBillFormValues } from "./purchase-bill-schema";

interface PurchaseBillSummaryProps {
  control: Control<PurchaseBillFormValues>;
  register: UseFormRegister<PurchaseBillFormValues>;
  totals: CalculatedTotals;
  disabled?: boolean;
}

function formatMoney(amount: number): string {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
  }).format(amount);
}

/**
 * Read-only running totals (live estimate) plus the bill-level discount
 * inputs — mirrors features/sales/InvoiceSummary.tsx. Round off and the
 * item-discount aggregate aren't part of this live client-side preview
 * (see features/sales/calculations.ts, reused as-is): they're purely
 * server-computed and only shown once saved, on the bill detail page.
 */
export function PurchaseBillSummary({
  control,
  register,
  totals,
  disabled = false,
}: PurchaseBillSummaryProps) {
  return (
    <div className="grid gap-6 sm:grid-cols-2">
      <div className="space-y-4">
        <div className="space-y-2">
          <Label>Bill Discount</Label>
          <div className="flex items-center gap-2">
            <Controller
              control={control}
              name="discount_type"
              render={({ field }) => (
                <Select value={field.value} onValueChange={field.onChange} disabled={disabled}>
                  <SelectTrigger className="w-24">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="PERCENTAGE">%</SelectItem>
                    <SelectItem value="FIXED">₹ Fixed</SelectItem>
                  </SelectContent>
                </Select>
              )}
            />
            <Input
              type="number"
              step="0.01"
              min="0"
              disabled={disabled}
              {...register("discount_value", { valueAsNumber: true })}
            />
          </div>
          <p className="text-muted-foreground text-xs">
            Applied to the subtotal, before GST is calculated.
          </p>
        </div>
      </div>

      <div className="bg-muted/40 space-y-1.5 rounded-lg border p-4 text-sm">
        <div className="flex items-center justify-between">
          <span className="text-muted-foreground">Subtotal</span>
          <span>{formatMoney(totals.subtotal)}</span>
        </div>
        {totals.discount_amount > 0 && (
          <div className="flex items-center justify-between">
            <span className="text-muted-foreground">Discount</span>
            <span>- {formatMoney(totals.discount_amount)}</span>
          </div>
        )}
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
        <div className="mt-2 flex items-center justify-between border-t pt-2 text-base font-semibold">
          <span>Grand Total (before round off)</span>
          <span>{formatMoney(totals.grand_total)}</span>
        </div>
        <p className="text-muted-foreground text-xs">
          The saved bill rounds this to the nearest rupee — see the exact total on the detail page.
        </p>
      </div>
    </div>
  );
}

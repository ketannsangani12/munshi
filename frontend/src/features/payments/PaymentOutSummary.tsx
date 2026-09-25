function formatMoney(amount: number): string {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
  }).format(amount);
}

interface PaymentOutSummaryProps {
  amount: number;
  allocated: number;
  unallocated: number;
}

/**
 * Read-only Payment Amount / Allocated / Unallocated summary, recomputed
 * live as the form changes. Mirrors features/payments/PaymentSummary.tsx
 * (kept as its own small component rather than a shared one purely for
 * the "supplier" vs. "customer" advance wording below).
 */
export function PaymentOutSummary({ amount, allocated, unallocated }: PaymentOutSummaryProps) {
  return (
    <div className="bg-muted/40 max-w-sm space-y-1.5 rounded-lg border p-4 text-sm">
      <div className="flex items-center justify-between">
        <span className="text-muted-foreground">Payment Amount</span>
        <span>{formatMoney(amount)}</span>
      </div>
      <div className="flex items-center justify-between">
        <span className="text-muted-foreground">Allocated</span>
        <span>{formatMoney(allocated)}</span>
      </div>
      <div className="mt-2 flex items-center justify-between border-t pt-2 text-base font-semibold">
        <span>Unallocated</span>
        <span>{formatMoney(unallocated)}</span>
      </div>
      {unallocated > 0 && (
        <p className="text-muted-foreground pt-1 text-xs">
          {formatMoney(unallocated)} will remain as a supplier advance/unallocated payment.
        </p>
      )}
    </div>
  );
}

import { useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import { Navigate, useParams } from "react-router";

import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { Button } from "@/components/ui/button";
import { toApiError } from "@/services/apiClient";
import { getExpense } from "@/services/expenseService";
import { PAYMENT_MODE_LABELS } from "@/types/payment";
import { TAX_MODE_LABELS } from "@/types/sales";

function formatCurrency(amount: string): string {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
  }).format(Number(amount));
}

function formatDateOnly(iso: string): string {
  return new Intl.DateTimeFormat("en-IN", { dateStyle: "medium" }).format(new Date(iso));
}

/**
 * Standalone, chrome-free print view — rendered outside AppLayout (see
 * AppRoutes) so there's no sidebar/header/buttons in the printout. Mirrors
 * pages/PurchaseBillPrintPage.tsx. Intentionally shows expense data only,
 * no company letterhead — use "Download PDF" for the fully branded document.
 */
export default function ExpensePrintPage() {
  const { id } = useParams<{ id: string }>();
  const expenseId = Number(id);

  const {
    data: expense,
    isLoading,
    isError,
    error,
  } = useQuery({
    queryKey: ["expenses", "detail", expenseId],
    queryFn: () => getExpense(expenseId),
    enabled: Number.isFinite(expenseId),
  });

  useEffect(() => {
    if (expense) {
      window.print();
    }
  }, [expense]);

  if (!Number.isFinite(expenseId)) {
    return <Navigate to="/expenses" replace />;
  }

  if (isLoading) {
    return <LoadingState label="Preparing print view..." />;
  }

  if (isError || !expense) {
    return <ErrorState message={toApiError(error).message} />;
  }

  return (
    <div className="mx-auto max-w-3xl bg-white p-8 text-black print:p-0">
      <style>{"@media print { @page { size: A4; margin: 12mm; } }"}</style>

      <div className="mb-6 flex justify-end print:hidden">
        <Button onClick={() => window.print()}>Print</Button>
      </div>

      <div className="flex items-start justify-between border-b pb-4">
        <div>
          <h1 className="text-2xl font-bold">EXPENSE</h1>
          <p className="mt-1 text-sm">{expense.expense_number}</p>
        </div>
        <div className="text-right text-sm">
          <p>Expense Date: {formatDateOnly(expense.expense_date)}</p>
          <p>Payment Mode: {PAYMENT_MODE_LABELS[expense.payment_mode]}</p>
          {expense.reference_number && <p>Reference: {expense.reference_number}</p>}
        </div>
      </div>

      <div className="mt-4 grid grid-cols-2 gap-4 border-b pb-4 text-sm">
        <div>
          <p className="text-xs font-semibold tracking-wide text-gray-500">CATEGORY</p>
          <p className="font-medium">{expense.category.name}</p>
          {expense.party && (
            <>
              <p className="mt-2 text-xs font-semibold tracking-wide text-gray-500">PARTY</p>
              <p>{expense.party.name}</p>
            </>
          )}
        </div>
        <div className="text-right">
          <p className="text-xs font-semibold tracking-wide text-gray-500">TAX MODE</p>
          <p>{expense.gst_applicable ? TAX_MODE_LABELS[expense.tax_mode] : "No tax"}</p>
        </div>
      </div>

      {expense.description && (
        <div className="mt-4 border-b pb-4 text-sm">
          <p className="text-xs font-semibold tracking-wide text-gray-500">DESCRIPTION</p>
          <p className="whitespace-pre-wrap">{expense.description}</p>
        </div>
      )}

      <div className="mt-4 flex justify-end">
        <div className="w-64 space-y-1 text-sm">
          <div className="flex justify-between">
            <span>Taxable Amount</span>
            <span>{formatCurrency(expense.taxable_amount)}</span>
          </div>
          {Number(expense.cgst_amount) > 0 && (
            <div className="flex justify-between">
              <span>CGST</span>
              <span>{formatCurrency(expense.cgst_amount)}</span>
            </div>
          )}
          {Number(expense.sgst_amount) > 0 && (
            <div className="flex justify-between">
              <span>SGST</span>
              <span>{formatCurrency(expense.sgst_amount)}</span>
            </div>
          )}
          {Number(expense.igst_amount) > 0 && (
            <div className="flex justify-between">
              <span>IGST</span>
              <span>{formatCurrency(expense.igst_amount)}</span>
            </div>
          )}
          <div className="flex justify-between border-t pt-1 text-base font-bold">
            <span>Total</span>
            <span>{formatCurrency(expense.total_amount)}</span>
          </div>
        </div>
      </div>

      {expense.notes && (
        <div className="mt-6 space-y-3 border-t pt-4 text-sm">
          <div>
            <p className="text-xs font-semibold tracking-wide text-gray-500">NOTES</p>
            <p className="whitespace-pre-wrap">{expense.notes}</p>
          </div>
        </div>
      )}

      <p className="mt-8 text-center text-xs text-gray-400">
        This is a computer-generated expense record.
      </p>
    </div>
  );
}

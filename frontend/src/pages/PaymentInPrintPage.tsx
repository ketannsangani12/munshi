import { useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import { Navigate, useParams } from "react-router";

import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { Button } from "@/components/ui/button";
import { toApiError } from "@/services/apiClient";
import { getPaymentIn } from "@/services/paymentInService";
import { PAYMENT_MODE_LABELS } from "@/types/payment";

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
 * AppRoutes) so there's no sidebar/header/buttons in the printout. Opens
 * in a new tab from the payment detail/list pages and triggers the
 * browser print dialog automatically. Shows payment data only, no company
 * letterhead — same intentional limitation as SalesInvoicePrintPage (no
 * company-profile endpoint exists yet); use "Download PDF" for the fully
 * branded receipt.
 */
export default function PaymentInPrintPage() {
  const { id } = useParams<{ id: string }>();
  const paymentId = Number(id);

  const { data: payment, isLoading, isError, error } = useQuery({
    queryKey: ["payments-in", "detail", paymentId],
    queryFn: () => getPaymentIn(paymentId),
    enabled: Number.isFinite(paymentId),
  });

  useEffect(() => {
    if (payment) {
      window.print();
    }
  }, [payment]);

  if (!Number.isFinite(paymentId)) {
    return <Navigate to="/payments/in" replace />;
  }

  if (isLoading) {
    return <LoadingState label="Preparing print view..." />;
  }

  if (isError || !payment) {
    return <ErrorState message={toApiError(error).message} />;
  }

  return (
    <div className="mx-auto max-w-3xl bg-white p-8 text-black print:p-0">
      <style>{"@media print { @page { size: A4; margin: 12mm; } }"}</style>

      <div className="print:hidden mb-6 flex justify-end">
        <Button onClick={() => window.print()}>Print</Button>
      </div>

      <div className="flex items-start justify-between border-b pb-4">
        <div>
          <h1 className="text-2xl font-bold">PAYMENT RECEIPT</h1>
          <p className="mt-1 text-sm">{payment.payment_number}</p>
        </div>
        <div className="text-right text-sm">
          <p>Payment Date: {formatDateOnly(payment.payment_date)}</p>
        </div>
      </div>

      <div className="mt-4 grid grid-cols-2 gap-4 border-b pb-4 text-sm">
        <div>
          <p className="text-xs font-semibold tracking-wide text-gray-500">RECEIVED FROM</p>
          <p className="font-medium">{payment.party.name}</p>
          {payment.party.billing_address && (
            <p className="whitespace-pre-wrap">{payment.party.billing_address}</p>
          )}
          {payment.party.phone && <p>Phone: {payment.party.phone}</p>}
          {payment.party.gstin && <p>GSTIN: {payment.party.gstin}</p>}
        </div>
        <div className="text-right">
          <p className="text-xs font-semibold tracking-wide text-gray-500">PAYMENT MODE</p>
          <p>{PAYMENT_MODE_LABELS[payment.payment_mode]}</p>
          {payment.reference_number && (
            <>
              <p className="mt-2 text-xs font-semibold tracking-wide text-gray-500">REFERENCE</p>
              <p>{payment.reference_number}</p>
            </>
          )}
        </div>
      </div>

      <div className="mt-4 flex items-center justify-between rounded bg-gray-900 px-4 py-3 text-white">
        <span className="font-semibold">Amount Received</span>
        <span className="text-lg font-bold">{formatCurrency(payment.amount)}</span>
      </div>

      {payment.allocations.length > 0 && (
        <table className="mt-6 w-full text-sm">
          <thead>
            <tr className="border-b text-left">
              <th className="py-2">Invoice No</th>
              <th className="py-2">Invoice Date</th>
              <th className="py-2 text-right">Invoice Total</th>
              <th className="py-2 text-right">Allocated Amount</th>
            </tr>
          </thead>
          <tbody>
            {payment.allocations.map((row) => (
              <tr key={row.id} className="border-b">
                <td className="py-2">{row.invoice.invoice_number}</td>
                <td className="py-2">{formatDateOnly(row.invoice.invoice_date)}</td>
                <td className="py-2 text-right">{formatCurrency(row.invoice.grand_total)}</td>
                <td className="py-2 text-right font-medium">{formatCurrency(row.amount)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      <div className="mt-4 flex justify-end">
        <div className="w-64 space-y-1 text-sm">
          <div className="flex justify-between">
            <span>Total Received</span>
            <span>{formatCurrency(payment.amount)}</span>
          </div>
          <div className="flex justify-between">
            <span>Allocated</span>
            <span>{formatCurrency(payment.allocated_amount)}</span>
          </div>
          <div className="flex justify-between border-t pt-1 text-base font-bold">
            <span>Unallocated</span>
            <span>{formatCurrency(payment.unallocated_amount)}</span>
          </div>
        </div>
      </div>

      {payment.notes && (
        <div className="mt-6 border-t pt-4 text-sm">
          <p className="text-xs font-semibold tracking-wide text-gray-500">NOTES</p>
          <p className="whitespace-pre-wrap">{payment.notes}</p>
        </div>
      )}

      <p className="mt-8 text-center text-xs text-gray-400">
        This is a computer-generated receipt.
      </p>
    </div>
  );
}

import { useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import { Navigate, useParams } from "react-router";

import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { Button } from "@/components/ui/button";
import { toApiError } from "@/services/apiClient";
import { getPurchaseBill } from "@/services/purchaseBillService";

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
 * pages/SalesInvoicePrintPage.tsx. Intentionally shows bill data only, no
 * company letterhead — use "Download PDF" for the fully branded document.
 */
export default function PurchaseBillPrintPage() {
  const { id } = useParams<{ id: string }>();
  const billId = Number(id);

  const {
    data: bill,
    isLoading,
    isError,
    error,
  } = useQuery({
    queryKey: ["purchase-bills", "detail", billId],
    queryFn: () => getPurchaseBill(billId),
    enabled: Number.isFinite(billId),
  });

  useEffect(() => {
    if (bill) {
      window.print();
    }
  }, [bill]);

  if (!Number.isFinite(billId)) {
    return <Navigate to="/purchases/bills" replace />;
  }

  if (isLoading) {
    return <LoadingState label="Preparing print view..." />;
  }

  if (isError || !bill) {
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
          <h1 className="text-2xl font-bold">PURCHASE BILL</h1>
          <p className="mt-1 text-sm">{bill.bill_number}</p>
        </div>
        <div className="text-right text-sm">
          <p>Bill Date: {formatDateOnly(bill.bill_date)}</p>
          <p>Due Date: {formatDateOnly(bill.due_date)}</p>
          <p>Payment Terms: {bill.payment_term_name || "Due on Bill Date"}</p>
        </div>
      </div>

      <div className="mt-4 grid grid-cols-2 gap-4 border-b pb-4 text-sm">
        <div>
          <p className="text-xs font-semibold tracking-wide text-gray-500">SUPPLIER</p>
          <p className="font-medium">{bill.party.name}</p>
          {bill.party.billing_address && (
            <p className="whitespace-pre-wrap">{bill.party.billing_address}</p>
          )}
          {bill.party.phone && <p>Phone: {bill.party.phone}</p>}
          {bill.party.gstin && <p>GSTIN: {bill.party.gstin}</p>}
        </div>
        <div className="text-right">
          <p className="text-xs font-semibold tracking-wide text-gray-500">TAX MODE</p>
          <p>
            {bill.tax_mode === "INTRA_STATE"
              ? "Intra-state (CGST + SGST)"
              : bill.tax_mode === "INTER_STATE"
                ? "Inter-state (IGST)"
                : "No tax"}
          </p>
        </div>
      </div>

      <table className="mt-4 w-full text-sm">
        <thead>
          <tr className="border-b text-left">
            <th className="py-2">Item</th>
            <th className="py-2">HSN/SAC</th>
            <th className="py-2 text-right">Qty</th>
            <th className="py-2 text-right">Rate</th>
            <th className="py-2 text-right">Discount</th>
            <th className="py-2 text-right">GST %</th>
            <th className="py-2 text-right">Amount</th>
          </tr>
        </thead>
        <tbody>
          {bill.items.map((line) => (
            <tr key={line.id} className="border-b">
              <td className="py-2">
                <div className="font-medium">{line.item_name}</div>
                {(line.item_code || line.description) && (
                  <div className="text-xs text-gray-500">
                    {[line.item_code, line.description].filter(Boolean).join(" · ")}
                  </div>
                )}
              </td>
              <td className="py-2">{line.hsn_sac || "-"}</td>
              <td className="py-2 text-right">
                {Number(line.quantity)} {line.unit_name}
              </td>
              <td className="py-2 text-right">{formatCurrency(line.rate)}</td>
              <td className="py-2 text-right">
                {Number(line.discount_amount) > 0 ? formatCurrency(line.discount_amount) : "-"}
              </td>
              <td className="py-2 text-right">{Number(line.gst_rate)}%</td>
              <td className="py-2 text-right font-medium">{formatCurrency(line.line_total)}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <div className="mt-4 flex justify-end">
        <div className="w-64 space-y-1 text-sm">
          <div className="flex justify-between">
            <span>Subtotal</span>
            <span>{formatCurrency(bill.subtotal)}</span>
          </div>
          {Number(bill.invoice_discount) > 0 && (
            <div className="flex justify-between">
              <span>Discount</span>
              <span>- {formatCurrency(bill.invoice_discount)}</span>
            </div>
          )}
          <div className="flex justify-between">
            <span>Taxable Amount</span>
            <span>{formatCurrency(bill.taxable_amount)}</span>
          </div>
          {Number(bill.cgst_amount) > 0 && (
            <div className="flex justify-between">
              <span>CGST</span>
              <span>{formatCurrency(bill.cgst_amount)}</span>
            </div>
          )}
          {Number(bill.sgst_amount) > 0 && (
            <div className="flex justify-between">
              <span>SGST</span>
              <span>{formatCurrency(bill.sgst_amount)}</span>
            </div>
          )}
          {Number(bill.igst_amount) > 0 && (
            <div className="flex justify-between">
              <span>IGST</span>
              <span>{formatCurrency(bill.igst_amount)}</span>
            </div>
          )}
          {Number(bill.round_off) !== 0 && (
            <div className="flex justify-between">
              <span>Round Off</span>
              <span>{formatCurrency(bill.round_off)}</span>
            </div>
          )}
          <div className="flex justify-between border-t pt-1 text-base font-bold">
            <span>Total</span>
            <span>{formatCurrency(bill.total_amount)}</span>
          </div>
        </div>
      </div>

      {(bill.notes || bill.terms_and_conditions) && (
        <div className="mt-6 space-y-3 border-t pt-4 text-sm">
          {bill.notes && (
            <div>
              <p className="text-xs font-semibold tracking-wide text-gray-500">NOTES</p>
              <p className="whitespace-pre-wrap">{bill.notes}</p>
            </div>
          )}
          {bill.terms_and_conditions && (
            <div>
              <p className="text-xs font-semibold tracking-wide text-gray-500">
                TERMS &amp; CONDITIONS
              </p>
              <p className="whitespace-pre-wrap">{bill.terms_and_conditions}</p>
            </div>
          )}
        </div>
      )}

      <p className="mt-8 text-center text-xs text-gray-400">
        This is a computer-generated purchase bill.
      </p>
    </div>
  );
}

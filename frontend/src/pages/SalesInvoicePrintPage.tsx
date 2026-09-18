import { useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import { Navigate, useParams } from "react-router";

import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { Button } from "@/components/ui/button";
import { toApiError } from "@/services/apiClient";
import { getInvoice } from "@/services/salesInvoiceService";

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
 * AppRoutes) so there's no sidebar/header/buttons in the printout. Opens in
 * a new tab from the invoice detail/list pages and triggers the browser
 * print dialog automatically. Intentionally shows invoice data only, no
 * company letterhead — the frontend has no company-profile endpoint yet
 * (see docs/SALES_INVOICE_MODULE.md); use "Download PDF" for the fully
 * branded document.
 */
export default function SalesInvoicePrintPage() {
  const { id } = useParams<{ id: string }>();
  const invoiceId = Number(id);

  const { data: invoice, isLoading, isError, error } = useQuery({
    queryKey: ["sales-invoices", "detail", invoiceId],
    queryFn: () => getInvoice(invoiceId),
    enabled: Number.isFinite(invoiceId),
  });

  useEffect(() => {
    if (invoice) {
      window.print();
    }
  }, [invoice]);

  if (!Number.isFinite(invoiceId)) {
    return <Navigate to="/sales/invoices" replace />;
  }

  if (isLoading) {
    return <LoadingState label="Preparing print view..." />;
  }

  if (isError || !invoice) {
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
          <h1 className="text-2xl font-bold">TAX INVOICE</h1>
          <p className="mt-1 text-sm">{invoice.invoice_number}</p>
        </div>
        <div className="text-right text-sm">
          <p>Invoice Date: {formatDateOnly(invoice.invoice_date)}</p>
          <p>Due Date: {formatDateOnly(invoice.due_date)}</p>
        </div>
      </div>

      <div className="mt-4 grid grid-cols-2 gap-4 border-b pb-4 text-sm">
        <div>
          <p className="text-xs font-semibold tracking-wide text-gray-500">BILL TO</p>
          <p className="font-medium">{invoice.party.name}</p>
          {invoice.party.billing_address && (
            <p className="whitespace-pre-wrap">{invoice.party.billing_address}</p>
          )}
          {invoice.party.phone && <p>Phone: {invoice.party.phone}</p>}
          {invoice.party.gstin && <p>GSTIN: {invoice.party.gstin}</p>}
        </div>
        <div className="text-right">
          <p className="text-xs font-semibold tracking-wide text-gray-500">TAX MODE</p>
          <p>
            {invoice.tax_mode === "INTRA_STATE"
              ? "Intra-state (CGST + SGST)"
              : invoice.tax_mode === "INTER_STATE"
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
          {invoice.items.map((line) => (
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
                {Number(line.quantity)} {line.unit}
              </td>
              <td className="py-2 text-right">{formatCurrency(line.rate)}</td>
              <td className="py-2 text-right">
                {Number(line.discount_amount) > 0 ? formatCurrency(line.discount_amount) : "-"}
              </td>
              <td className="py-2 text-right">{Number(line.gst_rate)}%</td>
              <td className="py-2 text-right font-medium">{formatCurrency(line.amount)}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <div className="mt-4 flex justify-end">
        <div className="w-64 space-y-1 text-sm">
          <div className="flex justify-between">
            <span>Subtotal</span>
            <span>{formatCurrency(invoice.subtotal)}</span>
          </div>
          {Number(invoice.discount_amount) > 0 && (
            <div className="flex justify-between">
              <span>Discount</span>
              <span>- {formatCurrency(invoice.discount_amount)}</span>
            </div>
          )}
          <div className="flex justify-between">
            <span>Taxable Amount</span>
            <span>{formatCurrency(invoice.taxable_amount)}</span>
          </div>
          {Number(invoice.cgst_amount) > 0 && (
            <div className="flex justify-between">
              <span>CGST</span>
              <span>{formatCurrency(invoice.cgst_amount)}</span>
            </div>
          )}
          {Number(invoice.sgst_amount) > 0 && (
            <div className="flex justify-between">
              <span>SGST</span>
              <span>{formatCurrency(invoice.sgst_amount)}</span>
            </div>
          )}
          {Number(invoice.igst_amount) > 0 && (
            <div className="flex justify-between">
              <span>IGST</span>
              <span>{formatCurrency(invoice.igst_amount)}</span>
            </div>
          )}
          <div className="flex justify-between border-t pt-1 text-base font-bold">
            <span>Grand Total</span>
            <span>{formatCurrency(invoice.grand_total)}</span>
          </div>
        </div>
      </div>

      {(invoice.notes || invoice.terms_and_conditions) && (
        <div className="mt-6 space-y-3 border-t pt-4 text-sm">
          {invoice.notes && (
            <div>
              <p className="text-xs font-semibold tracking-wide text-gray-500">NOTES</p>
              <p className="whitespace-pre-wrap">{invoice.notes}</p>
            </div>
          )}
          {invoice.terms_and_conditions && (
            <div>
              <p className="text-xs font-semibold tracking-wide text-gray-500">
                TERMS &amp; CONDITIONS
              </p>
              <p className="whitespace-pre-wrap">{invoice.terms_and_conditions}</p>
            </div>
          )}
        </div>
      )}

      <p className="mt-8 text-center text-xs text-gray-400">
        This is a computer-generated invoice.
      </p>
    </div>
  );
}

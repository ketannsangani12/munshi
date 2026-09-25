import { useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import { Navigate, useParams } from "react-router";

import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { Button } from "@/components/ui/button";
import { toApiError } from "@/services/apiClient";
import { getCreditNote } from "@/services/creditNoteService";
import { CREDIT_NOTE_REASON_LABELS } from "@/types/creditNote";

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
 * pages/PurchaseBillPrintPage.tsx.
 */
export default function CreditNotePrintPage() {
  const { id } = useParams<{ id: string }>();
  const creditNoteId = Number(id);

  const {
    data: creditNote,
    isLoading,
    isError,
    error,
  } = useQuery({
    queryKey: ["credit-notes", "detail", creditNoteId],
    queryFn: () => getCreditNote(creditNoteId),
    enabled: Number.isFinite(creditNoteId),
  });

  useEffect(() => {
    if (creditNote) {
      window.print();
    }
  }, [creditNote]);

  if (!Number.isFinite(creditNoteId)) {
    return <Navigate to="/credit-notes" replace />;
  }

  if (isLoading) {
    return <LoadingState label="Preparing print view..." />;
  }

  if (isError || !creditNote) {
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
          <h1 className="text-2xl font-bold">CREDIT NOTE</h1>
          <p className="mt-1 text-sm">{creditNote.credit_note_number}</p>
        </div>
        <div className="text-right text-sm">
          <p>Credit Note Date: {formatDateOnly(creditNote.credit_note_date)}</p>
          <p>Against Invoice: {creditNote.sales_invoice.invoice_number}</p>
          <p>Reason: {CREDIT_NOTE_REASON_LABELS[creditNote.reason]}</p>
        </div>
      </div>

      <div className="mt-4 grid grid-cols-2 gap-4 border-b pb-4 text-sm">
        <div>
          <p className="text-xs font-semibold tracking-wide text-gray-500">CUSTOMER</p>
          <p className="font-medium">{creditNote.party.name}</p>
          {creditNote.party.billing_address && (
            <p className="whitespace-pre-wrap">{creditNote.party.billing_address}</p>
          )}
          {creditNote.party.phone && <p>Phone: {creditNote.party.phone}</p>}
          {creditNote.party.gstin && <p>GSTIN: {creditNote.party.gstin}</p>}
        </div>
        <div className="text-right">
          <p className="text-xs font-semibold tracking-wide text-gray-500">TAX MODE</p>
          <p>
            {creditNote.tax_mode === "INTRA_STATE"
              ? "Intra-state (CGST + SGST)"
              : creditNote.tax_mode === "INTER_STATE"
                ? "Inter-state (IGST)"
                : "No tax"}
          </p>
        </div>
      </div>

      {creditNote.description && (
        <div className="mt-4 border-b pb-4 text-sm">
          <p className="text-xs font-semibold tracking-wide text-gray-500">DESCRIPTION</p>
          <p className="whitespace-pre-wrap">{creditNote.description}</p>
        </div>
      )}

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
          {creditNote.items.map((line) => (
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
            <span>{formatCurrency(creditNote.subtotal)}</span>
          </div>
          {Number(creditNote.invoice_discount) > 0 && (
            <div className="flex justify-between">
              <span>Discount</span>
              <span>- {formatCurrency(creditNote.invoice_discount)}</span>
            </div>
          )}
          <div className="flex justify-between">
            <span>Taxable Amount</span>
            <span>{formatCurrency(creditNote.taxable_amount)}</span>
          </div>
          {Number(creditNote.cgst_amount) > 0 && (
            <div className="flex justify-between">
              <span>CGST</span>
              <span>{formatCurrency(creditNote.cgst_amount)}</span>
            </div>
          )}
          {Number(creditNote.sgst_amount) > 0 && (
            <div className="flex justify-between">
              <span>SGST</span>
              <span>{formatCurrency(creditNote.sgst_amount)}</span>
            </div>
          )}
          {Number(creditNote.igst_amount) > 0 && (
            <div className="flex justify-between">
              <span>IGST</span>
              <span>{formatCurrency(creditNote.igst_amount)}</span>
            </div>
          )}
          {Number(creditNote.round_off) !== 0 && (
            <div className="flex justify-between">
              <span>Round Off</span>
              <span>{formatCurrency(creditNote.round_off)}</span>
            </div>
          )}
          <div className="flex justify-between border-t pt-1 text-base font-bold">
            <span>Total</span>
            <span>{formatCurrency(creditNote.total_amount)}</span>
          </div>
          <div className="flex justify-between">
            <span>Adjusted</span>
            <span>{formatCurrency(creditNote.adjusted_amount)}</span>
          </div>
          <div className="flex justify-between font-bold">
            <span>Remaining Credit</span>
            <span>{formatCurrency(creditNote.remaining_amount)}</span>
          </div>
        </div>
      </div>

      {(creditNote.notes || creditNote.terms_and_conditions) && (
        <div className="mt-6 space-y-3 border-t pt-4 text-sm">
          {creditNote.notes && (
            <div>
              <p className="text-xs font-semibold tracking-wide text-gray-500">NOTES</p>
              <p className="whitespace-pre-wrap">{creditNote.notes}</p>
            </div>
          )}
          {creditNote.terms_and_conditions && (
            <div>
              <p className="text-xs font-semibold tracking-wide text-gray-500">
                TERMS &amp; CONDITIONS
              </p>
              <p className="whitespace-pre-wrap">{creditNote.terms_and_conditions}</p>
            </div>
          )}
        </div>
      )}

      <p className="mt-8 text-center text-xs text-gray-400">
        This is a computer-generated credit note.
      </p>
    </div>
  );
}

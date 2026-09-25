import { useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import { Navigate, useParams } from "react-router";

import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { Button } from "@/components/ui/button";
import { toApiError } from "@/services/apiClient";
import { getDebitNote } from "@/services/debitNoteService";
import { DEBIT_NOTE_REASON_LABELS } from "@/types/debitNote";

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
 * pages/CreditNotePrintPage.tsx.
 */
export default function DebitNotePrintPage() {
  const { id } = useParams<{ id: string }>();
  const debitNoteId = Number(id);

  const {
    data: debitNote,
    isLoading,
    isError,
    error,
  } = useQuery({
    queryKey: ["debit-notes", "detail", debitNoteId],
    queryFn: () => getDebitNote(debitNoteId),
    enabled: Number.isFinite(debitNoteId),
  });

  useEffect(() => {
    if (debitNote) {
      window.print();
    }
  }, [debitNote]);

  if (!Number.isFinite(debitNoteId)) {
    return <Navigate to="/debit-notes" replace />;
  }

  if (isLoading) {
    return <LoadingState label="Preparing print view..." />;
  }

  if (isError || !debitNote) {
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
          <h1 className="text-2xl font-bold">DEBIT NOTE</h1>
          <p className="mt-1 text-sm">{debitNote.debit_note_number}</p>
        </div>
        <div className="text-right text-sm">
          <p>Debit Note Date: {formatDateOnly(debitNote.debit_note_date)}</p>
          <p>Against Bill: {debitNote.purchase_bill.bill_number}</p>
          <p>Reason: {DEBIT_NOTE_REASON_LABELS[debitNote.reason]}</p>
        </div>
      </div>

      <div className="mt-4 grid grid-cols-2 gap-4 border-b pb-4 text-sm">
        <div>
          <p className="text-xs font-semibold tracking-wide text-gray-500">SUPPLIER</p>
          <p className="font-medium">{debitNote.party.name}</p>
          {debitNote.party.billing_address && (
            <p className="whitespace-pre-wrap">{debitNote.party.billing_address}</p>
          )}
          {debitNote.party.phone && <p>Phone: {debitNote.party.phone}</p>}
          {debitNote.party.gstin && <p>GSTIN: {debitNote.party.gstin}</p>}
        </div>
        <div className="text-right">
          <p className="text-xs font-semibold tracking-wide text-gray-500">TAX MODE</p>
          <p>
            {debitNote.tax_mode === "INTRA_STATE"
              ? "Intra-state (CGST + SGST)"
              : debitNote.tax_mode === "INTER_STATE"
                ? "Inter-state (IGST)"
                : "No tax"}
          </p>
        </div>
      </div>

      {debitNote.description && (
        <div className="mt-4 border-b pb-4 text-sm">
          <p className="text-xs font-semibold tracking-wide text-gray-500">DESCRIPTION</p>
          <p className="whitespace-pre-wrap">{debitNote.description}</p>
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
          {debitNote.items.map((line) => (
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
            <span>{formatCurrency(debitNote.subtotal)}</span>
          </div>
          {Number(debitNote.invoice_discount) > 0 && (
            <div className="flex justify-between">
              <span>Discount</span>
              <span>- {formatCurrency(debitNote.invoice_discount)}</span>
            </div>
          )}
          <div className="flex justify-between">
            <span>Taxable Amount</span>
            <span>{formatCurrency(debitNote.taxable_amount)}</span>
          </div>
          {Number(debitNote.cgst_amount) > 0 && (
            <div className="flex justify-between">
              <span>CGST</span>
              <span>{formatCurrency(debitNote.cgst_amount)}</span>
            </div>
          )}
          {Number(debitNote.sgst_amount) > 0 && (
            <div className="flex justify-between">
              <span>SGST</span>
              <span>{formatCurrency(debitNote.sgst_amount)}</span>
            </div>
          )}
          {Number(debitNote.igst_amount) > 0 && (
            <div className="flex justify-between">
              <span>IGST</span>
              <span>{formatCurrency(debitNote.igst_amount)}</span>
            </div>
          )}
          {Number(debitNote.round_off) !== 0 && (
            <div className="flex justify-between">
              <span>Round Off</span>
              <span>{formatCurrency(debitNote.round_off)}</span>
            </div>
          )}
          <div className="flex justify-between border-t pt-1 text-base font-bold">
            <span>Total</span>
            <span>{formatCurrency(debitNote.total_amount)}</span>
          </div>
          <div className="flex justify-between">
            <span>Adjusted</span>
            <span>{formatCurrency(debitNote.adjusted_amount)}</span>
          </div>
          <div className="flex justify-between font-bold">
            <span>Remaining</span>
            <span>{formatCurrency(debitNote.remaining_amount)}</span>
          </div>
        </div>
      </div>

      {(debitNote.notes || debitNote.terms_and_conditions) && (
        <div className="mt-6 space-y-3 border-t pt-4 text-sm">
          {debitNote.notes && (
            <div>
              <p className="text-xs font-semibold tracking-wide text-gray-500">NOTES</p>
              <p className="whitespace-pre-wrap">{debitNote.notes}</p>
            </div>
          )}
          {debitNote.terms_and_conditions && (
            <div>
              <p className="text-xs font-semibold tracking-wide text-gray-500">
                TERMS &amp; CONDITIONS
              </p>
              <p className="whitespace-pre-wrap">{debitNote.terms_and_conditions}</p>
            </div>
          )}
        </div>
      )}

      <p className="mt-8 text-center text-xs text-gray-400">
        This is a computer-generated debit note.
      </p>
    </div>
  );
}

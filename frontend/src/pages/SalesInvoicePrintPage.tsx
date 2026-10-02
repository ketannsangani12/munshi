import { useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import { Printer } from "lucide-react";
import { Navigate, useParams } from "react-router";

import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { Button } from "@/components/ui/button";
import { amountInWords } from "@/lib/amount-in-words";
import { toApiError } from "@/services/apiClient";
import { getInvoice } from "@/services/salesInvoiceService";

function formatCurrency(amount: string): string {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
    minimumFractionDigits: 2,
  }).format(Number(amount));
}

/** "2026-09-25" → "25/09/2026", read straight from the ISO date (no timezone shift). */
function formatDate(iso: string): string {
  const [year, month, day] = iso.slice(0, 10).split("-");
  return `${day}/${month}/${year}`;
}

const TAX_MODE_LABELS: Record<string, string> = {
  INTRA_STATE: "Intra-state (CGST + SGST)",
  INTER_STATE: "Inter-state (IGST)",
  NO_TAX: "No tax",
};

/**
 * Standalone, chrome-free print view — rendered outside AppLayout (see
 * AppRoutes) so there's no sidebar/header in the printout. Opens in a new
 * tab from the invoice detail/list pages and triggers the browser print
 * dialog automatically. The seller letterhead comes from the invoice
 * detail response's ``company`` block (the invoice's own company).
 */
export default function SalesInvoicePrintPage() {
  const { id } = useParams<{ id: string }>();
  const invoiceId = Number(id);

  const {
    data: invoice,
    isLoading,
    isError,
    error,
  } = useQuery({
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

  const { company, party } = invoice;
  const hasDiscount = invoice.items.some((line) => Number(line.discount_amount) > 0);
  const isPaid = invoice.status === "PAID";
  const taxRows = [
    { label: "CGST", value: invoice.cgst_amount },
    { label: "SGST", value: invoice.sgst_amount },
    { label: "IGST", value: invoice.igst_amount },
  ].filter((row) => Number(row.value) > 0);

  return (
    <div className="min-h-svh bg-slate-100 py-8 print:min-h-0 print:bg-white print:py-0">
      {/* Print backgrounds exactly as shown; A4 with a modest margin. */}
      <style>
        {`@media print { @page { size: A4; margin: 10mm; } html, body { background: #fff !important; } }
          .invoice-sheet, .invoice-sheet * { -webkit-print-color-adjust: exact; print-color-adjust: exact; }`}
      </style>

      <div className="mx-auto mb-4 flex max-w-[210mm] justify-end px-4 print:hidden">
        <Button onClick={() => window.print()}>
          <Printer className="size-4" />
          Print
        </Button>
      </div>

      <article className="invoice-sheet relative mx-auto max-w-[210mm] overflow-hidden bg-white text-slate-800 shadow-lg print:max-w-none print:shadow-none">
        {/* Brand band */}
        <div className="h-2 bg-gradient-to-r from-indigo-700 via-blue-600 to-sky-500" />

        <div className="space-y-6 px-10 py-7 print:space-y-4 print:px-2 print:py-4">
          {/* Letterhead */}
          <header className="flex items-start justify-between gap-6">
            <div className="flex min-w-0 items-start gap-4">
              {company.logo_url && (
                <img
                  src={company.logo_url}
                  alt={`${company.name} logo`}
                  className="size-20 shrink-0 rounded-lg object-contain print:size-16"
                />
              )}
              <div className="min-w-0">
                <h1 className="text-2xl font-bold tracking-tight text-slate-900">{company.name}</h1>
                {company.address && (
                  <p className="mt-1 max-w-sm text-sm leading-snug whitespace-pre-line text-slate-600">
                    {company.address}
                    {company.pincode && !company.address.includes(company.pincode)
                      ? ` - ${company.pincode}`
                      : ""}
                  </p>
                )}
                <div className="mt-1 flex flex-wrap gap-x-4 text-sm text-slate-600">
                  {company.phone && <span>Phone: {company.phone}</span>}
                  {company.email && <span>Email: {company.email}</span>}
                  {company.state && <span>State: {company.state}</span>}
                </div>
                {company.gstin && (
                  <p className="mt-1 text-sm font-semibold text-slate-700">
                    GSTIN: {company.gstin}
                  </p>
                )}
                {company.additional_fields.length > 0 && (
                  <div className="mt-1 flex flex-wrap gap-x-4 text-sm text-slate-600">
                    {company.additional_fields.map((field) => (
                      <span key={field.label}>
                        {field.label}: {field.value}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            </div>
            <div className="shrink-0 text-right">
              <p className="text-3xl font-extrabold tracking-wide text-indigo-700">TAX INVOICE</p>
              <p className="mt-1 text-xs font-medium tracking-wider text-slate-400 uppercase">
                Original for Recipient
              </p>
              {isPaid && (
                <span className="mt-3 inline-block -rotate-6 rounded-md border-2 border-emerald-600 px-3 py-0.5 text-sm font-extrabold tracking-widest text-emerald-600">
                  PAID
                </span>
              )}
            </div>
          </header>

          {/* Invoice meta strip */}
          <dl className="grid grid-cols-4 overflow-hidden rounded-lg border border-indigo-100 bg-indigo-50/60 text-sm">
            {[
              ["Invoice No.", invoice.invoice_number],
              ["Invoice Date", formatDate(invoice.invoice_date)],
              ["Due Date", formatDate(invoice.due_date)],
              ["Payment Terms", invoice.payment_term_name || "—"],
            ].map(([label, value], index) => (
              <div
                key={label}
                className={index > 0 ? "border-l border-indigo-100 px-4 py-3" : "px-4 py-3"}
              >
                <dt className="text-xs font-medium tracking-wide text-indigo-500 uppercase">
                  {label}
                </dt>
                <dd className="mt-0.5 font-semibold text-slate-900">{value}</dd>
              </div>
            ))}
          </dl>

          {/* Parties */}
          <section className="grid grid-cols-2 gap-6">
            <div className="rounded-lg border border-slate-200 p-4">
              <p className="text-xs font-semibold tracking-wider text-slate-400 uppercase">
                Bill To
              </p>
              <p className="mt-1 text-base font-semibold text-slate-900">{party.name}</p>
              {party.billing_address && (
                <p className="mt-1 text-sm leading-relaxed whitespace-pre-line text-slate-600">
                  {party.billing_address}
                </p>
              )}
              {party.phone && <p className="mt-1 text-sm text-slate-600">Phone: {party.phone}</p>}
              {party.gstin && (
                <p className="mt-1 text-sm font-medium text-slate-700">GSTIN: {party.gstin}</p>
              )}
            </div>
            <div className="rounded-lg border border-slate-200 p-4">
              <p className="text-xs font-semibold tracking-wider text-slate-400 uppercase">
                Supply Details
              </p>
              <dl className="mt-1 space-y-1 text-sm">
                <div className="flex justify-between gap-4">
                  <dt className="text-slate-500">Tax Type</dt>
                  <dd className="text-right font-medium text-slate-800">
                    {TAX_MODE_LABELS[invoice.tax_mode] ?? invoice.tax_mode}
                  </dd>
                </div>
                {company.state && (
                  <div className="flex justify-between gap-4">
                    <dt className="text-slate-500">Supplier State</dt>
                    <dd className="text-right font-medium text-slate-800">{company.state}</dd>
                  </div>
                )}
                <div className="flex justify-between gap-4">
                  <dt className="text-slate-500">Items</dt>
                  <dd className="text-right font-medium text-slate-800">{invoice.items.length}</dd>
                </div>
              </dl>
            </div>
          </section>

          {/* Items */}
          <table className="w-full overflow-hidden rounded-lg text-sm">
            <thead>
              <tr className="bg-indigo-700 text-left text-xs tracking-wide text-white uppercase">
                <th className="w-10 rounded-tl-lg px-3 py-2.5 text-center">#</th>
                <th className="px-3 py-2.5">Item</th>
                <th className="px-3 py-2.5">HSN/SAC</th>
                <th className="px-3 py-2.5 text-right">Qty</th>
                <th className="px-3 py-2.5 text-right">Rate</th>
                {hasDiscount && <th className="px-3 py-2.5 text-right">Discount</th>}
                <th className="px-3 py-2.5 text-right">GST</th>
                <th className="rounded-tr-lg px-3 py-2.5 text-right">Amount</th>
              </tr>
            </thead>
            <tbody>
              {invoice.items.map((line, index) => (
                <tr
                  key={line.id}
                  className={`border-b border-slate-100 align-top ${index % 2 ? "bg-slate-50" : ""}`}
                  style={{ breakInside: "avoid" }}
                >
                  <td className="px-3 py-2.5 text-center text-slate-400">{index + 1}</td>
                  <td className="px-3 py-2.5">
                    <div className="font-medium text-slate-900">{line.item_name}</div>
                    {(line.item_code || line.description) && (
                      <div className="text-xs text-slate-500">
                        {[line.item_code, line.description].filter(Boolean).join(" · ")}
                      </div>
                    )}
                  </td>
                  <td className="px-3 py-2.5 text-slate-600">{line.hsn_sac || "—"}</td>
                  <td className="px-3 py-2.5 text-right whitespace-nowrap tabular-nums">
                    {Number(line.quantity)} {line.unit}
                  </td>
                  <td className="px-3 py-2.5 text-right whitespace-nowrap tabular-nums">
                    {formatCurrency(line.rate)}
                  </td>
                  {hasDiscount && (
                    <td className="px-3 py-2.5 text-right whitespace-nowrap tabular-nums">
                      {Number(line.discount_amount) > 0
                        ? formatCurrency(line.discount_amount)
                        : "—"}
                    </td>
                  )}
                  <td className="px-3 py-2.5 text-right tabular-nums">{Number(line.gst_rate)}%</td>
                  <td className="px-3 py-2.5 text-right font-semibold whitespace-nowrap text-slate-900 tabular-nums">
                    {formatCurrency(line.amount)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>

          {/* Words + totals */}
          <section className="grid grid-cols-[1fr_18rem] gap-8" style={{ breakInside: "avoid" }}>
            <div className="space-y-4">
              <div className="rounded-lg bg-slate-50 p-4">
                <p className="text-xs font-semibold tracking-wider text-slate-400 uppercase">
                  Amount in Words
                </p>
                <p className="mt-1 text-sm font-medium text-slate-800">
                  {amountInWords(invoice.grand_total)}
                </p>
              </div>
              {invoice.notes && (
                <div>
                  <p className="text-xs font-semibold tracking-wider text-slate-400 uppercase">
                    Notes
                  </p>
                  <p className="mt-1 text-sm whitespace-pre-wrap text-slate-600">{invoice.notes}</p>
                </div>
              )}
              {invoice.terms_and_conditions && (
                <div>
                  <p className="text-xs font-semibold tracking-wider text-slate-400 uppercase">
                    Terms &amp; Conditions
                  </p>
                  <p className="mt-1 text-sm whitespace-pre-wrap text-slate-600">
                    {invoice.terms_and_conditions}
                  </p>
                </div>
              )}
            </div>

            <div className="overflow-hidden rounded-lg border border-slate-200 text-sm">
              <div className="space-y-1.5 p-4">
                <TotalRow label="Subtotal" value={formatCurrency(invoice.subtotal)} />
                {Number(invoice.discount_amount) > 0 && (
                  <TotalRow
                    label="Discount"
                    value={`− ${formatCurrency(invoice.discount_amount)}`}
                  />
                )}
                <TotalRow label="Taxable Amount" value={formatCurrency(invoice.taxable_amount)} />
                {taxRows.map((row) => (
                  <TotalRow key={row.label} label={row.label} value={formatCurrency(row.value)} />
                ))}
              </div>
              <div className="flex items-center justify-between bg-indigo-700 px-4 py-3 text-white">
                <span className="font-semibold">Grand Total</span>
                <span className="text-lg font-bold tabular-nums">
                  {formatCurrency(invoice.grand_total)}
                </span>
              </div>
              {(Number(invoice.paid_amount) > 0 || Number(invoice.credited_amount) > 0) && (
                <div className="space-y-1.5 border-t border-slate-200 p-4">
                  {Number(invoice.paid_amount) > 0 && (
                    <TotalRow label="Received" value={formatCurrency(invoice.paid_amount)} />
                  )}
                  {Number(invoice.credited_amount) > 0 && (
                    <TotalRow
                      label="Credit Notes"
                      value={formatCurrency(invoice.credited_amount)}
                    />
                  )}
                  <div className="flex justify-between border-t border-dashed border-slate-200 pt-1.5 font-semibold text-slate-900">
                    <span>Balance Due</span>
                    <span className="tabular-nums">{formatCurrency(invoice.balance_amount)}</span>
                  </div>
                </div>
              )}
            </div>
          </section>

          {/* Signature */}
          <footer
            className="flex items-end justify-between gap-6 pt-4 print:pt-0"
            style={{ breakInside: "avoid" }}
          >
            <div>
              <p className="text-sm text-slate-500">Thank you for your business!</p>
              <p className="mt-1 text-xs text-slate-400">This is a computer-generated invoice.</p>
            </div>
            <div className="w-56 text-center">
              <p className="text-sm font-semibold text-slate-800">For {company.name}</p>
              {company.signature_url ? (
                <img
                  src={company.signature_url}
                  alt="Authorised signature"
                  className="mx-auto mt-1 h-12 max-w-full object-contain mix-blend-multiply"
                />
              ) : (
                <div className="h-10" />
              )}
              <div className="border-t border-slate-300 pt-1 text-xs text-slate-500">
                Authorised Signatory
              </div>
            </div>
          </footer>
        </div>
      </article>
    </div>
  );
}

function TotalRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex justify-between gap-4 text-slate-600">
      <span>{label}</span>
      <span className="font-medium text-slate-800 tabular-nums">{value}</span>
    </div>
  );
}

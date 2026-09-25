import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Ban, CheckCircle2, Copy, Download, Pencil, Printer, Trash2 } from "lucide-react";
import { Navigate, useNavigate, useParams } from "react-router";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Separator } from "@/components/ui/separator";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { PaymentModeBadge } from "@/features/payments/PaymentModeBadge";
import { PaymentStatusBadge } from "@/features/payments/PaymentStatusBadge";
import { InvoiceStatusBadge } from "@/features/sales/InvoiceStatusBadge";
import { toApiError } from "@/services/apiClient";
import {
  cancelInvoice,
  deleteInvoice,
  downloadInvoicePdf,
  duplicateInvoice,
  finalizeInvoice,
  getInvoice,
} from "@/services/salesInvoiceService";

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

function formatDateTime(iso: string): string {
  return new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeStyle: "short" }).format(
    new Date(iso),
  );
}

interface InfoFieldProps {
  label: string;
  value?: string;
}

function InfoField({ label, value }: InfoFieldProps) {
  return (
    <div>
      <p className="text-muted-foreground text-xs">{label}</p>
      <p className="text-foreground text-sm">{value || "—"}</p>
    </div>
  );
}

type ConfirmAction = "finalize" | "cancel" | "delete" | null;

export default function SalesInvoiceDetailPage() {
  const { id } = useParams<{ id: string }>();
  const invoiceId = Number(id);
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [confirmAction, setConfirmAction] = useState<ConfirmAction>(null);
  const [isDownloading, setIsDownloading] = useState(false);

  const {
    data: invoice,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ["sales-invoices", "detail", invoiceId],
    queryFn: () => getInvoice(invoiceId),
    enabled: Number.isFinite(invoiceId),
  });

  const invalidate = () => void queryClient.invalidateQueries({ queryKey: ["sales-invoices"] });

  const finalizeMutation = useMutation({
    mutationFn: () => finalizeInvoice(invoiceId),
    onSuccess: () => {
      toast.success("Invoice finalized successfully.");
      invalidate();
      setConfirmAction(null);
    },
    onError: (mutationError) => {
      toast.error(toApiError(mutationError).message);
      setConfirmAction(null);
    },
  });

  const cancelMutation = useMutation({
    mutationFn: () => cancelInvoice(invoiceId),
    onSuccess: () => {
      toast.success("Invoice cancelled.");
      invalidate();
      setConfirmAction(null);
    },
    onError: (mutationError) => {
      toast.error(toApiError(mutationError).message);
      setConfirmAction(null);
    },
  });

  const deleteMutation = useMutation({
    mutationFn: () => deleteInvoice(invoiceId),
    onSuccess: () => {
      toast.success("Draft invoice deleted.");
      invalidate();
      navigate("/sales/invoices");
    },
    onError: (mutationError) => {
      toast.error(toApiError(mutationError).message);
      setConfirmAction(null);
    },
  });

  const duplicateMutation = useMutation({
    mutationFn: () => duplicateInvoice(invoiceId),
    onSuccess: (newInvoice) => {
      toast.success(`Duplicated as draft ${newInvoice.invoice_number}.`);
      invalidate();
      navigate(`/sales/invoices/${newInvoice.id}/edit`);
    },
    onError: (mutationError) => {
      toast.error(toApiError(mutationError).message);
    },
  });

  const handleDownloadPdf = async () => {
    if (!invoice) return;
    setIsDownloading(true);
    try {
      await downloadInvoicePdf(invoice.id, invoice.invoice_number);
    } catch (downloadError) {
      toast.error(toApiError(downloadError).message);
    } finally {
      setIsDownloading(false);
    }
  };

  if (!Number.isFinite(invoiceId)) {
    return <Navigate to="/sales/invoices" replace />;
  }

  if (isLoading) {
    return <LoadingState label="Loading invoice..." />;
  }

  if (isError || !invoice) {
    return <ErrorState message={toApiError(error).message} onRetry={() => void refetch()} />;
  }

  const isDraft = invoice.status === "DRAFT";
  const isCancelled = invoice.status === "CANCELLED";
  const canCancel = !isDraft && !isCancelled;

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="space-y-2">
          <h1 className="text-foreground text-2xl font-semibold tracking-tight">
            {invoice.invoice_number}
          </h1>
          <div className="flex items-center gap-2">
            <InvoiceStatusBadge status={invoice.status} />
            <span className="text-muted-foreground text-sm">{invoice.party.name}</span>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="outline"
            onClick={() => window.open(`/sales/invoices/${invoice.id}/print`, "_blank")}
          >
            <Printer className="size-4" />
            Print
          </Button>
          <Button variant="outline" disabled={isDownloading} onClick={handleDownloadPdf}>
            <Download className="size-4" />
            Download PDF
          </Button>
          <Button
            variant="outline"
            disabled={duplicateMutation.isPending}
            onClick={() => duplicateMutation.mutate()}
          >
            <Copy className="size-4" />
            Duplicate
          </Button>
          {isDraft && (
            <>
              <Button
                variant="outline"
                onClick={() => navigate(`/sales/invoices/${invoice.id}/edit`)}
              >
                <Pencil className="size-4" />
                Edit
              </Button>
              <Button onClick={() => setConfirmAction("finalize")}>
                <CheckCircle2 className="size-4" />
                Finalize
              </Button>
              <Button variant="destructive" onClick={() => setConfirmAction("delete")}>
                <Trash2 className="size-4" />
                Delete
              </Button>
            </>
          )}
          {canCancel && (
            <Button variant="destructive" onClick={() => setConfirmAction("cancel")}>
              <Ban className="size-4" />
              Cancel Invoice
            </Button>
          )}
        </div>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Invoice Information</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <InfoField label="Customer" value={invoice.party.name} />
          <InfoField label="Customer GSTIN" value={invoice.party.gstin} />
          <InfoField label="Invoice Date" value={formatDateOnly(invoice.invoice_date)} />
          <InfoField label="Payment Terms" value={invoice.payment_term_name} />
          <InfoField label="Due Date" value={formatDateOnly(invoice.due_date)} />
          <InfoField
            label="Tax Mode"
            value={
              invoice.tax_mode === "INTRA_STATE"
                ? "Intra-state (CGST + SGST)"
                : invoice.tax_mode === "INTER_STATE"
                  ? "Inter-state (IGST)"
                  : "No tax"
            }
          />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Items</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="overflow-x-auto rounded-lg border">
            <Table className="min-w-[880px]">
              <TableHeader>
                <TableRow>
                  <TableHead>Item</TableHead>
                  <TableHead>HSN/SAC</TableHead>
                  <TableHead>Qty</TableHead>
                  <TableHead>Rate</TableHead>
                  <TableHead>Discount</TableHead>
                  <TableHead>GST %</TableHead>
                  <TableHead className="text-right">Amount</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {invoice.items.map((line) => (
                  <TableRow key={line.id}>
                    <TableCell>
                      <div className="font-medium">{line.item_name}</div>
                      {(line.item_code || line.description) && (
                        <div className="text-muted-foreground text-xs">
                          {[line.item_code, line.description].filter(Boolean).join(" · ")}
                        </div>
                      )}
                    </TableCell>
                    <TableCell>{line.hsn_sac || "—"}</TableCell>
                    <TableCell>
                      {Number(line.quantity)} {line.unit}
                    </TableCell>
                    <TableCell>{formatCurrency(line.rate)}</TableCell>
                    <TableCell>
                      {Number(line.discount_amount) > 0
                        ? formatCurrency(line.discount_amount)
                        : "—"}
                    </TableCell>
                    <TableCell>{Number(line.gst_rate)}%</TableCell>
                    <TableCell className="text-right font-medium">
                      {formatCurrency(line.amount)}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Summary</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-6 sm:grid-cols-2">
          <div className="space-y-1.5 text-sm">
            <div className="flex items-center justify-between">
              <span className="text-muted-foreground">Subtotal</span>
              <span>{formatCurrency(invoice.subtotal)}</span>
            </div>
            {Number(invoice.discount_amount) > 0 && (
              <div className="flex items-center justify-between">
                <span className="text-muted-foreground">Discount</span>
                <span>- {formatCurrency(invoice.discount_amount)}</span>
              </div>
            )}
            <div className="flex items-center justify-between">
              <span className="text-muted-foreground">Taxable Amount</span>
              <span>{formatCurrency(invoice.taxable_amount)}</span>
            </div>
            {Number(invoice.cgst_amount) > 0 && (
              <div className="flex items-center justify-between">
                <span className="text-muted-foreground">CGST</span>
                <span>{formatCurrency(invoice.cgst_amount)}</span>
              </div>
            )}
            {Number(invoice.sgst_amount) > 0 && (
              <div className="flex items-center justify-between">
                <span className="text-muted-foreground">SGST</span>
                <span>{formatCurrency(invoice.sgst_amount)}</span>
              </div>
            )}
            {Number(invoice.igst_amount) > 0 && (
              <div className="flex items-center justify-between">
                <span className="text-muted-foreground">IGST</span>
                <span>{formatCurrency(invoice.igst_amount)}</span>
              </div>
            )}
            <div className="flex items-center justify-between border-t pt-1.5 text-base font-semibold">
              <span>Grand Total</span>
              <span>{formatCurrency(invoice.grand_total)}</span>
            </div>
          </div>
          <div className="space-y-1.5 text-sm">
            <div className="flex items-center justify-between">
              <span className="text-muted-foreground">Paid Amount</span>
              <span>{formatCurrency(invoice.paid_amount)}</span>
            </div>
            {Number(invoice.credited_amount) > 0 && (
              <div className="flex items-center justify-between">
                <span className="text-muted-foreground">Credit Notes</span>
                <span>{formatCurrency(invoice.credited_amount)}</span>
              </div>
            )}
            <div className="flex items-center justify-between text-base font-semibold">
              <span>Balance Due</span>
              <span>{formatCurrency(invoice.balance_amount)}</span>
            </div>
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Payment History</CardTitle>
        </CardHeader>
        <CardContent>
          {invoice.payment_history.length === 0 ? (
            <p className="text-muted-foreground text-sm">
              No payments received against this invoice yet.
            </p>
          ) : (
            <div className="overflow-x-auto rounded-lg border">
              <Table className="min-w-[720px]">
                <TableHeader>
                  <TableRow>
                    <TableHead>Payment No</TableHead>
                    <TableHead>Date</TableHead>
                    <TableHead>Mode</TableHead>
                    <TableHead>Reference</TableHead>
                    <TableHead>Status</TableHead>
                    <TableHead className="text-right">Amount</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {invoice.payment_history.map((entry) => (
                    <TableRow
                      key={entry.payment_id}
                      className="cursor-pointer"
                      onClick={() => navigate(`/payments/in/${entry.payment_id}`)}
                    >
                      <TableCell className="font-medium">{entry.payment_number}</TableCell>
                      <TableCell>{formatDateOnly(entry.payment_date)}</TableCell>
                      <TableCell>
                        <PaymentModeBadge mode={entry.payment_mode} />
                      </TableCell>
                      <TableCell>{entry.reference_number || "—"}</TableCell>
                      <TableCell>
                        <PaymentStatusBadge status={entry.payment_status} />
                      </TableCell>
                      <TableCell className="text-right font-medium">
                        {formatCurrency(entry.amount)}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          )}
        </CardContent>
      </Card>

      {(invoice.notes || invoice.terms_and_conditions) && (
        <Card>
          <CardHeader>
            <CardTitle>Notes &amp; Terms</CardTitle>
          </CardHeader>
          <CardContent className="grid gap-4 sm:grid-cols-2">
            <InfoField label="Notes" value={invoice.notes} />
            <InfoField label="Terms & Conditions" value={invoice.terms_and_conditions} />
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader>
          <CardTitle>Metadata</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <InfoField label="Created By" value={invoice.created_by_name} />
            <InfoField label="Created" value={formatDateTime(invoice.created_at)} />
            <InfoField label="Last Updated" value={formatDateTime(invoice.updated_at)} />
          </div>
          <Separator className="my-4" />
          <p className="text-muted-foreground text-xs">
            {isDraft
              ? "This invoice is a draft — it can still be freely edited or deleted."
              : "This invoice is finalized — its number and line items are locked. Use Duplicate to create an editable copy, or Cancel to void it."}
          </p>
        </CardContent>
      </Card>

      <ConfirmDialog
        open={confirmAction === "finalize"}
        onOpenChange={(open) => !open && setConfirmAction(null)}
        title="Finalize invoice"
        description="Once finalized, the invoice number and line items are locked and it can no longer be freely edited. Continue?"
        confirmLabel="Finalize"
        isLoading={finalizeMutation.isPending}
        onConfirm={() => finalizeMutation.mutate()}
      />

      <ConfirmDialog
        open={confirmAction === "cancel"}
        onOpenChange={(open) => !open && setConfirmAction(null)}
        title="Cancel invoice"
        description="This marks the invoice as cancelled. It will be kept for record-keeping but will no longer count as outstanding. This cannot be undone."
        confirmLabel="Cancel Invoice"
        variant="destructive"
        isLoading={cancelMutation.isPending}
        onConfirm={() => cancelMutation.mutate()}
      />

      <ConfirmDialog
        open={confirmAction === "delete"}
        onOpenChange={(open) => !open && setConfirmAction(null)}
        title="Delete draft"
        description={`Are you sure you want to permanently delete draft invoice ${invoice.invoice_number}? This cannot be undone.`}
        confirmLabel="Delete"
        variant="destructive"
        isLoading={deleteMutation.isPending}
        onConfirm={() => deleteMutation.mutate()}
      />
    </div>
  );
}

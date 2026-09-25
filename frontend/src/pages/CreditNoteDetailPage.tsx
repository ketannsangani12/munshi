import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Ban, CheckCircle2, Copy, Download, Pencil, Printer, Trash2 } from "lucide-react";
import { Link, Navigate, useNavigate, useParams } from "react-router";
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
import { CreditNoteStatusBadge } from "@/features/credit-notes/CreditNoteStatusBadge";
import { toApiError } from "@/services/apiClient";
import {
  cancelCreditNote,
  deleteCreditNote,
  downloadCreditNotePdf,
  duplicateCreditNote,
  getCreditNote,
  recordCreditNote,
} from "@/services/creditNoteService";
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

type ConfirmAction = "record" | "cancel" | "delete" | null;

/** Mirrors pages/PurchaseBillDetailPage.tsx — see that file for the precedent this follows. */
export default function CreditNoteDetailPage() {
  const { id } = useParams<{ id: string }>();
  const creditNoteId = Number(id);
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [confirmAction, setConfirmAction] = useState<ConfirmAction>(null);
  const [isDownloading, setIsDownloading] = useState(false);

  const {
    data: creditNote,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ["credit-notes", "detail", creditNoteId],
    queryFn: () => getCreditNote(creditNoteId),
    enabled: Number.isFinite(creditNoteId),
  });

  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ["credit-notes"] });
    void queryClient.invalidateQueries({ queryKey: ["sales-invoices"] });
  };

  const recordMutation = useMutation({
    mutationFn: () => recordCreditNote(creditNoteId),
    onSuccess: () => {
      toast.success("Credit note recorded successfully.");
      invalidate();
      setConfirmAction(null);
    },
    onError: (mutationError) => {
      toast.error(toApiError(mutationError).message);
      setConfirmAction(null);
    },
  });

  const cancelMutation = useMutation({
    mutationFn: () => cancelCreditNote(creditNoteId),
    onSuccess: () => {
      toast.success("Credit note cancelled.");
      invalidate();
      setConfirmAction(null);
    },
    onError: (mutationError) => {
      toast.error(toApiError(mutationError).message);
      setConfirmAction(null);
    },
  });

  const deleteMutation = useMutation({
    mutationFn: () => deleteCreditNote(creditNoteId),
    onSuccess: () => {
      toast.success("Draft credit note deleted.");
      invalidate();
      navigate("/credit-notes");
    },
    onError: (mutationError) => {
      toast.error(toApiError(mutationError).message);
      setConfirmAction(null);
    },
  });

  const duplicateMutation = useMutation({
    mutationFn: () => duplicateCreditNote(creditNoteId),
    onSuccess: (newCreditNote) => {
      toast.success(`Duplicated as draft ${newCreditNote.credit_note_number}.`);
      invalidate();
      navigate(`/credit-notes/${newCreditNote.id}/edit`);
    },
    onError: (mutationError) => {
      toast.error(toApiError(mutationError).message);
    },
  });

  const handleDownloadPdf = async () => {
    if (!creditNote) return;
    setIsDownloading(true);
    try {
      await downloadCreditNotePdf(creditNote.id, creditNote.credit_note_number);
    } catch (downloadError) {
      toast.error(toApiError(downloadError).message);
    } finally {
      setIsDownloading(false);
    }
  };

  if (!Number.isFinite(creditNoteId)) {
    return <Navigate to="/credit-notes" replace />;
  }

  if (isLoading) {
    return <LoadingState label="Loading credit note..." />;
  }

  if (isError || !creditNote) {
    return <ErrorState message={toApiError(error).message} onRetry={() => void refetch()} />;
  }

  const isDraft = creditNote.status === "DRAFT";
  const isCancelled = creditNote.status === "CANCELLED";
  const canCancel = !isDraft && !isCancelled;

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="space-y-2">
          <h1 className="text-foreground text-2xl font-semibold tracking-tight">
            {creditNote.credit_note_number}
          </h1>
          <div className="flex items-center gap-2">
            <CreditNoteStatusBadge status={creditNote.status} />
            <span className="text-muted-foreground text-sm">{creditNote.party.name}</span>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="outline"
            onClick={() => window.open(`/credit-notes/${creditNote.id}/print`, "_blank")}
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
                onClick={() => navigate(`/credit-notes/${creditNote.id}/edit`)}
              >
                <Pencil className="size-4" />
                Edit
              </Button>
              <Button onClick={() => setConfirmAction("record")}>
                <CheckCircle2 className="size-4" />
                Record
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
              Cancel Credit Note
            </Button>
          )}
        </div>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Customer &amp; Credit Note Information</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <InfoField label="Customer" value={creditNote.party.name} />
          <InfoField label="Customer GSTIN" value={creditNote.party.gstin} />
          <InfoField label="Customer Phone" value={creditNote.party.phone} />
          <InfoField label="Customer Address" value={creditNote.party.billing_address} />
          <InfoField label="Credit Note Date" value={formatDateOnly(creditNote.credit_note_date)} />
          <InfoField label="Reason" value={CREDIT_NOTE_REASON_LABELS[creditNote.reason]} />
          <InfoField
            label="Tax Mode"
            value={
              creditNote.tax_mode === "INTRA_STATE"
                ? "Intra-state (CGST + SGST)"
                : creditNote.tax_mode === "INTER_STATE"
                  ? "Inter-state (IGST)"
                  : "No tax"
            }
          />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Reference</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div>
            <p className="text-muted-foreground text-xs">Sales Invoice</p>
            <Link
              to={`/sales/invoices/${creditNote.sales_invoice.id}`}
              className="text-primary text-sm font-medium hover:underline"
            >
              {creditNote.sales_invoice.invoice_number}
            </Link>
          </div>
          <InfoField
            label="Invoice Date"
            value={formatDateOnly(creditNote.sales_invoice.invoice_date)}
          />
          <InfoField label="Invoice Total" value={formatCurrency(creditNote.sales_invoice.grand_total)} />
          <InfoField
            label="Invoice Outstanding"
            value={formatCurrency(creditNote.sales_invoice.balance_amount)}
          />
        </CardContent>
      </Card>

      {creditNote.description && (
        <Card>
          <CardHeader>
            <CardTitle>Description</CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-foreground text-sm whitespace-pre-wrap">{creditNote.description}</p>
          </CardContent>
        </Card>
      )}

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
                {creditNote.items.map((line) => (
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
                      {Number(line.quantity)} {line.unit_name}
                    </TableCell>
                    <TableCell>{formatCurrency(line.rate)}</TableCell>
                    <TableCell>
                      {Number(line.discount_amount) > 0
                        ? formatCurrency(line.discount_amount)
                        : "—"}
                    </TableCell>
                    <TableCell>{Number(line.gst_rate)}%</TableCell>
                    <TableCell className="text-right font-medium">
                      {formatCurrency(line.line_total)}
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
              <span>{formatCurrency(creditNote.subtotal)}</span>
            </div>
            {Number(creditNote.item_discount) > 0 && (
              <div className="flex items-center justify-between">
                <span className="text-muted-foreground">Item Discount</span>
                <span>- {formatCurrency(creditNote.item_discount)}</span>
              </div>
            )}
            {Number(creditNote.invoice_discount) > 0 && (
              <div className="flex items-center justify-between">
                <span className="text-muted-foreground">Credit Note Discount</span>
                <span>- {formatCurrency(creditNote.invoice_discount)}</span>
              </div>
            )}
            <div className="flex items-center justify-between">
              <span className="text-muted-foreground">Taxable Amount</span>
              <span>{formatCurrency(creditNote.taxable_amount)}</span>
            </div>
            {Number(creditNote.cgst_amount) > 0 && (
              <div className="flex items-center justify-between">
                <span className="text-muted-foreground">CGST</span>
                <span>{formatCurrency(creditNote.cgst_amount)}</span>
              </div>
            )}
            {Number(creditNote.sgst_amount) > 0 && (
              <div className="flex items-center justify-between">
                <span className="text-muted-foreground">SGST</span>
                <span>{formatCurrency(creditNote.sgst_amount)}</span>
              </div>
            )}
            {Number(creditNote.igst_amount) > 0 && (
              <div className="flex items-center justify-between">
                <span className="text-muted-foreground">IGST</span>
                <span>{formatCurrency(creditNote.igst_amount)}</span>
              </div>
            )}
            {Number(creditNote.round_off) !== 0 && (
              <div className="flex items-center justify-between">
                <span className="text-muted-foreground">Round Off</span>
                <span>{formatCurrency(creditNote.round_off)}</span>
              </div>
            )}
            <div className="flex items-center justify-between border-t pt-1.5 text-base font-semibold">
              <span>Total</span>
              <span>{formatCurrency(creditNote.total_amount)}</span>
            </div>
          </div>
          <div className="space-y-1.5 text-sm">
            <div className="flex items-center justify-between">
              <span className="text-muted-foreground">Adjusted Amount</span>
              <span>{formatCurrency(creditNote.adjusted_amount)}</span>
            </div>
            <div className="flex items-center justify-between text-base font-semibold">
              <span>Remaining Credit</span>
              <span>{formatCurrency(creditNote.remaining_amount)}</span>
            </div>
          </div>
        </CardContent>
      </Card>

      {(creditNote.notes || creditNote.terms_and_conditions) && (
        <Card>
          <CardHeader>
            <CardTitle>Notes &amp; Terms</CardTitle>
          </CardHeader>
          <CardContent className="grid gap-4 sm:grid-cols-2">
            <InfoField label="Notes" value={creditNote.notes} />
            <InfoField label="Terms & Conditions" value={creditNote.terms_and_conditions} />
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader>
          <CardTitle>Metadata</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <InfoField label="Created By" value={creditNote.created_by_name} />
            <InfoField label="Created" value={formatDateTime(creditNote.created_at)} />
            <InfoField label="Last Updated" value={formatDateTime(creditNote.updated_at)} />
          </div>
          <Separator className="my-4" />
          <p className="text-muted-foreground text-xs">
            {isDraft
              ? "This credit note is a draft — it can still be freely edited or deleted."
              : "This credit note is recorded — its number and line items are locked. Use Duplicate to create an editable copy, or Cancel to void it."}
          </p>
        </CardContent>
      </Card>

      <ConfirmDialog
        open={confirmAction === "record"}
        onOpenChange={(open) => !open && setConfirmAction(null)}
        title="Record credit note"
        description="Once recorded, this credit note is immediately applied against its linked sales invoice, reducing the customer's outstanding receivable. It can no longer be freely edited. Continue?"
        confirmLabel="Record"
        isLoading={recordMutation.isPending}
        onConfirm={() => recordMutation.mutate()}
      />

      <ConfirmDialog
        open={confirmAction === "cancel"}
        onOpenChange={(open) => !open && setConfirmAction(null)}
        title="Cancel credit note"
        description="This marks the credit note as cancelled, reverses its adjustment, and restores the invoice's outstanding balance. This cannot be undone."
        confirmLabel="Cancel Credit Note"
        variant="destructive"
        isLoading={cancelMutation.isPending}
        onConfirm={() => cancelMutation.mutate()}
      />

      <ConfirmDialog
        open={confirmAction === "delete"}
        onOpenChange={(open) => !open && setConfirmAction(null)}
        title="Delete draft"
        description={`Are you sure you want to permanently delete draft credit note ${creditNote.credit_note_number}? This cannot be undone.`}
        confirmLabel="Delete"
        variant="destructive"
        isLoading={deleteMutation.isPending}
        onConfirm={() => deleteMutation.mutate()}
      />
    </div>
  );
}

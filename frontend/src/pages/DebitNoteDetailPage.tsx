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
import { DebitNoteStatusBadge } from "@/features/debit-notes/DebitNoteStatusBadge";
import { toApiError } from "@/services/apiClient";
import {
  cancelDebitNote,
  deleteDebitNote,
  downloadDebitNotePdf,
  duplicateDebitNote,
  getDebitNote,
  recordDebitNote,
} from "@/services/debitNoteService";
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

/** Mirrors pages/CreditNoteDetailPage.tsx — see that file for the precedent this follows. */
export default function DebitNoteDetailPage() {
  const { id } = useParams<{ id: string }>();
  const debitNoteId = Number(id);
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [confirmAction, setConfirmAction] = useState<ConfirmAction>(null);
  const [isDownloading, setIsDownloading] = useState(false);

  const {
    data: debitNote,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ["debit-notes", "detail", debitNoteId],
    queryFn: () => getDebitNote(debitNoteId),
    enabled: Number.isFinite(debitNoteId),
  });

  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ["debit-notes"] });
    void queryClient.invalidateQueries({ queryKey: ["purchase-bills"] });
  };

  const recordMutation = useMutation({
    mutationFn: () => recordDebitNote(debitNoteId),
    onSuccess: () => {
      toast.success("Debit note recorded successfully.");
      invalidate();
      setConfirmAction(null);
    },
    onError: (mutationError) => {
      toast.error(toApiError(mutationError).message);
      setConfirmAction(null);
    },
  });

  const cancelMutation = useMutation({
    mutationFn: () => cancelDebitNote(debitNoteId),
    onSuccess: () => {
      toast.success("Debit note cancelled.");
      invalidate();
      setConfirmAction(null);
    },
    onError: (mutationError) => {
      toast.error(toApiError(mutationError).message);
      setConfirmAction(null);
    },
  });

  const deleteMutation = useMutation({
    mutationFn: () => deleteDebitNote(debitNoteId),
    onSuccess: () => {
      toast.success("Draft debit note deleted.");
      invalidate();
      navigate("/debit-notes");
    },
    onError: (mutationError) => {
      toast.error(toApiError(mutationError).message);
      setConfirmAction(null);
    },
  });

  const duplicateMutation = useMutation({
    mutationFn: () => duplicateDebitNote(debitNoteId),
    onSuccess: (newDebitNote) => {
      toast.success(`Duplicated as draft ${newDebitNote.debit_note_number}.`);
      invalidate();
      navigate(`/debit-notes/${newDebitNote.id}/edit`);
    },
    onError: (mutationError) => {
      toast.error(toApiError(mutationError).message);
    },
  });

  const handleDownloadPdf = async () => {
    if (!debitNote) return;
    setIsDownloading(true);
    try {
      await downloadDebitNotePdf(debitNote.id, debitNote.debit_note_number);
    } catch (downloadError) {
      toast.error(toApiError(downloadError).message);
    } finally {
      setIsDownloading(false);
    }
  };

  if (!Number.isFinite(debitNoteId)) {
    return <Navigate to="/debit-notes" replace />;
  }

  if (isLoading) {
    return <LoadingState label="Loading debit note..." />;
  }

  if (isError || !debitNote) {
    return <ErrorState message={toApiError(error).message} onRetry={() => void refetch()} />;
  }

  const isDraft = debitNote.status === "DRAFT";
  const isCancelled = debitNote.status === "CANCELLED";
  const canCancel = !isDraft && !isCancelled;

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="space-y-2">
          <h1 className="text-foreground text-2xl font-semibold tracking-tight">
            {debitNote.debit_note_number}
          </h1>
          <div className="flex items-center gap-2">
            <DebitNoteStatusBadge status={debitNote.status} />
            <span className="text-muted-foreground text-sm">{debitNote.party.name}</span>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="outline"
            onClick={() => window.open(`/debit-notes/${debitNote.id}/print`, "_blank")}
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
                onClick={() => navigate(`/debit-notes/${debitNote.id}/edit`)}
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
              Cancel Debit Note
            </Button>
          )}
        </div>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Supplier &amp; Debit Note Information</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <InfoField label="Supplier" value={debitNote.party.name} />
          <InfoField label="Supplier GSTIN" value={debitNote.party.gstin} />
          <InfoField label="Supplier Phone" value={debitNote.party.phone} />
          <InfoField label="Supplier Address" value={debitNote.party.billing_address} />
          <InfoField label="Debit Note Date" value={formatDateOnly(debitNote.debit_note_date)} />
          <InfoField label="Reason" value={DEBIT_NOTE_REASON_LABELS[debitNote.reason]} />
          <InfoField
            label="Tax Mode"
            value={
              debitNote.tax_mode === "INTRA_STATE"
                ? "Intra-state (CGST + SGST)"
                : debitNote.tax_mode === "INTER_STATE"
                  ? "Inter-state (IGST)"
                  : "No tax"
            }
          />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Purchase Bill</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div>
            <p className="text-muted-foreground text-xs">Purchase Bill</p>
            <Link
              to={`/purchases/bills/${debitNote.purchase_bill.id}`}
              className="text-primary text-sm font-medium hover:underline"
            >
              {debitNote.purchase_bill.bill_number}
            </Link>
          </div>
          <InfoField
            label="Bill Date"
            value={formatDateOnly(debitNote.purchase_bill.bill_date)}
          />
          <InfoField
            label="Bill Total"
            value={formatCurrency(debitNote.purchase_bill.total_amount)}
          />
          <InfoField
            label="Bill Outstanding"
            value={formatCurrency(debitNote.purchase_bill.balance_amount)}
          />
        </CardContent>
      </Card>

      {debitNote.description && (
        <Card>
          <CardHeader>
            <CardTitle>Description</CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-foreground text-sm whitespace-pre-wrap">{debitNote.description}</p>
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
                {debitNote.items.map((line) => (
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
              <span>{formatCurrency(debitNote.subtotal)}</span>
            </div>
            {Number(debitNote.item_discount) > 0 && (
              <div className="flex items-center justify-between">
                <span className="text-muted-foreground">Item Discount</span>
                <span>- {formatCurrency(debitNote.item_discount)}</span>
              </div>
            )}
            {Number(debitNote.invoice_discount) > 0 && (
              <div className="flex items-center justify-between">
                <span className="text-muted-foreground">Debit Note Discount</span>
                <span>- {formatCurrency(debitNote.invoice_discount)}</span>
              </div>
            )}
            <div className="flex items-center justify-between">
              <span className="text-muted-foreground">Taxable Amount</span>
              <span>{formatCurrency(debitNote.taxable_amount)}</span>
            </div>
            {Number(debitNote.cgst_amount) > 0 && (
              <div className="flex items-center justify-between">
                <span className="text-muted-foreground">CGST</span>
                <span>{formatCurrency(debitNote.cgst_amount)}</span>
              </div>
            )}
            {Number(debitNote.sgst_amount) > 0 && (
              <div className="flex items-center justify-between">
                <span className="text-muted-foreground">SGST</span>
                <span>{formatCurrency(debitNote.sgst_amount)}</span>
              </div>
            )}
            {Number(debitNote.igst_amount) > 0 && (
              <div className="flex items-center justify-between">
                <span className="text-muted-foreground">IGST</span>
                <span>{formatCurrency(debitNote.igst_amount)}</span>
              </div>
            )}
            {Number(debitNote.round_off) !== 0 && (
              <div className="flex items-center justify-between">
                <span className="text-muted-foreground">Round Off</span>
                <span>{formatCurrency(debitNote.round_off)}</span>
              </div>
            )}
            <div className="flex items-center justify-between border-t pt-1.5 text-base font-semibold">
              <span>Total</span>
              <span>{formatCurrency(debitNote.total_amount)}</span>
            </div>
          </div>
          <div className="space-y-1.5 text-sm">
            <div className="flex items-center justify-between">
              <span className="text-muted-foreground">Adjusted Amount</span>
              <span>{formatCurrency(debitNote.adjusted_amount)}</span>
            </div>
            <div className="flex items-center justify-between text-base font-semibold">
              <span>Remaining</span>
              <span>{formatCurrency(debitNote.remaining_amount)}</span>
            </div>
          </div>
        </CardContent>
      </Card>

      {(debitNote.notes || debitNote.terms_and_conditions) && (
        <Card>
          <CardHeader>
            <CardTitle>Notes &amp; Terms</CardTitle>
          </CardHeader>
          <CardContent className="grid gap-4 sm:grid-cols-2">
            <InfoField label="Notes" value={debitNote.notes} />
            <InfoField label="Terms & Conditions" value={debitNote.terms_and_conditions} />
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader>
          <CardTitle>Metadata</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <InfoField label="Created By" value={debitNote.created_by_name} />
            <InfoField label="Created" value={formatDateTime(debitNote.created_at)} />
            <InfoField label="Last Updated" value={formatDateTime(debitNote.updated_at)} />
          </div>
          <Separator className="my-4" />
          <p className="text-muted-foreground text-xs">
            {isDraft
              ? "This debit note is a draft — it can still be freely edited or deleted."
              : "This debit note is recorded — its number and line items are locked. Use Duplicate to create an editable copy, or Cancel to void it."}
          </p>
        </CardContent>
      </Card>

      <ConfirmDialog
        open={confirmAction === "record"}
        onOpenChange={(open) => !open && setConfirmAction(null)}
        title="Record debit note"
        description="Once recorded, this debit note is immediately applied against its linked purchase bill, reducing the supplier's outstanding payable. It can no longer be freely edited. Continue?"
        confirmLabel="Record"
        isLoading={recordMutation.isPending}
        onConfirm={() => recordMutation.mutate()}
      />

      <ConfirmDialog
        open={confirmAction === "cancel"}
        onOpenChange={(open) => !open && setConfirmAction(null)}
        title="Cancel debit note"
        description="This marks the debit note as cancelled, reverses its adjustment, and restores the bill's outstanding payable. This cannot be undone."
        confirmLabel="Cancel Debit Note"
        variant="destructive"
        isLoading={cancelMutation.isPending}
        onConfirm={() => cancelMutation.mutate()}
      />

      <ConfirmDialog
        open={confirmAction === "delete"}
        onOpenChange={(open) => !open && setConfirmAction(null)}
        title="Delete draft"
        description={`Are you sure you want to permanently delete draft debit note ${debitNote.debit_note_number}? This cannot be undone.`}
        confirmLabel="Delete"
        variant="destructive"
        isLoading={deleteMutation.isPending}
        onConfirm={() => deleteMutation.mutate()}
      />
    </div>
  );
}

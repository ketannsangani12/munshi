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
import { PaymentOutStatusBadge } from "@/features/payments/PaymentOutStatusBadge";
import { PurchaseBillStatusBadge } from "@/features/purchases/PurchaseBillStatusBadge";
import { formatDate, formatDateTime } from "@/lib/utils";
import { toApiError } from "@/services/apiClient";
import {
  cancelPurchaseBill,
  deletePurchaseBill,
  downloadPurchaseBillPdf,
  duplicatePurchaseBill,
  finalizePurchaseBill,
  getPurchaseBill,
} from "@/services/purchaseBillService";

function formatCurrency(amount: string): string {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
  }).format(Number(amount));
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

/**
 * Mirrors pages/SalesInvoiceDetailPage.tsx — see that file for the
 * precedent this follows, including its Payment History card (here
 * populated by Payment Out allocations instead of Payment In).
 */
export default function PurchaseBillDetailPage() {
  const { id } = useParams<{ id: string }>();
  const billId = Number(id);
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [confirmAction, setConfirmAction] = useState<ConfirmAction>(null);
  const [isDownloading, setIsDownloading] = useState(false);

  const {
    data: bill,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ["purchase-bills", "detail", billId],
    queryFn: () => getPurchaseBill(billId),
    enabled: Number.isFinite(billId),
  });

  const invalidate = () => void queryClient.invalidateQueries({ queryKey: ["purchase-bills"] });

  const finalizeMutation = useMutation({
    mutationFn: () => finalizePurchaseBill(billId),
    onSuccess: () => {
      toast.success("Bill finalized successfully.");
      invalidate();
      setConfirmAction(null);
    },
    onError: (mutationError) => {
      toast.error(toApiError(mutationError).message);
      setConfirmAction(null);
    },
  });

  const cancelMutation = useMutation({
    mutationFn: () => cancelPurchaseBill(billId),
    onSuccess: () => {
      toast.success("Bill cancelled.");
      invalidate();
      setConfirmAction(null);
    },
    onError: (mutationError) => {
      toast.error(toApiError(mutationError).message);
      setConfirmAction(null);
    },
  });

  const deleteMutation = useMutation({
    mutationFn: () => deletePurchaseBill(billId),
    onSuccess: () => {
      toast.success("Draft bill deleted.");
      invalidate();
      navigate("/purchases/bills");
    },
    onError: (mutationError) => {
      toast.error(toApiError(mutationError).message);
      setConfirmAction(null);
    },
  });

  const duplicateMutation = useMutation({
    mutationFn: () => duplicatePurchaseBill(billId),
    onSuccess: (newBill) => {
      toast.success(`Duplicated as draft ${newBill.bill_number}.`);
      invalidate();
      navigate(`/purchases/bills/${newBill.id}/edit`);
    },
    onError: (mutationError) => {
      toast.error(toApiError(mutationError).message);
    },
  });

  const handleDownloadPdf = async () => {
    if (!bill) return;
    setIsDownloading(true);
    try {
      await downloadPurchaseBillPdf(bill.id, bill.bill_number);
    } catch (downloadError) {
      toast.error(toApiError(downloadError).message);
    } finally {
      setIsDownloading(false);
    }
  };

  if (!Number.isFinite(billId)) {
    return <Navigate to="/purchases/bills" replace />;
  }

  if (isLoading) {
    return <LoadingState label="Loading bill..." />;
  }

  if (isError || !bill) {
    return <ErrorState message={toApiError(error).message} onRetry={() => void refetch()} />;
  }

  const isDraft = bill.status === "DRAFT";
  const isCancelled = bill.status === "CANCELLED";
  const canCancel = !isDraft && !isCancelled;

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="space-y-2">
          <h1 className="text-foreground text-2xl font-semibold tracking-tight">
            {bill.bill_number}
          </h1>
          <div className="flex items-center gap-2">
            <PurchaseBillStatusBadge status={bill.status} />
            <span className="text-muted-foreground text-sm">{bill.party.name}</span>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="outline"
            onClick={() => window.open(`/purchases/bills/${bill.id}/print`, "_blank")}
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
                onClick={() => navigate(`/purchases/bills/${bill.id}/edit`)}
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
              Cancel Bill
            </Button>
          )}
        </div>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Supplier &amp; Bill Information</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <InfoField label="Supplier" value={bill.party.name} />
          <InfoField label="Supplier GSTIN" value={bill.party.gstin} />
          <InfoField label="Supplier Phone" value={bill.party.phone} />
          <InfoField label="Supplier Address" value={bill.party.billing_address} />
          <InfoField label="Bill Date" value={formatDate(bill.bill_date)} />
          <InfoField label="Payment Terms" value={bill.payment_term_name} />
          <InfoField label="Due Date" value={formatDate(bill.due_date)} />
          <InfoField
            label="Tax Mode"
            value={
              bill.tax_mode === "INTRA_STATE"
                ? "Intra-state (CGST + SGST)"
                : bill.tax_mode === "INTER_STATE"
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
                {bill.items.map((line) => (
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
              <span>{formatCurrency(bill.subtotal)}</span>
            </div>
            {Number(bill.item_discount) > 0 && (
              <div className="flex items-center justify-between">
                <span className="text-muted-foreground">Item Discount</span>
                <span>- {formatCurrency(bill.item_discount)}</span>
              </div>
            )}
            {Number(bill.invoice_discount) > 0 && (
              <div className="flex items-center justify-between">
                <span className="text-muted-foreground">Bill Discount</span>
                <span>- {formatCurrency(bill.invoice_discount)}</span>
              </div>
            )}
            <div className="flex items-center justify-between">
              <span className="text-muted-foreground">Taxable Amount</span>
              <span>{formatCurrency(bill.taxable_amount)}</span>
            </div>
            {Number(bill.cgst_amount) > 0 && (
              <div className="flex items-center justify-between">
                <span className="text-muted-foreground">CGST</span>
                <span>{formatCurrency(bill.cgst_amount)}</span>
              </div>
            )}
            {Number(bill.sgst_amount) > 0 && (
              <div className="flex items-center justify-between">
                <span className="text-muted-foreground">SGST</span>
                <span>{formatCurrency(bill.sgst_amount)}</span>
              </div>
            )}
            {Number(bill.igst_amount) > 0 && (
              <div className="flex items-center justify-between">
                <span className="text-muted-foreground">IGST</span>
                <span>{formatCurrency(bill.igst_amount)}</span>
              </div>
            )}
            {Number(bill.round_off) !== 0 && (
              <div className="flex items-center justify-between">
                <span className="text-muted-foreground">Round Off</span>
                <span>{formatCurrency(bill.round_off)}</span>
              </div>
            )}
            <div className="flex items-center justify-between border-t pt-1.5 text-base font-semibold">
              <span>Total</span>
              <span>{formatCurrency(bill.total_amount)}</span>
            </div>
          </div>
          <div className="space-y-1.5 text-sm">
            <div className="flex items-center justify-between">
              <span className="text-muted-foreground">Paid Amount</span>
              <span>{formatCurrency(bill.paid_amount)}</span>
            </div>
            {Number(bill.debited_amount) > 0 && (
              <div className="flex items-center justify-between">
                <span className="text-muted-foreground">Debit Notes</span>
                <span>{formatCurrency(bill.debited_amount)}</span>
              </div>
            )}
            <div className="flex items-center justify-between text-base font-semibold">
              <span>Balance Due</span>
              <span>{formatCurrency(bill.balance_amount)}</span>
            </div>
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Payment History</CardTitle>
        </CardHeader>
        <CardContent>
          {bill.payment_history.length === 0 ? (
            <p className="text-muted-foreground text-sm">No payments made against this bill yet.</p>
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
                  {bill.payment_history.map((entry) => (
                    <TableRow
                      key={entry.payment_id}
                      className="cursor-pointer"
                      onClick={() => navigate(`/payments/out/${entry.payment_id}`)}
                    >
                      <TableCell className="font-medium">{entry.payment_number}</TableCell>
                      <TableCell>{formatDate(entry.payment_date)}</TableCell>
                      <TableCell>
                        <PaymentModeBadge mode={entry.payment_mode} />
                      </TableCell>
                      <TableCell>{entry.reference_number || "—"}</TableCell>
                      <TableCell>
                        <PaymentOutStatusBadge status={entry.payment_status} />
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

      {(bill.notes || bill.terms_and_conditions) && (
        <Card>
          <CardHeader>
            <CardTitle>Notes &amp; Terms</CardTitle>
          </CardHeader>
          <CardContent className="grid gap-4 sm:grid-cols-2">
            <InfoField label="Notes" value={bill.notes} />
            <InfoField label="Terms & Conditions" value={bill.terms_and_conditions} />
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader>
          <CardTitle>Metadata</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <InfoField label="Created By" value={bill.created_by_name} />
            <InfoField label="Created" value={formatDateTime(bill.created_at)} />
            <InfoField label="Last Updated" value={formatDateTime(bill.updated_at)} />
          </div>
          <Separator className="my-4" />
          <p className="text-muted-foreground text-xs">
            {isDraft
              ? "This bill is a draft — it can still be freely edited or deleted."
              : "This bill is finalized — its number and line items are locked. Use Duplicate to create an editable copy, or Cancel to void it."}
          </p>
        </CardContent>
      </Card>

      <ConfirmDialog
        open={confirmAction === "finalize"}
        onOpenChange={(open) => !open && setConfirmAction(null)}
        title="Finalize bill"
        description="Once finalized, the bill number and line items are locked and it can no longer be freely edited. Continue?"
        confirmLabel="Finalize"
        isLoading={finalizeMutation.isPending}
        onConfirm={() => finalizeMutation.mutate()}
      />

      <ConfirmDialog
        open={confirmAction === "cancel"}
        onOpenChange={(open) => !open && setConfirmAction(null)}
        title="Cancel bill"
        description="This marks the bill as cancelled. It will be kept for record-keeping but will no longer count as outstanding. This cannot be undone."
        confirmLabel="Cancel Bill"
        variant="destructive"
        isLoading={cancelMutation.isPending}
        onConfirm={() => cancelMutation.mutate()}
      />

      <ConfirmDialog
        open={confirmAction === "delete"}
        onOpenChange={(open) => !open && setConfirmAction(null)}
        title="Delete draft"
        description={`Are you sure you want to permanently delete draft bill ${bill.bill_number}? This cannot be undone.`}
        confirmLabel="Delete"
        variant="destructive"
        isLoading={deleteMutation.isPending}
        onConfirm={() => deleteMutation.mutate()}
      />
    </div>
  );
}

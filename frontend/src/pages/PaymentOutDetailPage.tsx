import { useState, type ReactNode } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Ban, CheckCircle2, Download, Pencil, Printer } from "lucide-react";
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
import { toApiError } from "@/services/apiClient";
import {
  cancelPaymentOut,
  downloadPaymentOutReceiptPdf,
  getPaymentOut,
  payPaymentOut,
} from "@/services/paymentOutService";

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
  value?: ReactNode;
}

function InfoField({ label, value }: InfoFieldProps) {
  return (
    <div>
      <p className="text-muted-foreground text-xs">{label}</p>
      <p className="text-foreground text-sm">{value || "—"}</p>
    </div>
  );
}

type ConfirmAction = "pay" | "cancel" | null;

/** Mirrors pages/PaymentInDetailPage.tsx — see that file for the precedent this follows. */
export default function PaymentOutDetailPage() {
  const { id } = useParams<{ id: string }>();
  const paymentId = Number(id);
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [confirmAction, setConfirmAction] = useState<ConfirmAction>(null);
  const [isDownloading, setIsDownloading] = useState(false);

  const {
    data: payment,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ["payments-out", "detail", paymentId],
    queryFn: () => getPaymentOut(paymentId),
    enabled: Number.isFinite(paymentId),
  });

  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ["payments-out"] });
    void queryClient.invalidateQueries({ queryKey: ["purchase-bills"] });
  };

  const payMutation = useMutation({
    mutationFn: () => payPaymentOut(paymentId),
    onSuccess: () => {
      toast.success("Payment paid successfully.");
      invalidate();
      setConfirmAction(null);
    },
    onError: (mutationError) => {
      toast.error(toApiError(mutationError).message);
      setConfirmAction(null);
    },
  });

  const cancelMutation = useMutation({
    mutationFn: () => cancelPaymentOut(paymentId),
    onSuccess: () => {
      toast.success("Payment cancelled.");
      invalidate();
      setConfirmAction(null);
    },
    onError: (mutationError) => {
      toast.error(toApiError(mutationError).message);
      setConfirmAction(null);
    },
  });

  const handleDownloadPdf = async () => {
    if (!payment) return;
    setIsDownloading(true);
    try {
      await downloadPaymentOutReceiptPdf(payment.id, payment.payment_number);
    } catch (downloadError) {
      toast.error(toApiError(downloadError).message);
    } finally {
      setIsDownloading(false);
    }
  };

  if (!Number.isFinite(paymentId)) {
    return <Navigate to="/payments/out" replace />;
  }

  if (isLoading) {
    return <LoadingState label="Loading payment..." />;
  }

  if (isError || !payment) {
    return <ErrorState message={toApiError(error).message} onRetry={() => void refetch()} />;
  }

  const isDraft = payment.status === "DRAFT";
  const isPaid = payment.status === "PAID";

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="space-y-2">
          <h1 className="text-foreground text-2xl font-semibold tracking-tight">
            {payment.payment_number}
          </h1>
          <div className="flex items-center gap-2">
            <PaymentOutStatusBadge status={payment.status} />
            <span className="text-muted-foreground text-sm">{payment.party.name}</span>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="outline"
            onClick={() => window.open(`/payments/out/${payment.id}/print`, "_blank")}
          >
            <Printer className="size-4" />
            Print Receipt
          </Button>
          <Button variant="outline" disabled={isDownloading} onClick={handleDownloadPdf}>
            <Download className="size-4" />
            Download PDF
          </Button>
          {isDraft && (
            <>
              <Button
                variant="outline"
                onClick={() => navigate(`/payments/out/${payment.id}/edit`)}
              >
                <Pencil className="size-4" />
                Edit
              </Button>
              <Button onClick={() => setConfirmAction("pay")}>
                <CheckCircle2 className="size-4" />
                Pay
              </Button>
            </>
          )}
          {isPaid && (
            <Button variant="destructive" onClick={() => setConfirmAction("cancel")}>
              <Ban className="size-4" />
              Cancel Payment
            </Button>
          )}
        </div>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Payment Information</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <InfoField label="Payment Date" value={formatDateOnly(payment.payment_date)} />
          <InfoField
            label="Payment Mode"
            value={<PaymentModeBadge mode={payment.payment_mode} />}
          />
          <InfoField label="Account" value={payment.bank_account?.account_name ?? "Not assigned"} />
          <InfoField label="Reference Number" value={payment.reference_number} />
          <InfoField label="Total Amount" value={formatCurrency(payment.amount)} />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Supplier Information</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <InfoField label="Party Name" value={payment.party.name} />
          <InfoField label="Phone" value={payment.party.phone} />
          <InfoField label="Email" value={payment.party.email} />
          <InfoField label="GSTIN" value={payment.party.gstin} />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Allocation</CardTitle>
        </CardHeader>
        <CardContent>
          {payment.allocations.length === 0 ? (
            <p className="text-muted-foreground text-sm">
              This payment has not been allocated to any purchase bill — it is held entirely as a
              supplier advance.
            </p>
          ) : (
            <div className="overflow-x-auto rounded-lg border">
              <Table className="min-w-[600px]">
                <TableHeader>
                  <TableRow>
                    <TableHead>Purchase Bill</TableHead>
                    <TableHead>Bill Date</TableHead>
                    <TableHead className="text-right">Bill Total</TableHead>
                    <TableHead className="text-right">Allocated Amount</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {payment.allocations.map((row) => (
                    <TableRow
                      key={row.id}
                      className="cursor-pointer"
                      onClick={() => navigate(`/purchases/bills/${row.purchase_bill.id}`)}
                    >
                      <TableCell className="font-medium">{row.purchase_bill.bill_number}</TableCell>
                      <TableCell>{formatDateOnly(row.purchase_bill.bill_date)}</TableCell>
                      <TableCell className="text-right">
                        {formatCurrency(row.purchase_bill.total_amount)}
                      </TableCell>
                      <TableCell className="text-right font-medium">
                        {formatCurrency(row.amount)}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Summary</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-1.5 text-sm sm:max-w-sm">
          <div className="flex items-center justify-between">
            <span className="text-muted-foreground">Payment Amount</span>
            <span>{formatCurrency(payment.amount)}</span>
          </div>
          <div className="flex items-center justify-between">
            <span className="text-muted-foreground">Allocated Amount</span>
            <span>{formatCurrency(payment.allocated_amount)}</span>
          </div>
          <div className="flex items-center justify-between border-t pt-1.5 text-base font-semibold">
            <span>Unallocated Amount</span>
            <span>{formatCurrency(payment.unallocated_amount)}</span>
          </div>
        </CardContent>
      </Card>

      {payment.notes && (
        <Card>
          <CardHeader>
            <CardTitle>Notes</CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-foreground text-sm whitespace-pre-wrap">{payment.notes}</p>
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader>
          <CardTitle>Metadata</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <InfoField label="Created By" value={payment.created_by_name} />
            <InfoField label="Created" value={formatDateTime(payment.created_at)} />
            <InfoField label="Last Updated" value={formatDateTime(payment.updated_at)} />
          </div>
          <Separator className="my-4" />
          <p className="text-muted-foreground text-xs">
            {isDraft
              ? "This payment is a draft — it can still be freely edited or deleted, and its allocations don't count toward any purchase bill yet."
              : isPaid
                ? "This payment is paid — its allocations count toward the purchase bills above. Cancel to reverse its effect."
                : "This payment is cancelled — it no longer affects any purchase bill, but is kept for record-keeping."}
          </p>
        </CardContent>
      </Card>

      <ConfirmDialog
        open={confirmAction === "pay"}
        onOpenChange={(open) => !open && setConfirmAction(null)}
        title="Pay"
        description="This confirms the payment was actually made and applies its allocations to the selected purchase bills. Continue?"
        confirmLabel="Pay"
        isLoading={payMutation.isPending}
        onConfirm={() => payMutation.mutate()}
      />

      <ConfirmDialog
        open={confirmAction === "cancel"}
        onOpenChange={(open) => !open && setConfirmAction(null)}
        title="Cancel payment"
        description="This marks the payment as cancelled and reverses its effect on any allocated purchase bills' paid amounts and statuses. This cannot be undone."
        confirmLabel="Cancel Payment"
        variant="destructive"
        isLoading={cancelMutation.isPending}
        onConfirm={() => cancelMutation.mutate()}
      />
    </div>
  );
}

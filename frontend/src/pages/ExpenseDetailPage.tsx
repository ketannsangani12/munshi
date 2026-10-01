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
import { ExpenseStatusBadge } from "@/features/expenses/ExpenseStatusBadge";
import { toApiError } from "@/services/apiClient";
import {
  cancelExpense,
  deleteExpense,
  downloadExpensePdf,
  duplicateExpense,
  getExpense,
  recordExpense,
} from "@/services/expenseService";
import { PAYMENT_MODE_LABELS } from "@/types/payment";
import { TAX_MODE_LABELS } from "@/types/sales";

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
export default function ExpenseDetailPage() {
  const { id } = useParams<{ id: string }>();
  const expenseId = Number(id);
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [confirmAction, setConfirmAction] = useState<ConfirmAction>(null);
  const [isDownloading, setIsDownloading] = useState(false);

  const {
    data: expense,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ["expenses", "detail", expenseId],
    queryFn: () => getExpense(expenseId),
    enabled: Number.isFinite(expenseId),
  });

  const invalidate = () => void queryClient.invalidateQueries({ queryKey: ["expenses"] });

  const recordMutation = useMutation({
    mutationFn: () => recordExpense(expenseId),
    onSuccess: () => {
      toast.success("Expense recorded successfully.");
      invalidate();
      setConfirmAction(null);
    },
    onError: (mutationError) => {
      toast.error(toApiError(mutationError).message);
      setConfirmAction(null);
    },
  });

  const cancelMutation = useMutation({
    mutationFn: () => cancelExpense(expenseId),
    onSuccess: () => {
      toast.success("Expense cancelled.");
      invalidate();
      setConfirmAction(null);
    },
    onError: (mutationError) => {
      toast.error(toApiError(mutationError).message);
      setConfirmAction(null);
    },
  });

  const deleteMutation = useMutation({
    mutationFn: () => deleteExpense(expenseId),
    onSuccess: () => {
      toast.success("Draft expense deleted.");
      invalidate();
      navigate("/expenses");
    },
    onError: (mutationError) => {
      toast.error(toApiError(mutationError).message);
      setConfirmAction(null);
    },
  });

  const duplicateMutation = useMutation({
    mutationFn: () => duplicateExpense(expenseId),
    onSuccess: (newExpense) => {
      toast.success(`Duplicated as draft ${newExpense.expense_number}.`);
      invalidate();
      navigate(`/expenses/${newExpense.id}/edit`);
    },
    onError: (mutationError) => {
      toast.error(toApiError(mutationError).message);
    },
  });

  const handleDownloadPdf = async () => {
    if (!expense) return;
    setIsDownloading(true);
    try {
      await downloadExpensePdf(expense.id, expense.expense_number);
    } catch (downloadError) {
      toast.error(toApiError(downloadError).message);
    } finally {
      setIsDownloading(false);
    }
  };

  if (!Number.isFinite(expenseId)) {
    return <Navigate to="/expenses" replace />;
  }

  if (isLoading) {
    return <LoadingState label="Loading expense..." />;
  }

  if (isError || !expense) {
    return <ErrorState message={toApiError(error).message} onRetry={() => void refetch()} />;
  }

  const isDraft = expense.status === "DRAFT";
  const isRecorded = expense.status === "RECORDED";

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="space-y-2">
          <h1 className="text-foreground text-2xl font-semibold tracking-tight">
            {expense.expense_number}
          </h1>
          <div className="flex items-center gap-2">
            <ExpenseStatusBadge status={expense.status} />
            <span className="text-muted-foreground text-sm">{expense.category.name}</span>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="outline"
            onClick={() => window.open(`/expenses/${expense.id}/print`, "_blank")}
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
              <Button variant="outline" onClick={() => navigate(`/expenses/${expense.id}/edit`)}>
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
          {isRecorded && (
            <Button variant="destructive" onClick={() => setConfirmAction("cancel")}>
              <Ban className="size-4" />
              Cancel Expense
            </Button>
          )}
        </div>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Expense Information</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <InfoField label="Expense Date" value={formatDateOnly(expense.expense_date)} />
          <InfoField label="Category" value={expense.category.name} />
          <InfoField label="Party" value={expense.party?.name} />
          <InfoField label="Payment Mode" value={PAYMENT_MODE_LABELS[expense.payment_mode]} />
          <InfoField label="Account" value={expense.bank_account?.account_name ?? "Not assigned"} />
          <InfoField label="Reference Number" value={expense.reference_number} />
          <InfoField
            label="Tax Mode"
            value={expense.gst_applicable ? TAX_MODE_LABELS[expense.tax_mode] : "No tax"}
          />
        </CardContent>
      </Card>

      {expense.description && (
        <Card>
          <CardHeader>
            <CardTitle>Description</CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-foreground text-sm whitespace-pre-wrap">{expense.description}</p>
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader>
          <CardTitle>Tax Summary</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-6 sm:grid-cols-2">
          <div className="space-y-1.5 text-sm">
            <div className="flex items-center justify-between">
              <span className="text-muted-foreground">Taxable Amount</span>
              <span>{formatCurrency(expense.taxable_amount)}</span>
            </div>
            {Number(expense.cgst_amount) > 0 && (
              <div className="flex items-center justify-between">
                <span className="text-muted-foreground">CGST</span>
                <span>{formatCurrency(expense.cgst_amount)}</span>
              </div>
            )}
            {Number(expense.sgst_amount) > 0 && (
              <div className="flex items-center justify-between">
                <span className="text-muted-foreground">SGST</span>
                <span>{formatCurrency(expense.sgst_amount)}</span>
              </div>
            )}
            {Number(expense.igst_amount) > 0 && (
              <div className="flex items-center justify-between">
                <span className="text-muted-foreground">IGST</span>
                <span>{formatCurrency(expense.igst_amount)}</span>
              </div>
            )}
            <div className="flex items-center justify-between">
              <span className="text-muted-foreground">Tax</span>
              <span>{formatCurrency(expense.tax_amount)}</span>
            </div>
            <div className="flex items-center justify-between border-t pt-1.5 text-base font-semibold">
              <span>Total</span>
              <span>{formatCurrency(expense.total_amount)}</span>
            </div>
          </div>
        </CardContent>
      </Card>

      {expense.notes && (
        <Card>
          <CardHeader>
            <CardTitle>Notes</CardTitle>
          </CardHeader>
          <CardContent>
            <InfoField label="Notes" value={expense.notes} />
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader>
          <CardTitle>Metadata</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <InfoField label="Created By" value={expense.created_by_name} />
            <InfoField label="Created" value={formatDateTime(expense.created_at)} />
            <InfoField label="Last Updated" value={formatDateTime(expense.updated_at)} />
          </div>
          <Separator className="my-4" />
          <p className="text-muted-foreground text-xs">
            {isDraft
              ? "This expense is a draft — it can still be freely edited or deleted."
              : isRecorded
                ? "This expense is recorded — it can no longer be edited. Use Duplicate to create an editable copy, or Cancel to void it."
                : "This expense is cancelled and no longer counts toward expense totals."}
          </p>
        </CardContent>
      </Card>

      <ConfirmDialog
        open={confirmAction === "record"}
        onOpenChange={(open) => !open && setConfirmAction(null)}
        title="Record expense"
        description="Once recorded, this expense counts toward expense totals and can no longer be freely edited. Continue?"
        confirmLabel="Record"
        isLoading={recordMutation.isPending}
        onConfirm={() => recordMutation.mutate()}
      />

      <ConfirmDialog
        open={confirmAction === "cancel"}
        onOpenChange={(open) => !open && setConfirmAction(null)}
        title="Cancel expense"
        description="This marks the expense as cancelled. It will be kept for record-keeping but will no longer count toward expense totals. This cannot be undone."
        confirmLabel="Cancel Expense"
        variant="destructive"
        isLoading={cancelMutation.isPending}
        onConfirm={() => cancelMutation.mutate()}
      />

      <ConfirmDialog
        open={confirmAction === "delete"}
        onOpenChange={(open) => !open && setConfirmAction(null)}
        title="Delete draft"
        description={`Are you sure you want to permanently delete draft expense ${expense.expense_number}? This cannot be undone.`}
        confirmLabel="Delete"
        variant="destructive"
        isLoading={deleteMutation.isPending}
        onConfirm={() => deleteMutation.mutate()}
      />
    </div>
  );
}

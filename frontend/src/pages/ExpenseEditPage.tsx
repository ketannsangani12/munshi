import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Navigate, useNavigate, useParams } from "react-router";
import { toast } from "sonner";

import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { PageHeader } from "@/components/common/PageHeader";
import { toExpensePayload, type ExpenseFormValues } from "@/features/expenses/expense-schema";
import { ExpenseForm, type ExpenseSubmitAction } from "@/features/expenses/ExpenseForm";
import { toApiError } from "@/services/apiClient";
import { getExpense, recordExpense, updateExpense } from "@/services/expenseService";
import type { Expense } from "@/types/expense";

function expenseToFormValues(expense: Expense): ExpenseFormValues {
  return {
    expense_date: expense.expense_date,
    category: expense.category.id,
    party: expense.party?.id ?? 0,
    description: expense.description,
    payment_mode: expense.payment_mode,
    bank_account: expense.bank_account?.id ?? 0,
    gst_applicable: expense.gst_applicable,
    tax_mode: expense.tax_mode,
    gst_rate: Number(expense.gst_rate),
    amount: Number(expense.amount),
    reference_number: expense.reference_number,
    notes: expense.notes,
  };
}

export default function ExpenseEditPage() {
  const { id } = useParams<{ id: string }>();
  const expenseId = Number(id);
  const navigate = useNavigate();
  const queryClient = useQueryClient();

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

  if (!Number.isFinite(expenseId)) {
    return <Navigate to="/expenses" replace />;
  }

  if (isLoading) {
    return <LoadingState label="Loading expense..." />;
  }

  if (isError || !expense) {
    return <ErrorState message={toApiError(error).message} onRetry={() => void refetch()} />;
  }

  // Recorded/cancelled expenses are not freely editable — bounce to the
  // read-only detail view instead (it offers Duplicate/Cancel as needed).
  if (expense.status !== "DRAFT") {
    return <Navigate to={`/expenses/${expense.id}`} replace />;
  }

  const handleSubmit = async (values: ExpenseFormValues, action: ExpenseSubmitAction) => {
    const updated = await updateExpense(expenseId, toExpensePayload(values));
    void queryClient.invalidateQueries({ queryKey: ["expenses"] });

    if (action === "record") {
      try {
        await recordExpense(updated.id);
        toast.success("Expense updated and recorded successfully.");
      } catch (recordError) {
        toast.error(`Saved as draft, but recording failed: ${toApiError(recordError).message}`);
      }
    } else {
      toast.success("Expense updated successfully.");
    }

    navigate(`/expenses/${updated.id}`);
  };

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <PageHeader
        title="Edit Expense"
        description={`Update draft expense ${expense.expense_number}.`}
      />
      <ExpenseForm
        defaultValues={expenseToFormValues(expense)}
        onSubmit={handleSubmit}
        allowRecord
      />
    </div>
  );
}

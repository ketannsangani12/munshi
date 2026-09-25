import { useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router";
import { toast } from "sonner";

import { PageHeader } from "@/components/common/PageHeader";
import {
  toExpensePayload,
  type ExpenseFormValues,
} from "@/features/expenses/expense-schema";
import { ExpenseForm, type ExpenseSubmitAction } from "@/features/expenses/ExpenseForm";
import { toApiError } from "@/services/apiClient";
import { createExpense, recordExpense } from "@/services/expenseService";

export default function ExpenseNewPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const handleSubmit = async (values: ExpenseFormValues, action: ExpenseSubmitAction) => {
    // Creation errors (validation, etc.) propagate to ExpenseForm's own
    // error banner — nothing has been persisted yet, so the form stays put.
    const expense = await createExpense(toExpensePayload(values));
    void queryClient.invalidateQueries({ queryKey: ["expenses"] });

    if (action === "record") {
      try {
        await recordExpense(expense.id);
        toast.success("Expense created and recorded successfully.");
      } catch (error) {
        // The draft itself was saved successfully — only recording failed —
        // so route to the new expense instead of stranding the user here.
        toast.error(`Saved as draft, but recording failed: ${toApiError(error).message}`);
      }
    } else {
      toast.success("Expense saved as draft.");
    }

    navigate(`/expenses/${expense.id}`);
  };

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <PageHeader title="New Expense" description="Record a new business expense." />
      <ExpenseForm onSubmit={handleSubmit} allowRecord />
    </div>
  );
}

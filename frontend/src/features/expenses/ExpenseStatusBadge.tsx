import { Badge } from "@/components/ui/badge";
import { EXPENSE_STATUS_LABELS, type ExpenseStatus } from "@/types/expense";

const VARIANT_BY_STATUS: Record<
  ExpenseStatus,
  "default" | "secondary" | "outline" | "success" | "warning" | "destructive"
> = {
  DRAFT: "secondary",
  RECORDED: "success",
  CANCELLED: "destructive",
};

export function ExpenseStatusBadge({ status }: { status: ExpenseStatus }) {
  return <Badge variant={VARIANT_BY_STATUS[status]}>{EXPENSE_STATUS_LABELS[status]}</Badge>;
}

/** Subtle full-row background tint for the expense list, keyed to the same status semantics as the badge above. */
export const EXPENSE_ROW_TINT_BY_STATUS: Record<ExpenseStatus, string> = {
  DRAFT: "",
  RECORDED: "",
  CANCELLED: "bg-muted/40 hover:bg-muted/60",
};

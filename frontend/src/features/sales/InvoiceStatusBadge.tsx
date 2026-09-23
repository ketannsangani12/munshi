import { Badge } from "@/components/ui/badge";
import { INVOICE_STATUS_LABELS, type InvoiceStatus } from "@/types/sales";

const VARIANT_BY_STATUS: Record<
  InvoiceStatus,
  "default" | "secondary" | "outline" | "success" | "warning" | "destructive"
> = {
  DRAFT: "secondary",
  UNPAID: "destructive",
  PARTIALLY_PAID: "warning",
  PAID: "success",
  OVERDUE: "destructive",
  CANCELLED: "secondary",
};

export function InvoiceStatusBadge({ status }: { status: InvoiceStatus }) {
  return <Badge variant={VARIANT_BY_STATUS[status]}>{INVOICE_STATUS_LABELS[status]}</Badge>;
}

/**
 * Subtle full-row background tint for the invoice list, keyed to the same
 * status semantics as the badge above — so a row's color and its badge
 * never disagree. Only DRAFT stays untinted (it isn't a real financial
 * record yet); every real status gets a low-opacity wash plus a slightly
 * stronger hover of the *same* color, overriding the table's default
 * neutral hover.
 */
export const INVOICE_ROW_TINT_BY_STATUS: Record<InvoiceStatus, string> = {
  DRAFT: "",
  // Lighter red than OVERDUE — still unpaid money owed, but not yet late.
  UNPAID: "bg-destructive/8 hover:bg-destructive/15",
  PARTIALLY_PAID: "bg-warning/10 hover:bg-warning/20",
  PAID: "bg-success/10 hover:bg-success/20",
  OVERDUE: "bg-destructive/15 hover:bg-destructive/25",
  CANCELLED: "bg-muted/40 hover:bg-muted/60",
};

import { Badge } from "@/components/ui/badge";
import { PURCHASE_BILL_STATUS_LABELS, type PurchaseBillStatus } from "@/types/purchaseBill";

const VARIANT_BY_STATUS: Record<
  PurchaseBillStatus,
  "default" | "secondary" | "outline" | "success" | "warning" | "destructive"
> = {
  DRAFT: "secondary",
  UNPAID: "destructive",
  PARTIALLY_PAID: "warning",
  PAID: "success",
  OVERDUE: "destructive",
  CANCELLED: "secondary",
};

export function PurchaseBillStatusBadge({ status }: { status: PurchaseBillStatus }) {
  return <Badge variant={VARIANT_BY_STATUS[status]}>{PURCHASE_BILL_STATUS_LABELS[status]}</Badge>;
}

/**
 * Subtle full-row background tint for the bill list, keyed to the same
 * status semantics as the badge above — mirrors
 * features/sales/InvoiceStatusBadge.tsx's INVOICE_ROW_TINT_BY_STATUS.
 */
export const PURCHASE_BILL_ROW_TINT_BY_STATUS: Record<PurchaseBillStatus, string> = {
  DRAFT: "",
  UNPAID: "bg-destructive/8 hover:bg-destructive/15",
  PARTIALLY_PAID: "bg-warning/10 hover:bg-warning/20",
  PAID: "bg-success/10 hover:bg-success/20",
  OVERDUE: "bg-destructive/15 hover:bg-destructive/25",
  CANCELLED: "bg-muted/40 hover:bg-muted/60",
};

import { Badge } from "@/components/ui/badge";
import { INVOICE_STATUS_LABELS, type InvoiceStatus } from "@/types/sales";

const VARIANT_BY_STATUS: Record<
  InvoiceStatus,
  "default" | "secondary" | "outline" | "success" | "warning" | "destructive"
> = {
  DRAFT: "secondary",
  UNPAID: "outline",
  PARTIALLY_PAID: "warning",
  PAID: "success",
  OVERDUE: "destructive",
  CANCELLED: "secondary",
};

export function InvoiceStatusBadge({ status }: { status: InvoiceStatus }) {
  return <Badge variant={VARIANT_BY_STATUS[status]}>{INVOICE_STATUS_LABELS[status]}</Badge>;
}

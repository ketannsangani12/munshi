import { Badge } from "@/components/ui/badge";
import { PAYMENT_STATUS_LABELS, type PaymentInStatus } from "@/types/payment";

const VARIANT_BY_STATUS: Record<PaymentInStatus, "secondary" | "success" | "destructive"> = {
  DRAFT: "secondary",
  RECEIVED: "success",
  CANCELLED: "destructive",
};

export function PaymentStatusBadge({ status }: { status: PaymentInStatus }) {
  return <Badge variant={VARIANT_BY_STATUS[status]}>{PAYMENT_STATUS_LABELS[status]}</Badge>;
}

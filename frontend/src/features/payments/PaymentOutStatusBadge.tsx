import { Badge } from "@/components/ui/badge";
import { PAYMENT_OUT_STATUS_LABELS, type PaymentOutStatus } from "@/types/payment";

const VARIANT_BY_STATUS: Record<PaymentOutStatus, "secondary" | "success" | "destructive"> = {
  DRAFT: "secondary",
  PAID: "success",
  CANCELLED: "destructive",
};

export function PaymentOutStatusBadge({ status }: { status: PaymentOutStatus }) {
  return <Badge variant={VARIANT_BY_STATUS[status]}>{PAYMENT_OUT_STATUS_LABELS[status]}</Badge>;
}

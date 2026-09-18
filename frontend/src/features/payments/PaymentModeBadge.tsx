import { Badge } from "@/components/ui/badge";
import { PAYMENT_MODE_LABELS, type PaymentMode } from "@/types/payment";

export function PaymentModeBadge({ mode }: { mode: PaymentMode }) {
  return <Badge variant="outline">{PAYMENT_MODE_LABELS[mode]}</Badge>;
}

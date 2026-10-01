import { Badge } from "@/components/ui/badge";
import { BANK_TRANSACTION_TYPE_LABELS, type BankAccountTransactionType } from "@/types/bankAccount";

const VARIANT_BY_TYPE: Record<BankAccountTransactionType, "outline" | "success" | "warning"> = {
  OPENING_BALANCE: "outline",
  PAYMENT_IN: "success",
  PAYMENT_OUT: "warning",
  EXPENSE: "warning",
};

export function BankTransactionTypeBadge({ type }: { type: BankAccountTransactionType }) {
  return <Badge variant={VARIANT_BY_TYPE[type]}>{BANK_TRANSACTION_TYPE_LABELS[type]}</Badge>;
}

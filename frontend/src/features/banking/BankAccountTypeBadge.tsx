import { Badge } from "@/components/ui/badge";
import { BANK_ACCOUNT_TYPE_LABELS, type BankAccountType } from "@/types/bankAccount";

const VARIANT_BY_TYPE: Record<BankAccountType, "default" | "secondary"> = {
  BANK: "default",
  CASH: "secondary",
};

export function BankAccountTypeBadge({ accountType }: { accountType: BankAccountType }) {
  return (
    <Badge variant={VARIANT_BY_TYPE[accountType]}>{BANK_ACCOUNT_TYPE_LABELS[accountType]}</Badge>
  );
}

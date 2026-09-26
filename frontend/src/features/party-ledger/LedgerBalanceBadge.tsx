import { Badge } from "@/components/ui/badge";
import type { LedgerBalanceLabel } from "@/types/partyLedger";

const VARIANT_BY_LABEL: Record<LedgerBalanceLabel, "warning" | "success" | "secondary"> = {
  Receivable: "warning",
  Payable: "warning",
  Advance: "success",
  Settled: "secondary",
};

/**
 * Makes the running/closing balance's meaning obvious rather than showing
 * a bare, ambiguous number (spec §24) — "Receivable"/"Payable" when the
 * balance is in this ledger's normal direction, "Advance" when the party
 * is actually in credit (an overpayment or over-return), "Settled" at
 * exactly zero.
 */
export function LedgerBalanceBadge({ label }: { label: LedgerBalanceLabel }) {
  return <Badge variant={VARIANT_BY_LABEL[label]}>{label}</Badge>;
}

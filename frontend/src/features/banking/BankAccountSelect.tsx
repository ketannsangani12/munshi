import { useQuery } from "@tanstack/react-query";

import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { listBankAccounts } from "@/services/bankAccountService";
import type { BankAccountType } from "@/types/bankAccount";

function formatCurrency(amount: string): string {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
  }).format(Number(amount));
}

interface BankAccountSelectProps {
  value: number | null;
  onChange: (accountId: number | null) => void;
  /** Restrict the dropdown to one account type — e.g. Cash payment mode only shows CASH accounts. */
  accountType?: BankAccountType;
  id?: string;
  disabled?: boolean;
  "aria-invalid"?: boolean;
}

/**
 * Reusable bank/cash account picker shared by the Payment In, Payment Out,
 * and Expense forms (spec §24/§25). A company's accounts are a small,
 * fully-shown reference list (like Payment Terms), so a plain dropdown is
 * the right amount of complexity — same reasoning as PaymentTermSelect.
 */
export function BankAccountSelect({
  value,
  onChange,
  accountType,
  id,
  disabled = false,
  ...ariaProps
}: BankAccountSelectProps) {
  const { data, isLoading } = useQuery({
    queryKey: ["bank-accounts", "select"],
    queryFn: () => listBankAccounts(),
    staleTime: 30_000,
  });

  const allAccounts = data ?? [];
  // Active accounts of the requested type only, except the currently
  // selected one even if it's since been deactivated — an existing
  // transaction already pointing at it must still be able to display and
  // re-save it (mirrors PaymentTermSelect's own widening).
  const accounts = allAccounts.filter((account) => {
    if (account.id === value) return true;
    if (!account.is_active) return false;
    if (accountType && account.account_type !== accountType) return false;
    return true;
  });
  const isEmpty = !isLoading && accounts.length === 0;
  const selected = accounts.find((account) => account.id === value);

  return (
    <div className="space-y-1">
      <Select
        value={value !== null ? String(value) : undefined}
        onValueChange={(next) => onChange(Number(next))}
        disabled={disabled || isLoading || isEmpty}
      >
        <SelectTrigger id={id} {...ariaProps}>
          <SelectValue
            placeholder={
              isLoading
                ? "Loading accounts..."
                : isEmpty
                  ? "No accounts yet — add one under Banking"
                  : "Select an account..."
            }
          />
        </SelectTrigger>
        <SelectContent>
          {accounts.map((account) => (
            <SelectItem key={account.id} value={String(account.id)}>
              {account.account_name}
              {!account.is_active && " (Inactive)"}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
      {/* Informational only — the backend recomputes the balance itself. */}
      {selected && (
        <p className="text-muted-foreground text-xs">
          Current balance: {formatCurrency(selected.current_balance)}
        </p>
      )}
    </div>
  );
}

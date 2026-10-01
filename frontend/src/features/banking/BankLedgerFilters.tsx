import { X } from "lucide-react";

import { Button } from "@/components/ui/button";
import { DatePicker } from "@/components/ui/date-picker";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  BANK_TRANSACTION_TYPE_LABELS,
  type BankAccountListItem,
  type BankAccountTransactionType,
} from "@/types/bankAccount";

export interface BankLedgerFiltersValue {
  accountId: number | null;
  fromDate: string;
  toDate: string;
  transactionType: BankAccountTransactionType | "ALL";
  search: string;
}

interface BankLedgerFiltersProps {
  value: BankLedgerFiltersValue;
  onChange: (value: BankLedgerFiltersValue) => void;
  /** Every company account, inactive ones included — their history stays viewable. */
  accounts: BankAccountListItem[];
  isLoadingAccounts: boolean;
}

export function BankLedgerFilters({
  value,
  onChange,
  accounts,
  isLoadingAccounts,
}: BankLedgerFiltersProps) {
  const hasFilters =
    value.fromDate !== "" ||
    value.toDate !== "" ||
    value.transactionType !== "ALL" ||
    value.search !== "";

  return (
    <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-center">
      <Select
        value={value.accountId !== null ? String(value.accountId) : undefined}
        onValueChange={(next) => onChange({ ...value, accountId: Number(next) })}
        disabled={isLoadingAccounts || accounts.length === 0}
      >
        <SelectTrigger className="sm:w-60" aria-label="Account">
          <SelectValue
            placeholder={
              isLoadingAccounts
                ? "Loading accounts..."
                : accounts.length === 0
                  ? "No accounts yet"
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

      <div className="flex items-center gap-2">
        <DatePicker
          value={value.fromDate}
          onChange={(fromDate) => onChange({ ...value, fromDate })}
          placeholder="From"
          className="sm:w-40"
          aria-label="From date"
        />
        <span className="text-muted-foreground text-sm">to</span>
        <DatePicker
          value={value.toDate}
          onChange={(toDate) => onChange({ ...value, toDate })}
          placeholder="To"
          className="sm:w-40"
          aria-label="To date"
        />
      </div>

      <Select
        value={value.transactionType}
        onValueChange={(transactionType: BankAccountTransactionType | "ALL") =>
          onChange({ ...value, transactionType })
        }
      >
        <SelectTrigger className="sm:w-44" aria-label="Transaction type">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value="ALL">All Transactions</SelectItem>
          {Object.entries(BANK_TRANSACTION_TYPE_LABELS).map(([type, label]) => (
            <SelectItem key={type} value={type}>
              {label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>

      <Input
        placeholder="Search number, party, description..."
        value={value.search}
        onChange={(e) => onChange({ ...value, search: e.target.value })}
        className="sm:max-w-xs"
      />

      {hasFilters && (
        <Button
          variant="ghost"
          size="sm"
          onClick={() =>
            onChange({ ...value, fromDate: "", toDate: "", transactionType: "ALL", search: "" })
          }
        >
          <X className="size-4" />
          Reset
        </Button>
      )}
    </div>
  );
}

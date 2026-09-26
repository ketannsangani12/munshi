import { X } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";

export type BankAccountTypeFilter = "ALL" | "BANK" | "CASH";
export type BankAccountStatusFilter = "ALL" | "ACTIVE" | "INACTIVE";

export interface BankAccountFiltersValue {
  search: string;
  accountType: BankAccountTypeFilter;
  status: BankAccountStatusFilter;
}

export const DEFAULT_BANK_ACCOUNT_FILTERS: BankAccountFiltersValue = {
  search: "",
  accountType: "ALL",
  status: "ALL",
};

interface BankAccountFiltersProps {
  value: BankAccountFiltersValue;
  onChange: (value: BankAccountFiltersValue) => void;
}

/** Search box + account type / status filters for the Bank Accounts list page. */
export function BankAccountFilters({ value, onChange }: BankAccountFiltersProps) {
  const hasActiveFilters =
    value.search !== "" || value.accountType !== "ALL" || value.status !== "ALL";

  return (
    <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
      <Input
        placeholder="Search accounts..."
        value={value.search}
        onChange={(e) => onChange({ ...value, search: e.target.value })}
        className="sm:max-w-xs"
      />

      <Select
        value={value.accountType}
        onValueChange={(accountType: BankAccountTypeFilter) => onChange({ ...value, accountType })}
      >
        <SelectTrigger className="sm:w-36">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value="ALL">All Types</SelectItem>
          <SelectItem value="BANK">Bank</SelectItem>
          <SelectItem value="CASH">Cash</SelectItem>
        </SelectContent>
      </Select>

      <Select
        value={value.status}
        onValueChange={(status: BankAccountStatusFilter) => onChange({ ...value, status })}
      >
        <SelectTrigger className="sm:w-36">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value="ALL">All Status</SelectItem>
          <SelectItem value="ACTIVE">Active</SelectItem>
          <SelectItem value="INACTIVE">Inactive</SelectItem>
        </SelectContent>
      </Select>

      {hasActiveFilters && (
        <Button variant="ghost" size="sm" onClick={() => onChange(DEFAULT_BANK_ACCOUNT_FILTERS)}>
          <X className="size-4" />
          Clear filters
        </Button>
      )}
    </div>
  );
}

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
import { PartySelect } from "@/features/parties/PartySelect";
import { PAYMENT_MODE_LABELS } from "@/types/payment";
import { EXPENSE_STATUS_LABELS, type ExpenseStatus } from "@/types/expense";

import { ExpenseCategorySelect } from "./ExpenseCategorySelect";

export type ExpenseStatusFilter = "ALL" | ExpenseStatus;
export type ExpensePaymentModeFilter = "ALL" | "CASH" | "BANK" | "UPI" | "CHEQUE" | "OTHER";

export interface ExpenseFiltersValue {
  search: string;
  status: ExpenseStatusFilter;
  categoryId: number;
  partyId: number | null;
  paymentMode: ExpensePaymentModeFilter;
  dateFrom: string;
  dateTo: string;
}

export const DEFAULT_EXPENSE_FILTERS: ExpenseFiltersValue = {
  search: "",
  status: "ALL",
  categoryId: 0,
  partyId: null,
  paymentMode: "ALL",
  dateFrom: "",
  dateTo: "",
};

interface ExpenseFiltersProps {
  value: ExpenseFiltersValue;
  onChange: (value: ExpenseFiltersValue) => void;
}

/** Search box + category / party / payment-mode / status / date-range filters for the Expenses list page. */
export function ExpenseFilters({ value, onChange }: ExpenseFiltersProps) {
  const hasActiveFilters =
    value.search !== "" ||
    value.status !== "ALL" ||
    value.categoryId !== 0 ||
    value.partyId !== null ||
    value.paymentMode !== "ALL" ||
    value.dateFrom !== "" ||
    value.dateTo !== "";

  return (
    <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-center">
      <Input
        placeholder="Search expense #, description, reference..."
        value={value.search}
        onChange={(e) => onChange({ ...value, search: e.target.value })}
        className="sm:max-w-xs"
      />

      <div className="sm:w-44">
        <ExpenseCategorySelect
          value={value.categoryId}
          onChange={(categoryId) => onChange({ ...value, categoryId })}
        />
      </div>

      <div className="sm:w-48">
        <PartySelect
          value={value.partyId}
          onChange={(partyId) => onChange({ ...value, partyId })}
          placeholder="All Parties"
        />
      </div>

      <Select
        value={value.paymentMode}
        onValueChange={(paymentMode: ExpensePaymentModeFilter) =>
          onChange({ ...value, paymentMode })
        }
      >
        <SelectTrigger className="sm:w-40">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value="ALL">All Payment Modes</SelectItem>
          {Object.entries(PAYMENT_MODE_LABELS).map(([mode, label]) => (
            <SelectItem key={mode} value={mode}>
              {label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>

      <Select
        value={value.status}
        onValueChange={(status: ExpenseStatusFilter) => onChange({ ...value, status })}
      >
        <SelectTrigger className="sm:w-40">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value="ALL">All Status</SelectItem>
          {Object.entries(EXPENSE_STATUS_LABELS).map(([status, label]) => (
            <SelectItem key={status} value={status}>
              {label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>

      <div className="flex items-center gap-2">
        <DatePicker
          value={value.dateFrom}
          onChange={(dateFrom) => onChange({ ...value, dateFrom })}
          placeholder="From"
          className="sm:w-40"
          aria-label="From date"
        />
        <span className="text-muted-foreground text-sm">to</span>
        <DatePicker
          value={value.dateTo}
          onChange={(dateTo) => onChange({ ...value, dateTo })}
          placeholder="To"
          className="sm:w-40"
          aria-label="To date"
        />
      </div>

      {hasActiveFilters && (
        <Button variant="ghost" size="sm" onClick={() => onChange(DEFAULT_EXPENSE_FILTERS)}>
          <X className="size-4" />
          Clear filters
        </Button>
      )}
    </div>
  );
}

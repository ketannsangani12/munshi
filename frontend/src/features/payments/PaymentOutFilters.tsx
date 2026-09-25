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
import {
  PAYMENT_MODE_LABELS,
  PAYMENT_OUT_STATUS_LABELS,
  type PaymentMode,
  type PaymentOutStatus,
} from "@/types/payment";

export type PaymentOutStatusFilter = "ALL" | PaymentOutStatus;
export type PaymentModeFilter = "ALL" | PaymentMode;

export interface PaymentOutFiltersValue {
  search: string;
  status: PaymentOutStatusFilter;
  paymentMode: PaymentModeFilter;
  partyId: number | null;
  dateFrom: string;
  dateTo: string;
}

export const DEFAULT_PAYMENT_OUT_FILTERS: PaymentOutFiltersValue = {
  search: "",
  status: "ALL",
  paymentMode: "ALL",
  partyId: null,
  dateFrom: "",
  dateTo: "",
};

interface PaymentOutFiltersProps {
  value: PaymentOutFiltersValue;
  onChange: (value: PaymentOutFiltersValue) => void;
}

/** Search box + status / payment mode / party / date-range filters for the Payment Out list page. */
export function PaymentOutFilters({ value, onChange }: PaymentOutFiltersProps) {
  const hasActiveFilters =
    value.search !== "" ||
    value.status !== "ALL" ||
    value.paymentMode !== "ALL" ||
    value.partyId !== null ||
    value.dateFrom !== "" ||
    value.dateTo !== "";

  return (
    <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-center">
      <Input
        placeholder="Search payment # or supplier..."
        value={value.search}
        onChange={(e) => onChange({ ...value, search: e.target.value })}
        className="sm:max-w-xs"
      />

      <Select
        value={value.status}
        onValueChange={(status: PaymentOutStatusFilter) => onChange({ ...value, status })}
      >
        <SelectTrigger className="sm:w-40">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value="ALL">All Status</SelectItem>
          {Object.entries(PAYMENT_OUT_STATUS_LABELS).map(([status, label]) => (
            <SelectItem key={status} value={status}>
              {label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>

      <Select
        value={value.paymentMode}
        onValueChange={(paymentMode: PaymentModeFilter) => onChange({ ...value, paymentMode })}
      >
        <SelectTrigger className="sm:w-36">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value="ALL">All Modes</SelectItem>
          {Object.entries(PAYMENT_MODE_LABELS).map(([mode, label]) => (
            <SelectItem key={mode} value={mode}>
              {label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>

      <div className="sm:w-48">
        <PartySelect
          value={value.partyId}
          onChange={(partyId) => onChange({ ...value, partyId })}
          filterType="SUPPLIER"
          placeholder="All Suppliers"
        />
      </div>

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
        <Button variant="ghost" size="sm" onClick={() => onChange(DEFAULT_PAYMENT_OUT_FILTERS)}>
          <X className="size-4" />
          Clear filters
        </Button>
      )}
    </div>
  );
}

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
import { INVOICE_STATUS_LABELS, type InvoiceStatus } from "@/types/sales";

export type InvoiceStatusFilter = "ALL" | InvoiceStatus;

export interface InvoiceFiltersValue {
  search: string;
  status: InvoiceStatusFilter;
  partyId: number | null;
  dateFrom: string;
  dateTo: string;
}

export const DEFAULT_INVOICE_FILTERS: InvoiceFiltersValue = {
  search: "",
  status: "ALL",
  partyId: null,
  dateFrom: "",
  dateTo: "",
};

interface InvoiceFiltersProps {
  value: InvoiceFiltersValue;
  onChange: (value: InvoiceFiltersValue) => void;
}

/** Search box + status / date-range filters for the Sales Invoices list page. */
export function InvoiceFilters({ value, onChange }: InvoiceFiltersProps) {
  const hasActiveFilters =
    value.search !== "" ||
    value.status !== "ALL" ||
    value.partyId !== null ||
    value.dateFrom !== "" ||
    value.dateTo !== "";

  return (
    <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-center">
      <Input
        placeholder="Search invoice # or party..."
        value={value.search}
        onChange={(e) => onChange({ ...value, search: e.target.value })}
        className="sm:max-w-xs"
      />

      <Select
        value={value.status}
        onValueChange={(status: InvoiceStatusFilter) => onChange({ ...value, status })}
      >
        <SelectTrigger className="sm:w-44">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value="ALL">All Status</SelectItem>
          {Object.entries(INVOICE_STATUS_LABELS).map(([status, label]) => (
            <SelectItem key={status} value={status}>
              {label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>

      <div className="sm:w-48">
        <PartySelect
          value={value.partyId}
          onChange={(partyId) => onChange({ ...value, partyId })}
          filterType="CUSTOMER"
          placeholder="All Customers"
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
        <Button variant="ghost" size="sm" onClick={() => onChange(DEFAULT_INVOICE_FILTERS)}>
          <X className="size-4" />
          Clear filters
        </Button>
      )}
    </div>
  );
}

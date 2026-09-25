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
  CREDIT_NOTE_REASON_LABELS,
  CREDIT_NOTE_STATUS_LABELS,
  type CreditNoteReason,
  type CreditNoteStatus,
} from "@/types/creditNote";

export type CreditNoteStatusFilter = "ALL" | CreditNoteStatus;
export type CreditNoteReasonFilter = "ALL" | CreditNoteReason;

export interface CreditNoteFiltersValue {
  search: string;
  status: CreditNoteStatusFilter;
  reason: CreditNoteReasonFilter;
  partyId: number | null;
  dateFrom: string;
  dateTo: string;
}

export const DEFAULT_CREDIT_NOTE_FILTERS: CreditNoteFiltersValue = {
  search: "",
  status: "ALL",
  reason: "ALL",
  partyId: null,
  dateFrom: "",
  dateTo: "",
};

interface CreditNoteFiltersProps {
  value: CreditNoteFiltersValue;
  onChange: (value: CreditNoteFiltersValue) => void;
}

/** Search box + customer / status / reason / date-range filters for the Credit Notes list page. */
export function CreditNoteFilters({ value, onChange }: CreditNoteFiltersProps) {
  const hasActiveFilters =
    value.search !== "" ||
    value.status !== "ALL" ||
    value.reason !== "ALL" ||
    value.partyId !== null ||
    value.dateFrom !== "" ||
    value.dateTo !== "";

  return (
    <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-center">
      <Input
        placeholder="Search CN #, invoice #, customer..."
        value={value.search}
        onChange={(e) => onChange({ ...value, search: e.target.value })}
        className="sm:max-w-xs"
      />

      <div className="sm:w-48">
        <PartySelect
          value={value.partyId}
          onChange={(partyId) => onChange({ ...value, partyId })}
          filterType="CUSTOMER"
          placeholder="All Customers"
        />
      </div>

      <Select
        value={value.reason}
        onValueChange={(reason: CreditNoteReasonFilter) => onChange({ ...value, reason })}
      >
        <SelectTrigger className="sm:w-44">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value="ALL">All Reasons</SelectItem>
          {Object.entries(CREDIT_NOTE_REASON_LABELS).map(([reason, label]) => (
            <SelectItem key={reason} value={reason}>
              {label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>

      <Select
        value={value.status}
        onValueChange={(status: CreditNoteStatusFilter) => onChange({ ...value, status })}
      >
        <SelectTrigger className="sm:w-44">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value="ALL">All Status</SelectItem>
          {Object.entries(CREDIT_NOTE_STATUS_LABELS).map(([status, label]) => (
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
        <Button variant="ghost" size="sm" onClick={() => onChange(DEFAULT_CREDIT_NOTE_FILTERS)}>
          <X className="size-4" />
          Clear filters
        </Button>
      )}
    </div>
  );
}

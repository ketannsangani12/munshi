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
  DEBIT_NOTE_REASON_LABELS,
  DEBIT_NOTE_STATUS_LABELS,
  type DebitNoteReason,
  type DebitNoteStatus,
} from "@/types/debitNote";

export type DebitNoteStatusFilter = "ALL" | DebitNoteStatus;
export type DebitNoteReasonFilter = "ALL" | DebitNoteReason;

export interface DebitNoteFiltersValue {
  search: string;
  status: DebitNoteStatusFilter;
  reason: DebitNoteReasonFilter;
  partyId: number | null;
  dateFrom: string;
  dateTo: string;
}

export const DEFAULT_DEBIT_NOTE_FILTERS: DebitNoteFiltersValue = {
  search: "",
  status: "ALL",
  reason: "ALL",
  partyId: null,
  dateFrom: "",
  dateTo: "",
};

interface DebitNoteFiltersProps {
  value: DebitNoteFiltersValue;
  onChange: (value: DebitNoteFiltersValue) => void;
}

/** Search box + supplier / status / reason / date-range filters for the Debit Notes list page. */
export function DebitNoteFilters({ value, onChange }: DebitNoteFiltersProps) {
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
        placeholder="Search DN #, bill #, supplier..."
        value={value.search}
        onChange={(e) => onChange({ ...value, search: e.target.value })}
        className="sm:max-w-xs"
      />

      <div className="sm:w-48">
        <PartySelect
          value={value.partyId}
          onChange={(partyId) => onChange({ ...value, partyId })}
          filterType="SUPPLIER"
          placeholder="All Suppliers"
        />
      </div>

      <Select
        value={value.reason}
        onValueChange={(reason: DebitNoteReasonFilter) => onChange({ ...value, reason })}
      >
        <SelectTrigger className="sm:w-44">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value="ALL">All Reasons</SelectItem>
          {Object.entries(DEBIT_NOTE_REASON_LABELS).map(([reason, label]) => (
            <SelectItem key={reason} value={reason}>
              {label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>

      <Select
        value={value.status}
        onValueChange={(status: DebitNoteStatusFilter) => onChange({ ...value, status })}
      >
        <SelectTrigger className="sm:w-44">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value="ALL">All Status</SelectItem>
          {Object.entries(DEBIT_NOTE_STATUS_LABELS).map(([status, label]) => (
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
        <Button variant="ghost" size="sm" onClick={() => onChange(DEFAULT_DEBIT_NOTE_FILTERS)}>
          <X className="size-4" />
          Clear filters
        </Button>
      )}
    </div>
  );
}

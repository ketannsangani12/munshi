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
  STOCK_ADJUSTMENT_REASON_LABELS,
  STOCK_ADJUSTMENT_STATUS_LABELS,
  type StockAdjustmentReason,
  type StockAdjustmentStatus,
} from "@/types/inventory";

export type StockAdjustmentStatusFilter = "ALL" | StockAdjustmentStatus;
export type StockAdjustmentReasonFilter = "ALL" | StockAdjustmentReason;

export interface StockAdjustmentFiltersValue {
  search: string;
  status: StockAdjustmentStatusFilter;
  reason: StockAdjustmentReasonFilter;
  dateFrom: string;
  dateTo: string;
}

export const DEFAULT_STOCK_ADJUSTMENT_FILTERS: StockAdjustmentFiltersValue = {
  search: "",
  status: "ALL",
  reason: "ALL",
  dateFrom: "",
  dateTo: "",
};

interface StockAdjustmentFiltersProps {
  value: StockAdjustmentFiltersValue;
  onChange: (value: StockAdjustmentFiltersValue) => void;
}

/** Search box + status / reason / date-range filters for the Stock Adjustments list page. */
export function StockAdjustmentFilters({ value, onChange }: StockAdjustmentFiltersProps) {
  const hasActiveFilters =
    value.search !== "" ||
    value.status !== "ALL" ||
    value.reason !== "ALL" ||
    value.dateFrom !== "" ||
    value.dateTo !== "";

  return (
    <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-center">
      <Input
        placeholder="Search adjustment #..."
        value={value.search}
        onChange={(e) => onChange({ ...value, search: e.target.value })}
        className="sm:max-w-xs"
      />

      <Select
        value={value.reason}
        onValueChange={(reason: StockAdjustmentReasonFilter) => onChange({ ...value, reason })}
      >
        <SelectTrigger className="sm:w-48">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value="ALL">All Reasons</SelectItem>
          {Object.entries(STOCK_ADJUSTMENT_REASON_LABELS).map(([reason, label]) => (
            <SelectItem key={reason} value={reason}>
              {label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>

      <Select
        value={value.status}
        onValueChange={(status: StockAdjustmentStatusFilter) => onChange({ ...value, status })}
      >
        <SelectTrigger className="sm:w-44">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value="ALL">All Status</SelectItem>
          {Object.entries(STOCK_ADJUSTMENT_STATUS_LABELS).map(([status, label]) => (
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
        <Button
          variant="ghost"
          size="sm"
          onClick={() => onChange(DEFAULT_STOCK_ADJUSTMENT_FILTERS)}
        >
          <X className="size-4" />
          Clear filters
        </Button>
      )}
    </div>
  );
}

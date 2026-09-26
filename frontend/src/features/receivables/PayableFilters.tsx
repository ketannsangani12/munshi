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
import { AGING_BUCKET_LABELS, type AgingBucket, type DueStatus } from "@/types/receivablePayable";

export interface PayableFiltersValue {
  supplierId: number | null;
  asOfDate: string;
  dueStatus: DueStatus;
  agingBucket: "ALL" | AgingBucket;
  dateFrom: string;
  dateTo: string;
  search: string;
}

interface PayableFiltersProps {
  value: PayableFiltersValue;
  onChange: (value: PayableFiltersValue) => void;
  /** Omit the supplier picker on a page that's already scoped to one supplier. */
  showSupplierFilter?: boolean;
}

/** The Payable mirror of ReceivableFilters.tsx — see that file for the precedent this follows. */
export function PayableFilters({ value, onChange, showSupplierFilter = true }: PayableFiltersProps) {
  const hasExtraFilters =
    value.dueStatus !== "ALL" ||
    value.agingBucket !== "ALL" ||
    value.dateFrom !== "" ||
    value.dateTo !== "" ||
    value.search !== "";

  return (
    <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-center">
      {showSupplierFilter && (
        <div className="sm:w-56">
          <PartySelect
            value={value.supplierId}
            onChange={(supplierId) => onChange({ ...value, supplierId })}
            filterType="SUPPLIER"
            placeholder="All Suppliers"
          />
        </div>
      )}

      <Input
        placeholder="Search bill #, supplier..."
        value={value.search}
        onChange={(e) => onChange({ ...value, search: e.target.value })}
        className="sm:max-w-xs"
      />

      <div className="flex items-center gap-2">
        <span className="text-muted-foreground text-sm">As Of</span>
        <DatePicker
          value={value.asOfDate}
          onChange={(asOfDate) => onChange({ ...value, asOfDate })}
          className="sm:w-40"
          aria-label="As of date"
        />
      </div>

      <Select
        value={value.dueStatus}
        onValueChange={(dueStatus: DueStatus) => onChange({ ...value, dueStatus })}
      >
        <SelectTrigger className="sm:w-40">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value="ALL">All Status</SelectItem>
          <SelectItem value="NOT_DUE">Not Due</SelectItem>
          <SelectItem value="DUE_TODAY">Due Today</SelectItem>
          <SelectItem value="OVERDUE">Overdue</SelectItem>
        </SelectContent>
      </Select>

      <Select
        value={value.agingBucket}
        onValueChange={(agingBucket: "ALL" | AgingBucket) => onChange({ ...value, agingBucket })}
      >
        <SelectTrigger className="sm:w-48">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value="ALL">All Aging Buckets</SelectItem>
          {Object.entries(AGING_BUCKET_LABELS).map(([bucket, label]) => (
            <SelectItem key={bucket} value={bucket}>
              {label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>

      <div className="flex items-center gap-2">
        <DatePicker
          value={value.dateFrom}
          onChange={(dateFrom) => onChange({ ...value, dateFrom })}
          placeholder="Bill From"
          className="sm:w-40"
          aria-label="Bill date from"
        />
        <span className="text-muted-foreground text-sm">to</span>
        <DatePicker
          value={value.dateTo}
          onChange={(dateTo) => onChange({ ...value, dateTo })}
          placeholder="Bill To"
          className="sm:w-40"
          aria-label="Bill date to"
        />
      </div>

      {hasExtraFilters && (
        <Button
          variant="ghost"
          size="sm"
          onClick={() =>
            onChange({
              ...value,
              dueStatus: "ALL",
              agingBucket: "ALL",
              dateFrom: "",
              dateTo: "",
              search: "",
            })
          }
        >
          <X className="size-4" />
          Clear filters
        </Button>
      )}
    </div>
  );
}

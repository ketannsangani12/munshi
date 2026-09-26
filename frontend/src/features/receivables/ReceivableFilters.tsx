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

export interface ReceivableFiltersValue {
  customerId: number | null;
  asOfDate: string;
  dueStatus: DueStatus;
  agingBucket: "ALL" | AgingBucket;
  dateFrom: string;
  dateTo: string;
  search: string;
}

interface ReceivableFiltersProps {
  value: ReceivableFiltersValue;
  onChange: (value: ReceivableFiltersValue) => void;
  /** Omit the customer picker on a page that's already scoped to one customer. */
  showCustomerFilter?: boolean;
}

/** Search box + customer / as-of-date / due-status / aging-bucket / date-range filters (spec §34/§35). */
export function ReceivableFilters({
  value,
  onChange,
  showCustomerFilter = true,
}: ReceivableFiltersProps) {
  const hasExtraFilters =
    value.dueStatus !== "ALL" ||
    value.agingBucket !== "ALL" ||
    value.dateFrom !== "" ||
    value.dateTo !== "" ||
    value.search !== "";

  return (
    <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-center">
      {showCustomerFilter && (
        <div className="sm:w-56">
          <PartySelect
            value={value.customerId}
            onChange={(customerId) => onChange({ ...value, customerId })}
            filterType="CUSTOMER"
            placeholder="All Customers"
          />
        </div>
      )}

      <Input
        placeholder="Search invoice #, customer..."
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
          placeholder="Invoice From"
          className="sm:w-40"
          aria-label="Invoice date from"
        />
        <span className="text-muted-foreground text-sm">to</span>
        <DatePicker
          value={value.dateTo}
          onChange={(dateTo) => onChange({ ...value, dateTo })}
          placeholder="Invoice To"
          className="sm:w-40"
          aria-label="Invoice date to"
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

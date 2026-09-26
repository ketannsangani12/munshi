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

export type PartyStatusFilter = "ALL" | "ACTIVE" | "INACTIVE";

export interface PartyFiltersValue {
  search: string;
  status: PartyStatusFilter;
}

export const DEFAULT_PARTY_FILTERS: PartyFiltersValue = {
  search: "",
  status: "ALL",
};

interface PartyFiltersProps {
  value: PartyFiltersValue;
  onChange: (value: PartyFiltersValue) => void;
}

/** Search box + status filter shared by the Customers/Suppliers tabs on the Parties list page. */
export function PartyFilters({ value, onChange }: PartyFiltersProps) {
  const hasActiveFilters = value.search !== "" || value.status !== "ALL";

  return (
    <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
      <Input
        placeholder="Search parties..."
        value={value.search}
        onChange={(e) => onChange({ ...value, search: e.target.value })}
        className="sm:max-w-xs"
      />

      <Select
        value={value.status}
        onValueChange={(status: PartyStatusFilter) => onChange({ ...value, status })}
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
        <Button variant="ghost" size="sm" onClick={() => onChange(DEFAULT_PARTY_FILTERS)}>
          <X className="size-4" />
          Clear filters
        </Button>
      )}
    </div>
  );
}

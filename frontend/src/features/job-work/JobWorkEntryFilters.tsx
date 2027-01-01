import { useQuery } from "@tanstack/react-query";
import { X } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { PartySelect } from "@/features/parties/PartySelect";
import { getParty } from "@/services/partyService";
import { JOB_WORK_STATUS_LABELS, type JobWorkEntryListParams } from "@/types/jobWorkEntry";

import { AssignmentFilters } from "./AssignmentFilters";

type EntryFilters = Pick<
  JobWorkEntryListParams,
  "search" | "party" | "status" | "machine" | "karigar" | "delivery_status"
>;

interface JobWorkEntryFiltersProps {
  filters: EntryFilters;
  onChange: (field: keyof EntryFilters, value: string | number | null) => void;
  onClear?: () => void;
}

export function JobWorkEntryFilters({ filters, onChange, onClear }: JobWorkEntryFiltersProps) {
  const partyId = filters.party ?? 0;
  const party = useQuery({
    queryKey: ["parties", "detail", partyId],
    queryFn: () => getParty(partyId),
    enabled: partyId > 0,
  });
  return (
    <div className="space-y-3">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-[minmax(0,2fr)_repeat(5,minmax(0,1fr))]">
        <div className="min-w-0 space-y-2 sm:col-span-2 lg:col-span-1">
          <Label htmlFor="entry_search">Search</Label>
          <Input
            id="entry_search"
            type="search"
            placeholder="Search party, challan or design number..."
            value={filters.search ?? ""}
            onChange={(event) => onChange("search", event.target.value)}
          />
        </div>
        <div className="min-w-0 space-y-2">
          <Label htmlFor="entry_party_filter">Party</Label>
          <PartySelect
            id="entry_party_filter"
            value={filters.party ?? null}
            includeInactive
            valueLabel={party.data?.name ?? (partyId ? `Party #${partyId}` : undefined)}
            placeholder="All parties"
            onChange={(value) => onChange("party", value)}
          />
        </div>
        <div className="space-y-2">
          <Label htmlFor="entry_status">Production Status</Label>
          <Select
            value={filters.status ?? "all"}
            onValueChange={(value) => onChange("status", value === "all" ? null : value)}
          >
            <SelectTrigger id="entry_status" className="w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All statuses</SelectItem>
              {Object.entries(JOB_WORK_STATUS_LABELS).map(([status, label]) => (
                <SelectItem key={status} value={status}>
                  {label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        <div className="space-y-2">
          <Label htmlFor="entry_delivery_status">Delivery Status</Label>
          <Select
            value={filters.delivery_status ?? "all"}
            onValueChange={(value) => onChange("delivery_status", value === "all" ? null : value)}
          >
            <SelectTrigger id="entry_delivery_status" className="w-full"><SelectValue /></SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All delivery statuses</SelectItem>
              <SelectItem value="PENDING">Pending</SelectItem>
              <SelectItem value="READY_TO_DELIVER">Ready to Deliver</SelectItem>
              <SelectItem value="PARTIALLY_DELIVERED">Partially Delivered</SelectItem>
              <SelectItem value="DELIVERED">Delivered</SelectItem>
            </SelectContent>
          </Select>
        </div>
        <AssignmentFilters
          machine={filters.machine ?? 0}
          karigar={filters.karigar ?? 0}
          onChange={onChange}
        />
      </div>

      {onClear && (
        <Button type="button" variant="ghost" size="sm" onClick={onClear}>
          <X className="size-4" />
          Clear filters
        </Button>
      )}
    </div>
  );
}

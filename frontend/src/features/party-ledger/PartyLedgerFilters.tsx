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
import type { PartyListItem } from "@/types/party";
import {
  CUSTOMER_ENTRY_TYPES,
  LEDGER_ENTRY_TYPE_LABELS,
  SUPPLIER_ENTRY_TYPES,
  type LedgerEntryType,
  type LedgerType,
} from "@/types/partyLedger";

export interface PartyLedgerFiltersValue {
  partyId: number | null;
  ledgerType: LedgerType;
  dateFrom: string;
  dateTo: string;
  transactionType: "ALL" | LedgerEntryType;
  search: string;
}

interface PartyLedgerFiltersProps {
  value: PartyLedgerFiltersValue;
  onChange: (value: PartyLedgerFiltersValue) => void;
  onPartyChange: (partyId: number | null, party: PartyListItem | null) => void;
  /** Only a BOTH party needs an explicit Customer/Supplier toggle (spec §8/§22). */
  showLedgerTypeToggle: boolean;
  /** The selected party's name, for display before PartySelect's own search has resolved it (e.g. a ?party= preselect). */
  partyName?: string;
}

/**
 * Party Ledger's top filter row: party selector, Customer/Supplier
 * perspective toggle (BOTH parties only), date range, transaction type,
 * and free-text search (spec §21/§26).
 */
export function PartyLedgerFilters({
  value,
  onChange,
  onPartyChange,
  showLedgerTypeToggle,
  partyName,
}: PartyLedgerFiltersProps) {
  const entryTypeOptions = value.ledgerType === "CUSTOMER" ? CUSTOMER_ENTRY_TYPES : SUPPLIER_ENTRY_TYPES;
  const hasTableFilters = value.transactionType !== "ALL" || value.search !== "";

  return (
    <div className="space-y-3">
      <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-center">
        <div className="sm:w-64">
          <PartySelect
            value={value.partyId}
            onChange={onPartyChange}
            valueLabel={partyName}
            placeholder="Select a party..."
          />
        </div>

        {showLedgerTypeToggle && (
          <Select
            value={value.ledgerType}
            onValueChange={(ledgerType: LedgerType) => onChange({ ...value, ledgerType })}
          >
            <SelectTrigger className="sm:w-44">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="CUSTOMER">Customer Ledger</SelectItem>
              <SelectItem value="SUPPLIER">Supplier Ledger</SelectItem>
            </SelectContent>
          </Select>
        )}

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
      </div>

      {value.partyId && (
        <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-center">
          <Input
            placeholder="Search transaction #..."
            value={value.search}
            onChange={(e) => onChange({ ...value, search: e.target.value })}
            className="sm:max-w-xs"
          />

          <Select
            value={value.transactionType}
            onValueChange={(transactionType: "ALL" | LedgerEntryType) =>
              onChange({ ...value, transactionType })
            }
          >
            <SelectTrigger className="sm:w-48">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="ALL">All Transaction Types</SelectItem>
              {entryTypeOptions.map((type) => (
                <SelectItem key={type} value={type}>
                  {LEDGER_ENTRY_TYPE_LABELS[type]}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>

          {hasTableFilters && (
            <Button
              variant="ghost"
              size="sm"
              onClick={() => onChange({ ...value, transactionType: "ALL", search: "" })}
            >
              <X className="size-4" />
              Clear filters
            </Button>
          )}
        </div>
      )}
    </div>
  );
}

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Check, ChevronsUpDown, Loader2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { useDebouncedValue } from "@/hooks/useDebouncedValue";
import { cn } from "@/lib/utils";
import { listParties } from "@/services/partyService";
import type { PartyListItem } from "@/types/party";

interface PartySelectProps {
  value: number | null;
  onChange: (partyId: number | null, party: PartyListItem | null) => void;
  /** Restrict to parties usable as a customer or a supplier ("BOTH" parties match either). Omit to show all. */
  filterType?: "CUSTOMER" | "SUPPLIER";
  /**
   * Display name to show for ``value`` before the popover has ever been
   * opened (so its own search hasn't fetched the matching row yet) — e.g.
   * when a page preselects a party from a URL param rather than from a
   * user interacting with this dropdown itself.
   */
  valueLabel?: string;
  placeholder?: string;
  disabled?: boolean;
  id?: string;
  includeInactive?: boolean;
  "aria-invalid"?: boolean;
  "aria-describedby"?: string;
}

/**
 * Reusable party picker: search-as-you-type, active parties only, optional
 * customer/supplier filtering. Intended for Sales Invoices, Purchase Bills,
 * and Payment In/Out once those modules exist — build the dropdown once
 * here rather than duplicating it per module.
 */
export function PartySelect({
  value,
  onChange,
  filterType,
  valueLabel,
  placeholder = "Select a party...",
  disabled = false,
  id,
  includeInactive = false,
  "aria-invalid": ariaInvalid,
  "aria-describedby": ariaDescribedBy,
}: PartySelectProps) {
  const [open, setOpen] = useState(false);
  const [search, setSearch] = useState("");
  const debouncedSearch = useDebouncedValue(search, 300);

  const { data, isLoading } = useQuery({
    queryKey: ["parties", "select", debouncedSearch, includeInactive],
    queryFn: () =>
      listParties({
        search: debouncedSearch || undefined,
        is_active: includeInactive ? undefined : true,
        page_size: 50,
      }),
    enabled: open,
    staleTime: 30_000,
  });

  const parties = (data?.results ?? []).filter((party) => {
    if (!filterType) return true;
    if (party.party_type === "BOTH") return true;
    return party.party_type === filterType;
  });

  const selectedParty = parties.find((party) => party.id === value) ?? null;
  const displayName = selectedParty?.name ?? (value !== null ? valueLabel : undefined);

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button
          id={id}
          type="button"
          variant="outline"
          role="combobox"
          aria-expanded={open}
          aria-invalid={ariaInvalid}
          aria-describedby={ariaDescribedBy}
          disabled={disabled}
          className="w-full justify-between font-normal"
        >
          <span className={cn(!displayName && "text-muted-foreground")}>
            {displayName ?? placeholder}
          </span>
          <ChevronsUpDown className="text-muted-foreground size-4 shrink-0" />
        </Button>
      </PopoverTrigger>
      <PopoverContent className="w-[--radix-popover-trigger-width] p-2" align="start">
        <Input
          autoFocus
          placeholder="Search parties..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          className="mb-2"
        />
        <div className="max-h-60 overflow-y-auto">
          {isLoading && (
            <div className="text-muted-foreground flex items-center justify-center gap-2 py-6 text-sm">
              <Loader2 className="size-4 animate-spin" />
              Loading...
            </div>
          )}

          {!isLoading && parties.length === 0 && (
            <p className="text-muted-foreground py-6 text-center text-sm">No parties found.</p>
          )}

          {!isLoading &&
            parties.map((party) => (
              <button
                key={party.id}
                type="button"
                onClick={() => {
                  onChange(party.id, party);
                  setOpen(false);
                }}
                className="hover:bg-accent hover:text-accent-foreground flex w-full items-center justify-between gap-2 rounded-sm px-2 py-1.5 text-left text-sm"
              >
                <span className="truncate">{party.name}</span>
                {party.id === value && <Check className="size-4 shrink-0" />}
              </button>
            ))}
        </div>
      </PopoverContent>
    </Popover>
  );
}

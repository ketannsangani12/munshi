import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Check, ChevronsUpDown, Loader2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { useDebouncedValue } from "@/hooks/useDebouncedValue";
import { cn } from "@/lib/utils";
import { listItems } from "@/services/itemService";
import type { ItemListItem, ItemType } from "@/types/item";

interface ItemSelectProps {
  value: number | null;
  onChange: (itemId: number | null, item: ItemListItem | null) => void;
  /** Restrict to one item type (e.g. only PRODUCT for a sales line). Omit to show all. */
  filterType?: ItemType;
  /** Restrict to items with track_inventory=true (e.g. Stock Adjustment lines). Omit to show all. */
  trackInventoryOnly?: boolean;
  /** Display name for ``value`` before the popover has fetched it (see PartySelect). */
  valueLabel?: string;
  placeholder?: string;
  disabled?: boolean;
}

/**
 * Reusable item picker: search-as-you-type, active items only, optional
 * item-type filtering. Intended for Sales Invoices, Purchase Bills and
 * Inventory once those modules exist — build the dropdown once here rather
 * than duplicating it per module.
 */
export function ItemSelect({
  value,
  onChange,
  filterType,
  trackInventoryOnly = false,
  valueLabel,
  placeholder = "Select an item...",
  disabled = false,
}: ItemSelectProps) {
  const [open, setOpen] = useState(false);
  const [search, setSearch] = useState("");
  const debouncedSearch = useDebouncedValue(search, 300);

  const { data, isLoading } = useQuery({
    queryKey: ["items", "select", debouncedSearch, filterType, trackInventoryOnly],
    queryFn: () =>
      listItems({
        search: debouncedSearch || undefined,
        item_type: filterType,
        is_active: true,
        track_inventory: trackInventoryOnly || undefined,
        page_size: 50,
      }),
    enabled: open,
    staleTime: 30_000,
  });

  const items = data?.results ?? [];
  const selectedItem = items.find((item) => item.id === value) ?? null;
  const displayName = selectedItem?.name ?? (value !== null ? valueLabel : undefined);

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button
          type="button"
          variant="outline"
          role="combobox"
          aria-expanded={open}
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
          placeholder="Search items..."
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

          {!isLoading && items.length === 0 && (
            <p className="text-muted-foreground py-6 text-center text-sm">No items found.</p>
          )}

          {!isLoading &&
            items.map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => {
                  onChange(item.id, item);
                  setOpen(false);
                }}
                className="hover:bg-accent hover:text-accent-foreground flex w-full items-center justify-between gap-2 rounded-sm px-2 py-1.5 text-left text-sm"
              >
                <span className="truncate">
                  {item.name}
                  {item.item_code && (
                    <span className="text-muted-foreground ml-1.5 text-xs">{item.item_code}</span>
                  )}
                </span>
                {item.id === value && <Check className="size-4 shrink-0" />}
              </button>
            ))}
        </div>
      </PopoverContent>
    </Popover>
  );
}

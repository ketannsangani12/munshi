import { useQuery } from "@tanstack/react-query";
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
import { listItemCategories } from "@/services/itemCategoryService";
import { STOCK_STATUS_LABELS, type StockStatus } from "@/types/inventory";

export type StockStatusFilter = "ALL" | StockStatus;

export interface InventoryFiltersValue {
  search: string;
  categoryId: number | null;
  stockStatus: StockStatusFilter;
}

export const DEFAULT_INVENTORY_FILTERS: InventoryFiltersValue = {
  search: "",
  categoryId: null,
  stockStatus: "ALL",
};

interface InventoryFiltersProps {
  value: InventoryFiltersValue;
  onChange: (value: InventoryFiltersValue) => void;
}

/** Search box + category / stock-status filters for the Inventory overview page. */
export function InventoryFilters({ value, onChange }: InventoryFiltersProps) {
  const hasActiveFilters =
    value.search !== "" || value.categoryId !== null || value.stockStatus !== "ALL";

  const { data: categories } = useQuery({
    queryKey: ["item-categories", "select"],
    queryFn: () => listItemCategories({ is_active: true, page_size: 200 }),
    staleTime: 60_000,
  });

  return (
    <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-center">
      <Input
        placeholder="Search item name, code..."
        value={value.search}
        onChange={(e) => onChange({ ...value, search: e.target.value })}
        className="sm:max-w-xs"
      />

      <Select
        value={value.categoryId ? String(value.categoryId) : "ALL"}
        onValueChange={(next) =>
          onChange({ ...value, categoryId: next === "ALL" ? null : Number(next) })
        }
      >
        <SelectTrigger className="sm:w-48">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value="ALL">All Categories</SelectItem>
          {(categories?.results ?? []).map((category) => (
            <SelectItem key={category.id} value={String(category.id)}>
              {category.name}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>

      <Select
        value={value.stockStatus}
        onValueChange={(stockStatus: StockStatusFilter) => onChange({ ...value, stockStatus })}
      >
        <SelectTrigger className="sm:w-44">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value="ALL">All Stock Status</SelectItem>
          {Object.entries(STOCK_STATUS_LABELS).map(([status, label]) => (
            <SelectItem key={status} value={status}>
              {label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>

      {hasActiveFilters && (
        <Button variant="ghost" size="sm" onClick={() => onChange(DEFAULT_INVENTORY_FILTERS)}>
          <X className="size-4" />
          Clear filters
        </Button>
      )}
    </div>
  );
}

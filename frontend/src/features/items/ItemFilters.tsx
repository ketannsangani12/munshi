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

export type ItemTypeFilter = "ALL" | "PRODUCT" | "SERVICE" | "MATERIAL";
export type ItemStatusFilter = "ALL" | "ACTIVE" | "INACTIVE";

export interface ItemFiltersValue {
  search: string;
  itemType: ItemTypeFilter;
  categoryId: "ALL" | number;
  status: ItemStatusFilter;
}

export const DEFAULT_ITEM_FILTERS: ItemFiltersValue = {
  search: "",
  itemType: "ALL",
  categoryId: "ALL",
  status: "ALL",
};

interface ItemFiltersProps {
  value: ItemFiltersValue;
  onChange: (value: ItemFiltersValue) => void;
}

/** Search box + item type / category / status filters for the Items list page. */
export function ItemFilters({ value, onChange }: ItemFiltersProps) {
  const { data } = useQuery({
    queryKey: ["item-categories", "filter"],
    queryFn: () => listItemCategories({ is_active: true, page_size: 200 }),
    staleTime: 60_000,
  });
  const categories = data?.results ?? [];

  const hasActiveFilters =
    value.search !== "" ||
    value.itemType !== "ALL" ||
    value.categoryId !== "ALL" ||
    value.status !== "ALL";

  return (
    <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
      <Input
        placeholder="Search items..."
        value={value.search}
        onChange={(e) => onChange({ ...value, search: e.target.value })}
        className="sm:max-w-xs"
      />

      <Select
        value={value.itemType}
        onValueChange={(itemType: ItemTypeFilter) => onChange({ ...value, itemType })}
      >
        <SelectTrigger className="sm:w-36">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value="ALL">All Types</SelectItem>
          <SelectItem value="PRODUCT">Product</SelectItem>
          <SelectItem value="SERVICE">Service</SelectItem>
          <SelectItem value="MATERIAL">Material</SelectItem>
        </SelectContent>
      </Select>

      <Select
        value={String(value.categoryId)}
        onValueChange={(next) =>
          onChange({ ...value, categoryId: next === "ALL" ? "ALL" : Number(next) })
        }
      >
        <SelectTrigger className="sm:w-44">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value="ALL">All Categories</SelectItem>
          {categories.map((category) => (
            <SelectItem key={category.id} value={String(category.id)}>
              {category.name}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>

      <Select
        value={value.status}
        onValueChange={(status: ItemStatusFilter) => onChange({ ...value, status })}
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
        <Button variant="ghost" size="sm" onClick={() => onChange(DEFAULT_ITEM_FILTERS)}>
          <X className="size-4" />
          Clear filters
        </Button>
      )}
    </div>
  );
}

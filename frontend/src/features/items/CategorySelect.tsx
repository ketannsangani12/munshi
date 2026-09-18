import { useQuery } from "@tanstack/react-query";

import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { listItemCategories } from "@/services/itemCategoryService";

interface CategorySelectProps {
  value: number;
  onChange: (categoryId: number) => void;
  id?: string;
  disabled?: boolean;
}

/**
 * Reusable active-category picker. Category lists are small, so a plain
 * dropdown (rather than PartySelect's search-as-you-type popover) is the
 * right amount of complexity here.
 */
export function CategorySelect({ value, onChange, id, disabled = false }: CategorySelectProps) {
  const { data, isLoading } = useQuery({
    queryKey: ["item-categories", "select"],
    queryFn: () => listItemCategories({ is_active: true, page_size: 200 }),
    staleTime: 60_000,
  });

  const categories = data?.results ?? [];
  const isEmpty = !isLoading && categories.length === 0;

  return (
    <Select
      value={value ? String(value) : undefined}
      onValueChange={(next) => onChange(Number(next))}
      disabled={disabled || isLoading || isEmpty}
    >
      <SelectTrigger id={id}>
        <SelectValue
          placeholder={
            isLoading
              ? "Loading categories..."
              : isEmpty
                ? "No categories yet"
                : "Select a category..."
          }
        />
      </SelectTrigger>
      <SelectContent>
        {categories.map((category) => (
          <SelectItem key={category.id} value={String(category.id)}>
            {category.name}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}

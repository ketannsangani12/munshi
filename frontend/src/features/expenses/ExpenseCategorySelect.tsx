import { useQuery } from "@tanstack/react-query";

import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { listExpenseCategories } from "@/services/expenseCategoryService";

interface ExpenseCategorySelectProps {
  value: number;
  onChange: (categoryId: number) => void;
  id?: string;
  disabled?: boolean;
}

/**
 * Reusable active-category picker for Expenses. Mirrors
 * features/items/CategorySelect.tsx exactly — category lists are small, so
 * a plain dropdown is the right amount of complexity here.
 */
export function ExpenseCategorySelect({
  value,
  onChange,
  id,
  disabled = false,
}: ExpenseCategorySelectProps) {
  const { data, isLoading } = useQuery({
    queryKey: ["expense-categories", "select"],
    queryFn: () => listExpenseCategories({ is_active: true, page_size: 200 }),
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

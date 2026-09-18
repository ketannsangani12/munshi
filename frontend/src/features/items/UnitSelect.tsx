import { useQuery } from "@tanstack/react-query";

import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { listUnits } from "@/services/unitService";

interface UnitSelectProps {
  value: number;
  onChange: (unitId: number) => void;
  id?: string;
  disabled?: boolean;
}

/** Reusable active-unit picker. No conversion between units — see docs/ITEMS_MODULE.md. */
export function UnitSelect({ value, onChange, id, disabled = false }: UnitSelectProps) {
  const { data, isLoading } = useQuery({
    queryKey: ["units", "select"],
    queryFn: () => listUnits({ is_active: true, page_size: 200 }),
    staleTime: 60_000,
  });

  const units = data?.results ?? [];
  const isEmpty = !isLoading && units.length === 0;

  return (
    <Select
      value={value ? String(value) : undefined}
      onValueChange={(next) => onChange(Number(next))}
      disabled={disabled || isLoading || isEmpty}
    >
      <SelectTrigger id={id}>
        <SelectValue
          placeholder={
            isLoading ? "Loading units..." : isEmpty ? "No units yet" : "Select a unit..."
          }
        />
      </SelectTrigger>
      <SelectContent>
        {units.map((unit) => (
          <SelectItem key={unit.id} value={String(unit.id)}>
            {unit.name} ({unit.short_name})
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}

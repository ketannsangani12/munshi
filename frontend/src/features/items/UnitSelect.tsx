import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { useUnitsForSelect } from "./useUnitsForSelect";

interface UnitSelectProps {
  value: number;
  onChange: (unitId: number) => void;
  id?: string;
  disabled?: boolean;
  valueLabel?: string;
  includeInactive?: boolean;
  clearLabel?: string;
  "aria-invalid"?: boolean;
  "aria-describedby"?: string;
}

/** Reusable active-unit picker. No conversion between units — see docs/ITEMS_MODULE.md. */
export function UnitSelect({
  value,
  onChange,
  id,
  disabled = false,
  valueLabel,
  includeInactive = false,
  clearLabel,
  "aria-invalid": ariaInvalid,
  "aria-describedby": ariaDescribedBy,
}: UnitSelectProps) {
  const { data, isLoading } = useUnitsForSelect(includeInactive);
  const units = data?.results ?? [];
  const retainedLabel = value && !units.some((unit) => unit.id === value) ? valueLabel : undefined;
  const isEmpty = !isLoading && units.length === 0 && !retainedLabel && !clearLabel;

  return (
    <Select
      value={value ? String(value) : clearLabel ? "0" : ""}
      onValueChange={(next) => onChange(Number(next))}
      disabled={disabled || isLoading || isEmpty}
    >
      <SelectTrigger id={id} aria-invalid={ariaInvalid} aria-describedby={ariaDescribedBy}>
        <SelectValue
          placeholder={
            isLoading ? "Loading units..." : isEmpty ? "No units yet" : "Select a unit..."
          }
        />
      </SelectTrigger>
      <SelectContent>
        {clearLabel && <SelectItem value="0">{clearLabel}</SelectItem>}
        {retainedLabel && <SelectItem value={String(value)}>{retainedLabel}</SelectItem>}
        {units.map((unit) => (
          <SelectItem key={unit.id} value={String(unit.id)}>
            {unit.name} ({unit.short_name})
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}

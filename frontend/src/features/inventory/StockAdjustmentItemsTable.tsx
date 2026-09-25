import { Plus, Trash2 } from "lucide-react";
import {
  Controller,
  useFieldArray,
  type Control,
  type FieldErrors,
  type UseFormRegister,
  type UseFormSetValue,
} from "react-hook-form";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { ItemSelect } from "@/features/items/ItemSelect";

import {
  STOCK_ADJUSTMENT_ITEM_DEFAULTS,
  type StockAdjustmentFormValues,
} from "./stock-adjustment-schema";

interface StockAdjustmentItemsTableProps {
  control: Control<StockAdjustmentFormValues>;
  register: UseFormRegister<StockAdjustmentFormValues>;
  setValue: UseFormSetValue<StockAdjustmentFormValues>;
  errors: FieldErrors<StockAdjustmentFormValues>;
  disabled?: boolean;
}

/**
 * Dynamic Stock Adjustment line-item table — quantities only, no GST/money
 * calculation at all (mirrors the shape of DebitNoteItemsTable/
 * CreditNoteItemsTable, minus every pricing column). Only ``track_inventory``
 * items are selectable, mirroring the server-side scoping in
 * apps.inventory.serializers.StockAdjustmentCreateUpdateSerializer.
 */
export function StockAdjustmentItemsTable({
  control,
  register,
  setValue,
  errors,
  disabled = false,
}: StockAdjustmentItemsTableProps) {
  const { fields, append, remove } = useFieldArray({ control, name: "items" });

  return (
    <div className="space-y-3">
      <div className="overflow-x-auto rounded-lg border">
        <Table className="min-w-[720px]">
          <TableHeader>
            <TableRow>
              <TableHead className="w-10">#</TableHead>
              <TableHead className="min-w-56">Item</TableHead>
              <TableHead className="w-40">Type</TableHead>
              <TableHead className="w-28">Quantity</TableHead>
              <TableHead className="min-w-40">Notes</TableHead>
              <TableHead className="w-10" />
            </TableRow>
          </TableHeader>
          <TableBody>
            {fields.length === 0 && (
              <TableRow>
                <TableCell colSpan={6} className="text-muted-foreground py-8 text-center text-sm">
                  No items added yet.
                </TableCell>
              </TableRow>
            )}
            {fields.map((field, index) => {
              const lineErrors = errors.items?.[index];
              return (
                <TableRow key={field.id}>
                  <TableCell className="text-muted-foreground">{index + 1}</TableCell>
                  <TableCell>
                    <Controller
                      control={control}
                      name={`items.${index}.item`}
                      render={({ field: itemField }) => (
                        <ItemSelect
                          value={itemField.value || null}
                          disabled={disabled}
                          trackInventoryOnly
                          onChange={(itemId, item) => {
                            itemField.onChange(itemId ?? 0);
                            setValue(`items.${index}.item_name`, item?.name ?? "");
                            setValue(`items.${index}.item_code`, item?.item_code ?? "");
                            setValue(`items.${index}.unit_name`, item?.unit_name ?? "");
                          }}
                        />
                      )}
                    />
                    {lineErrors?.item && (
                      <p className="text-destructive mt-1 text-xs">{lineErrors.item.message}</p>
                    )}
                  </TableCell>
                  <TableCell>
                    <Controller
                      control={control}
                      name={`items.${index}.adjustment_type`}
                      render={({ field: typeField }) => (
                        <Select
                          value={typeField.value}
                          onValueChange={typeField.onChange}
                          disabled={disabled}
                        >
                          <SelectTrigger className="h-9">
                            <SelectValue />
                          </SelectTrigger>
                          <SelectContent>
                            <SelectItem value="ADJUSTMENT_IN">Adjustment In</SelectItem>
                            <SelectItem value="ADJUSTMENT_OUT">Adjustment Out</SelectItem>
                          </SelectContent>
                        </Select>
                      )}
                    />
                  </TableCell>
                  <TableCell>
                    <Input
                      type="number"
                      step="0.001"
                      min="0"
                      className="h-9"
                      disabled={disabled}
                      aria-invalid={Boolean(lineErrors?.quantity)}
                      {...register(`items.${index}.quantity`, { valueAsNumber: true })}
                    />
                  </TableCell>
                  <TableCell>
                    <Input
                      className="h-9"
                      placeholder="Optional"
                      disabled={disabled}
                      {...register(`items.${index}.notes`)}
                    />
                  </TableCell>
                  <TableCell>
                    <Button
                      type="button"
                      variant="ghost"
                      size="icon"
                      disabled={disabled}
                      aria-label="Remove line"
                      onClick={() => remove(index)}
                    >
                      <Trash2 className="text-destructive size-4" />
                    </Button>
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      </div>

      {typeof errors.items?.message === "string" && (
        <p className="text-destructive text-sm">{errors.items.message}</p>
      )}

      <Button
        type="button"
        variant="outline"
        size="sm"
        disabled={disabled}
        onClick={() => append({ ...STOCK_ADJUSTMENT_ITEM_DEFAULTS })}
      >
        <Plus className="size-4" />
        Add Item
      </Button>
    </div>
  );
}

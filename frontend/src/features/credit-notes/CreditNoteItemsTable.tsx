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
import type { CalculatedLine } from "@/features/sales/calculations";
import { getItem } from "@/services/itemService";

import { CREDIT_NOTE_ITEM_DEFAULTS, type CreditNoteFormValues } from "./credit-note-schema";

interface CreditNoteItemsTableProps {
  control: Control<CreditNoteFormValues>;
  register: UseFormRegister<CreditNoteFormValues>;
  setValue: UseFormSetValue<CreditNoteFormValues>;
  errors: FieldErrors<CreditNoteFormValues>;
  calculatedLines: CalculatedLine[];
  disabled?: boolean;
}

function formatMoney(amount: number): string {
  return new Intl.NumberFormat("en-IN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(amount);
}

/**
 * Dynamic credit note line-item table — mirrors
 * features/sales/InvoiceItemsTable.tsx exactly (same ItemSelect
 * auto-populate behavior; every populated field stays user-editable
 * afterwards). Quantities here represent what's being credited/returned,
 * not necessarily the full original invoiced quantity — see
 * CreditNoteForm's "Load Invoice Items" action, which seeds these rows
 * from the selected invoice but leaves them fully editable.
 */
export function CreditNoteItemsTable({
  control,
  register,
  setValue,
  errors,
  calculatedLines,
  disabled = false,
}: CreditNoteItemsTableProps) {
  const { fields, append, remove } = useFieldArray({ control, name: "items" });

  return (
    <div className="space-y-3">
      <div className="overflow-x-auto rounded-lg border">
        <Table className="min-w-[960px]">
          <TableHeader>
            <TableRow>
              <TableHead className="w-10">#</TableHead>
              <TableHead className="min-w-56">Item</TableHead>
              <TableHead className="w-28">HSN/SAC</TableHead>
              <TableHead className="w-24">Qty</TableHead>
              <TableHead className="w-28">Rate</TableHead>
              <TableHead className="w-40">Discount</TableHead>
              <TableHead className="w-20">GST %</TableHead>
              <TableHead className="w-28 text-right">Amount</TableHead>
              <TableHead className="w-10" />
            </TableRow>
          </TableHeader>
          <TableBody>
            {fields.length === 0 && (
              <TableRow>
                <TableCell colSpan={9} className="text-muted-foreground py-8 text-center text-sm">
                  No items added yet.
                </TableCell>
              </TableRow>
            )}
            {fields.map((field, index) => {
              const lineErrors = errors.items?.[index];
              const calculated = calculatedLines[index];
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
                          onChange={(itemId, item) => {
                            itemField.onChange(itemId ?? 0);
                            if (!item) {
                              setValue(`items.${index}.item_name`, "");
                              setValue(`items.${index}.item_code`, "");
                              setValue(`items.${index}.unit_name`, "");
                              setValue(`items.${index}.hsn_sac`, "");
                              return;
                            }
                            setValue(`items.${index}.item_name`, item.name);
                            setValue(`items.${index}.item_code`, item.item_code);
                            setValue(`items.${index}.unit_name`, item.unit_name);
                            setValue(`items.${index}.rate`, Number(item.sale_price));
                            setValue(`items.${index}.gst_rate`, Number(item.gst_rate));
                            void getItem(item.id).then((detail) => {
                              setValue(`items.${index}.hsn_sac`, detail.hsn_sac);
                            });
                          }}
                        />
                      )}
                    />
                    {lineErrors?.item && (
                      <p className="text-destructive mt-1 text-xs">{lineErrors.item.message}</p>
                    )}
                    <Input
                      className="mt-1 h-7 text-xs"
                      placeholder="Description (optional)"
                      disabled={disabled}
                      {...register(`items.${index}.description`)}
                    />
                  </TableCell>
                  <TableCell>
                    <Input
                      className="h-9"
                      disabled={disabled}
                      {...register(`items.${index}.hsn_sac`)}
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
                      type="number"
                      step="0.01"
                      min="0"
                      className="h-9"
                      disabled={disabled}
                      aria-invalid={Boolean(lineErrors?.rate)}
                      {...register(`items.${index}.rate`, { valueAsNumber: true })}
                    />
                  </TableCell>
                  <TableCell>
                    <div className="flex items-center gap-1">
                      <Controller
                        control={control}
                        name={`items.${index}.discount_type`}
                        render={({ field: discountTypeField }) => (
                          <Select
                            value={discountTypeField.value}
                            onValueChange={discountTypeField.onChange}
                            disabled={disabled}
                          >
                            <SelectTrigger className="h-9 w-14 shrink-0 px-2">
                              <SelectValue />
                            </SelectTrigger>
                            <SelectContent>
                              <SelectItem value="PERCENTAGE">%</SelectItem>
                              <SelectItem value="FIXED">₹</SelectItem>
                            </SelectContent>
                          </Select>
                        )}
                      />
                      <Input
                        type="number"
                        step="0.01"
                        min="0"
                        className="h-9"
                        disabled={disabled}
                        aria-invalid={Boolean(lineErrors?.discount_value)}
                        {...register(`items.${index}.discount_value`, { valueAsNumber: true })}
                      />
                    </div>
                  </TableCell>
                  <TableCell>
                    <Input
                      type="number"
                      step="0.01"
                      min="0"
                      max="100"
                      className="h-9"
                      disabled={disabled}
                      aria-invalid={Boolean(lineErrors?.gst_rate)}
                      {...register(`items.${index}.gst_rate`, { valueAsNumber: true })}
                    />
                  </TableCell>
                  <TableCell className="text-right font-medium">
                    {formatMoney(calculated?.amount ?? 0)}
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
        onClick={() => append({ ...CREDIT_NOTE_ITEM_DEFAULTS })}
      >
        <Plus className="size-4" />
        Add Item
      </Button>
    </div>
  );
}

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
import { getItem } from "@/services/itemService";

import type { CalculatedLine } from "@/features/sales/calculations";
import { PURCHASE_BILL_ITEM_DEFAULTS, type PurchaseBillFormValues } from "./purchase-bill-schema";

interface PurchaseBillItemsTableProps {
  control: Control<PurchaseBillFormValues>;
  register: UseFormRegister<PurchaseBillFormValues>;
  setValue: UseFormSetValue<PurchaseBillFormValues>;
  errors: FieldErrors<PurchaseBillFormValues>;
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
 * Dynamic purchase bill line-item table — structurally mirrors
 * features/sales/InvoiceItemsTable.tsx (kept as a separate component rather
 * than a shared generic one: react-hook-form's Control<T>/FieldErrors<T>
 * typing and the sale_price-vs-purchase_price default make a shared
 * component a bigger refactor than the duplication it would save for a
 * two-module app). Selecting an item via ItemSelect auto-populates
 * name/unit/rate (from the item's *purchase* price, not its sale price)/GST
 * and fetches the item's HSN/SAC — every populated field stays
 * user-editable afterwards. The Amount column shows the live client-side
 * estimate computed by the parent form; the backend remains the source of
 * truth on save.
 */
export function PurchaseBillItemsTable({
  control,
  register,
  setValue,
  errors,
  calculatedLines,
  disabled = false,
}: PurchaseBillItemsTableProps) {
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
                            setValue(`items.${index}.rate`, Number(item.purchase_price));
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
        onClick={() => append({ ...PURCHASE_BILL_ITEM_DEFAULTS })}
      >
        <Plus className="size-4" />
        Add Item
      </Button>
    </div>
  );
}

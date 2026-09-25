import { z } from "zod";

import type { StockAdjustmentPayload } from "@/types/inventory";

function positiveNumber(message: string) {
  return z
    .number()
    .refine((value) => !Number.isNaN(value), "Enter a valid number.")
    .refine((value) => value > 0, message);
}

export const stockAdjustmentItemSchema = z.object({
  item: z.number().int().positive("Select an item."),
  // Display-only snapshot fields, populated from ItemSelect — not part of
  // the API payload.
  item_name: z.string(),
  item_code: z.string(),
  unit_name: z.string(),
  adjustment_type: z.enum(["ADJUSTMENT_IN", "ADJUSTMENT_OUT"]),
  quantity: positiveNumber("Quantity must be greater than zero."),
  notes: z.string(),
});

export type StockAdjustmentItemFormValues = z.infer<typeof stockAdjustmentItemSchema>;

export const STOCK_ADJUSTMENT_ITEM_DEFAULTS: StockAdjustmentItemFormValues = {
  item: 0,
  item_name: "",
  item_code: "",
  unit_name: "",
  adjustment_type: "ADJUSTMENT_IN",
  quantity: 1,
  notes: "",
};

export const stockAdjustmentSchema = z.object({
  adjustment_date: z.string().min(1, "Adjustment date is required."),
  reason: z.enum([
    "PHYSICAL_COUNT",
    "DAMAGED",
    "LOST",
    "FOUND",
    "OPENING_CORRECTION",
    "OTHER",
  ]),
  notes: z.string(),
  items: z.array(stockAdjustmentItemSchema).min(1, "Add at least one item."),
});

export type StockAdjustmentFormValues = z.infer<typeof stockAdjustmentSchema>;

export const STOCK_ADJUSTMENT_FORM_DEFAULTS: StockAdjustmentFormValues = {
  adjustment_date: "",
  reason: "PHYSICAL_COUNT",
  notes: "",
  items: [],
};

/**
 * Strips the display-only fields (item_name/item_code/unit_name) down to
 * what the API actually accepts. The backend derives item snapshots from
 * the live Item — see apps.inventory.serializers.
 */
export function toStockAdjustmentPayload(
  values: StockAdjustmentFormValues,
): StockAdjustmentPayload {
  return {
    adjustment_date: values.adjustment_date,
    reason: values.reason,
    notes: values.notes,
    items: values.items.map((line) => ({
      item: line.item,
      adjustment_type: line.adjustment_type,
      quantity: line.quantity,
      notes: line.notes,
    })),
  };
}

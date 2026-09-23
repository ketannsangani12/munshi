import { z } from "zod";

import type { PurchaseBillPayload } from "@/types/purchaseBill";

/**
 * A non-negative number field, paired with ``{ valueAsNumber: true }`` on
 * the corresponding ``register()`` call (see features/sales/invoice-schema.ts
 * for why this is preferred over ``z.coerce.number()`` with zod 4).
 */
function nonNegativeNumber(message: string) {
  return z
    .number()
    .refine((value) => !Number.isNaN(value), "Enter a valid number.")
    .refine((value) => value >= 0, message);
}

function positiveNumber(message: string) {
  return z
    .number()
    .refine((value) => !Number.isNaN(value), "Enter a valid number.")
    .refine((value) => value > 0, message);
}

export const purchaseBillItemSchema = z
  .object({
    item: z.number().int().positive("Select an item."),
    // Display-only snapshot fields, populated from ItemSelect — not part of
    // the API payload (the backend derives these itself from the Item).
    item_name: z.string(),
    item_code: z.string(),
    unit_name: z.string(),
    hsn_sac: z.string(),
    description: z.string(),
    quantity: positiveNumber("Quantity must be greater than zero."),
    rate: nonNegativeNumber("Rate cannot be negative."),
    discount_type: z.enum(["PERCENTAGE", "FIXED"]),
    discount_value: nonNegativeNumber("Discount cannot be negative."),
    gst_rate: nonNegativeNumber("GST rate cannot be negative.").refine(
      (value) => value <= 100,
      "GST rate cannot exceed 100%.",
    ),
  })
  .refine((line) => line.discount_type !== "PERCENTAGE" || line.discount_value <= 100, {
    message: "Percentage discount cannot exceed 100%.",
    path: ["discount_value"],
  });

export type PurchaseBillItemFormValues = z.infer<typeof purchaseBillItemSchema>;

export const PURCHASE_BILL_ITEM_DEFAULTS: PurchaseBillItemFormValues = {
  item: 0,
  item_name: "",
  item_code: "",
  unit_name: "",
  hsn_sac: "",
  description: "",
  quantity: 1,
  rate: 0,
  discount_type: "PERCENTAGE",
  discount_value: 0,
  gst_rate: 0,
};

export const purchaseBillSchema = z
  .object({
    party: z.number().int().positive("Select a supplier."),
    bill_date: z.string().min(1, "Bill date is required."),
    // Server-computed only (bill_date + payment_term.days) — the form
    // mirrors it for display, but it's never sent to the API. See
    // toPurchaseBillPayload and apps.purchases.services.stamp_payment_term.
    due_date: z.string(),
    payment_term: z.number().int().positive("Select a payment term."),
    tax_mode: z.enum(["INTRA_STATE", "INTER_STATE", "NO_TAX"]),
    discount_type: z.enum(["PERCENTAGE", "FIXED"]),
    discount_value: nonNegativeNumber("Discount cannot be negative."),
    notes: z.string(),
    terms_and_conditions: z.string(),
    items: z.array(purchaseBillItemSchema).min(1, "Add at least one item."),
  })
  .refine((data) => data.discount_type !== "PERCENTAGE" || data.discount_value <= 100, {
    message: "Percentage discount cannot exceed 100%.",
    path: ["discount_value"],
  });

export type PurchaseBillFormValues = z.infer<typeof purchaseBillSchema>;

export const PURCHASE_BILL_FORM_DEFAULTS: PurchaseBillFormValues = {
  party: 0,
  bill_date: "",
  due_date: "",
  payment_term: 0,
  tax_mode: "INTRA_STATE",
  discount_type: "PERCENTAGE",
  discount_value: 0,
  notes: "",
  terms_and_conditions: "",
  items: [],
};

/**
 * Strips the display-only fields (item_name/item_code/unit_name/hsn_sac —
 * populated from ItemSelect purely for the UI; due_date, mirrored purely
 * for display) down to what the API actually accepts. The backend derives
 * item snapshots from the live Item and computes due_date itself from
 * bill_date + payment_term.days — see apps.purchases.services.stamp_payment_term.
 */
export function toPurchaseBillPayload(values: PurchaseBillFormValues): PurchaseBillPayload {
  return {
    party: values.party,
    bill_date: values.bill_date,
    payment_term: values.payment_term,
    tax_mode: values.tax_mode,
    discount_type: values.discount_type,
    discount_value: values.discount_value,
    notes: values.notes,
    terms_and_conditions: values.terms_and_conditions,
    items: values.items.map((line) => ({
      item: line.item,
      description: line.description,
      quantity: line.quantity,
      rate: line.rate,
      discount_type: line.discount_type,
      discount_value: line.discount_value,
      gst_rate: line.gst_rate,
    })),
  };
}

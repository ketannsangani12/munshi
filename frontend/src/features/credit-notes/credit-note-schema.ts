import { z } from "zod";

import type { CreditNotePayload } from "@/types/creditNote";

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

export const creditNoteItemSchema = z
  .object({
    item: z.number().int().positive("Select an item."),
    // Display-only snapshot fields, populated from ItemSelect (or "Load
    // Invoice Items") — not part of the API payload.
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

export type CreditNoteItemFormValues = z.infer<typeof creditNoteItemSchema>;

export const CREDIT_NOTE_ITEM_DEFAULTS: CreditNoteItemFormValues = {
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

export const creditNoteSchema = z
  .object({
    party: z.number().int().positive("Select a customer."),
    sales_invoice: z.number().int().positive("Select a sales invoice."),
    credit_note_date: z.string().min(1, "Credit note date is required."),
    reason: z.enum([
      "SALES_RETURN",
      "PRICE_ADJUSTMENT",
      "BILLING_CORRECTION",
      "DISCOUNT",
      "DAMAGED_GOODS",
      "OTHER",
    ]),
    description: z.string(),
    tax_mode: z.enum(["INTRA_STATE", "INTER_STATE", "NO_TAX"]),
    discount_type: z.enum(["PERCENTAGE", "FIXED"]),
    discount_value: nonNegativeNumber("Discount cannot be negative."),
    notes: z.string(),
    terms_and_conditions: z.string(),
    return_to_stock: z.boolean(),
    items: z.array(creditNoteItemSchema).min(1, "Add at least one item."),
  })
  .refine((data) => data.discount_type !== "PERCENTAGE" || data.discount_value <= 100, {
    message: "Percentage discount cannot exceed 100%.",
    path: ["discount_value"],
  });

export type CreditNoteFormValues = z.infer<typeof creditNoteSchema>;

export const CREDIT_NOTE_FORM_DEFAULTS: CreditNoteFormValues = {
  party: 0,
  sales_invoice: 0,
  credit_note_date: "",
  reason: "SALES_RETURN",
  description: "",
  tax_mode: "INTRA_STATE",
  discount_type: "PERCENTAGE",
  discount_value: 0,
  notes: "",
  terms_and_conditions: "",
  return_to_stock: false,
  items: [],
};

/**
 * Strips the display-only fields (item_name/item_code/unit_name/hsn_sac)
 * down to what the API actually accepts. The backend derives item
 * snapshots from the live Item — see apps.credit_notes.serializers.
 */
export function toCreditNotePayload(values: CreditNoteFormValues): CreditNotePayload {
  return {
    party: values.party,
    sales_invoice: values.sales_invoice,
    credit_note_date: values.credit_note_date,
    reason: values.reason,
    description: values.description,
    tax_mode: values.tax_mode,
    discount_type: values.discount_type,
    discount_value: values.discount_value,
    notes: values.notes,
    terms_and_conditions: values.terms_and_conditions,
    return_to_stock: values.return_to_stock,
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

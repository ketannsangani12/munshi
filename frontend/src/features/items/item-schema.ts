import { z } from "zod";

/**
 * A non-negative number field, paired with ``{ valueAsNumber: true }`` on
 * the corresponding ``register()`` call so the raw DOM string is parsed to
 * a number before validation (see features/parties/party-schema.ts for why
 * this is preferred over ``z.coerce.number()`` with zod 4).
 */
function nonNegativeNumber(message: string) {
  return z
    .number()
    .refine((value) => !Number.isNaN(value), "Enter a valid number.")
    .refine((value) => value >= 0, message);
}

export const itemSchema = z
  .object({
    name: z.string().trim().min(1, "Item name is required.").max(255),
    item_code: z.string().max(50),
    item_type: z.enum(["PRODUCT", "SERVICE", "MATERIAL"]),
    category: z.number().int().positive("Category is required."),
    unit: z.number().int().positive("Unit is required."),
    hsn_sac: z.string().max(20),
    gst_rate: nonNegativeNumber("GST rate cannot be negative.").refine(
      (value) => value <= 100,
      "GST rate cannot exceed 100%.",
    ),
    sale_price: nonNegativeNumber("Sale price cannot be negative."),
    purchase_price: nonNegativeNumber("Purchase price cannot be negative."),
    track_inventory: z.boolean(),
    opening_stock: nonNegativeNumber("Opening stock cannot be negative."),
    opening_stock_rate: nonNegativeNumber("Opening stock rate cannot be negative."),
    opening_stock_date: z.string().nullable(),
    minimum_stock_level: nonNegativeNumber("Minimum stock level cannot be negative."),
    description: z.string(),
    is_active: z.boolean(),
  })
  .refine((data) => !(data.item_type === "SERVICE" && data.opening_stock > 0), {
    message: "Service items cannot have opening stock.",
    path: ["opening_stock"],
  })
  .refine((data) => !(data.item_type === "SERVICE" && data.track_inventory), {
    message: "Service items cannot track inventory.",
    path: ["track_inventory"],
  });

export type ItemFormValues = z.infer<typeof itemSchema>;

export const ITEM_FORM_DEFAULTS: ItemFormValues = {
  name: "",
  item_code: "",
  item_type: "PRODUCT",
  category: 0,
  unit: 0,
  hsn_sac: "",
  gst_rate: 0,
  sale_price: 0,
  purchase_price: 0,
  track_inventory: false,
  opening_stock: 0,
  opening_stock_rate: 0,
  opening_stock_date: null,
  minimum_stock_level: 0,
  description: "",
  is_active: true,
};

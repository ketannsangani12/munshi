import { z } from "zod";

export const paymentTermSchema = z.object({
  name: z.string().trim().min(1, "Name is required.").max(100),
  days: z
    .number()
    .refine((value) => !Number.isNaN(value), "Enter a valid number.")
    .refine((value) => Number.isInteger(value), "Days must be a whole number.")
    .refine((value) => value >= 0, "Days cannot be negative."),
  description: z.string(),
  is_active: z.boolean(),
});

export type PaymentTermFormValues = z.infer<typeof paymentTermSchema>;

export const PAYMENT_TERM_FORM_DEFAULTS: PaymentTermFormValues = {
  name: "",
  days: 0,
  description: "",
  is_active: true,
};

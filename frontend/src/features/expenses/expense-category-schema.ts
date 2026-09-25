import { z } from "zod";

export const expenseCategorySchema = z.object({
  name: z.string().trim().min(1, "Category name is required.").max(150),
  description: z.string(),
  is_active: z.boolean(),
});

export type ExpenseCategoryFormValues = z.infer<typeof expenseCategorySchema>;

export const EXPENSE_CATEGORY_FORM_DEFAULTS: ExpenseCategoryFormValues = {
  name: "",
  description: "",
  is_active: true,
};

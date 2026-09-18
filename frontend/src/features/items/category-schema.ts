import { z } from "zod";

export const categorySchema = z.object({
  name: z.string().trim().min(1, "Category name is required.").max(150),
  description: z.string(),
  is_active: z.boolean(),
});

export type CategoryFormValues = z.infer<typeof categorySchema>;

export const CATEGORY_FORM_DEFAULTS: CategoryFormValues = {
  name: "",
  description: "",
  is_active: true,
};

import { z } from "zod";

export const unitSchema = z.object({
  name: z.string().trim().min(1, "Unit name is required.").max(100),
  short_name: z.string().trim().min(1, "Short name is required.").max(20),
  is_active: z.boolean(),
});

export type UnitFormValues = z.infer<typeof unitSchema>;

export const UNIT_FORM_DEFAULTS: UnitFormValues = {
  name: "",
  short_name: "",
  is_active: true,
};

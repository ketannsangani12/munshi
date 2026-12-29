import { z } from "zod";

import { todayIso } from "@/lib/utils";
import type { Unit } from "@/types/item";

export const jobWorkTimeZone = "Asia/Kolkata";
export const jobWorkToday = () => todayIso(jobWorkTimeZone);

export function defaultJobWorkUnit(units?: Unit[]) {
  const meter = units?.find((unit) => /^(meters?|metres?)$/i.test(unit.name.trim()));
  return meter?.id ?? units?.find((unit) => unit.short_name.trim().toLowerCase() === "m")?.id;
}

export const jobWorkQuantitySchema = z
  .string()
  .trim()
  .regex(/^(?:\d{1,11}(?:\.\d{1,3})?|\.\d{1,3})$/, "Enter a quantity with up to 3 decimal places.")
  .refine((value) => Number(value) > 0, "Quantity must be greater than zero.");

export const entrySchema = z.object({
  party: z.number().int().positive("Select a party."),
  challan_number: z.string().trim().min(1, "Enter a challan number.").max(100),
  design_number: z.string().trim().min(1, "Enter a design number.").max(100),
  received_date: z
    .string()
    .date("Select a received date.")
    .refine((value) => value <= jobWorkToday(), "Received date cannot be in the future."),
  quantity: jobWorkQuantitySchema,
  unit: z.number().int().positive("Select a unit."),
  notes: z.string().trim(),
});

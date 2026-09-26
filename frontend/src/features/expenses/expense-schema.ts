import { z } from "zod";

import { modeRequiresAccount } from "@/types/bankAccount";
import type { ExpensePayload } from "@/types/expense";

function positiveNumber(message: string) {
  return z
    .number()
    .refine((value) => !Number.isNaN(value), "Enter a valid number.")
    .refine((value) => value > 0, message);
}

function nonNegativeNumber(message: string) {
  return z
    .number()
    .refine((value) => !Number.isNaN(value), "Enter a valid number.")
    .refine((value) => value >= 0, message);
}

export const expenseSchema = z
  .object({
    expense_date: z.string().min(1, "Expense date is required."),
    category: z.number().int().positive("Select a category."),
    // 0 means "no party selected" — mirrors the party-optional convention
    // used elsewhere for a nullable relation field in a numeric form input.
    party: z.number().int().nonnegative(),
    description: z.string(),
    payment_mode: z.enum(["CASH", "BANK", "UPI", "CHEQUE", "OTHER"]),
    // 0 means "no account selected" — same convention as party above.
    bank_account: z.number().int().nonnegative(),
    gst_applicable: z.boolean(),
    tax_mode: z.enum(["INTRA_STATE", "INTER_STATE", "NO_TAX"]),
    gst_rate: nonNegativeNumber("GST rate cannot be negative.").refine(
      (value) => value <= 100,
      "GST rate cannot exceed 100%.",
    ),
    amount: positiveNumber("Amount must be greater than zero."),
    reference_number: z.string().max(100),
    notes: z.string(),
  })
  .refine((data) => !data.gst_applicable || data.tax_mode !== "NO_TAX", {
    message: "Select an intra-state or inter-state tax mode when GST is applicable.",
    path: ["tax_mode"],
  })
  .refine((data) => data.bank_account > 0 || !modeRequiresAccount(data.payment_mode), {
    message: "Select the bank/cash account this payment mode affects.",
    path: ["bank_account"],
  });

export type ExpenseFormValues = z.infer<typeof expenseSchema>;

export const EXPENSE_FORM_DEFAULTS: ExpenseFormValues = {
  expense_date: "",
  category: 0,
  party: 0,
  description: "",
  payment_mode: "CASH",
  bank_account: 0,
  gst_applicable: false,
  tax_mode: "NO_TAX",
  gst_rate: 0,
  amount: 0,
  reference_number: "",
  notes: "",
};

/** Strips the "0 means no party" form convention down to the null the API expects. */
export function toExpensePayload(values: ExpenseFormValues): ExpensePayload {
  return {
    expense_date: values.expense_date,
    category: values.category,
    party: values.party || null,
    description: values.description,
    payment_mode: values.payment_mode,
    bank_account: values.bank_account || null,
    gst_applicable: values.gst_applicable,
    tax_mode: values.gst_applicable ? values.tax_mode : "NO_TAX",
    gst_rate: values.gst_applicable ? values.gst_rate : 0,
    amount: values.amount,
    reference_number: values.reference_number,
    notes: values.notes,
  };
}

import { z } from "zod";

import type { BankAccountPayload } from "@/types/bankAccount";

function nonNegativeNumber(message: string) {
  return z
    .number()
    .refine((value) => !Number.isNaN(value), "Enter a valid number.")
    .refine((value) => value >= 0, message);
}

export const bankAccountSchema = z
  .object({
    account_name: z.string().min(1, "Account name is required."),
    account_type: z.enum(["BANK", "CASH"]),
    bank_name: z.string(),
    account_number: z.string(),
    ifsc_code: z.string(),
    branch_name: z.string(),
    opening_balance: nonNegativeNumber("Opening balance cannot be negative."),
    opening_balance_date: z.string(),
    notes: z.string(),
    is_active: z.boolean(),
  })
  .refine((data) => data.account_type !== "BANK" || data.bank_name.trim() !== "", {
    message: "This field is required for a bank account.",
    path: ["bank_name"],
  })
  .refine((data) => data.account_type !== "BANK" || data.account_number.trim() !== "", {
    message: "This field is required for a bank account.",
    path: ["account_number"],
  })
  .refine((data) => data.account_type !== "BANK" || data.ifsc_code.trim() !== "", {
    message: "This field is required for a bank account.",
    path: ["ifsc_code"],
  });

export type BankAccountFormValues = z.infer<typeof bankAccountSchema>;

export const BANK_ACCOUNT_FORM_DEFAULTS: BankAccountFormValues = {
  account_name: "",
  account_type: "BANK",
  bank_name: "",
  account_number: "",
  ifsc_code: "",
  branch_name: "",
  opening_balance: 0,
  opening_balance_date: "",
  notes: "",
  is_active: true,
};

/** Strips display-only concerns down to what the API expects. */
export function toBankAccountPayload(values: BankAccountFormValues): BankAccountPayload {
  return {
    account_name: values.account_name,
    account_type: values.account_type,
    bank_name: values.account_type === "BANK" ? values.bank_name : "",
    account_number: values.account_type === "BANK" ? values.account_number : "",
    ifsc_code: values.account_type === "BANK" ? values.ifsc_code : "",
    branch_name: values.account_type === "BANK" ? values.branch_name : "",
    opening_balance: values.opening_balance,
    opening_balance_date: values.opening_balance_date || null,
    notes: values.notes,
    is_active: values.is_active,
  };
}

/**
 * The safe-to-edit subset of the payload (spec §48) — account_type and
 * account_number are create-only (never sent again on update); opening
 * balance/date are only sent when the caller has confirmed no effective
 * transaction exists yet (see BankAccountEditPage).
 */
export function toBankAccountUpdatePayload(
  values: BankAccountFormValues,
  { includeOpeningBalance }: { includeOpeningBalance: boolean },
): Partial<BankAccountPayload> {
  const payload: Partial<BankAccountPayload> = {
    account_name: values.account_name,
    bank_name: values.account_type === "BANK" ? values.bank_name : "",
    ifsc_code: values.account_type === "BANK" ? values.ifsc_code : "",
    branch_name: values.account_type === "BANK" ? values.branch_name : "",
    notes: values.notes,
    is_active: values.is_active,
  };
  if (includeOpeningBalance) {
    payload.opening_balance = values.opening_balance;
    payload.opening_balance_date = values.opening_balance_date || null;
  }
  return payload;
}

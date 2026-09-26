import { z } from "zod";

import { modeRequiresAccount } from "@/types/bankAccount";
import type { PaymentInPayload } from "@/types/payment";

/** A positive number field, paired with ``{ valueAsNumber: true }`` on the register() call. */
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

/**
 * One row of the allocation table. Mirrors an outstanding invoice 1:1 —
 * ``balance_amount`` is a snapshot taken when the row was loaded, used
 * only for the live client-side "cannot exceed outstanding" check; the
 * backend always re-validates against the invoice's live balance at save/
 * receive time (see docs/PAYMENT_IN_MODULE.md).
 */
const allocationRowSchema = z
  .object({
    invoice: z.number().int().positive(),
    invoice_number: z.string(),
    invoice_date: z.string(),
    due_date: z.string(),
    grand_total: z.number(),
    paid_amount: z.number(),
    balance_amount: z.number(),
    amount: nonNegativeNumber("Allocation cannot be negative."),
  })
  .refine((row) => row.amount <= row.balance_amount, {
    message: "Allocation cannot exceed the invoice outstanding amount.",
    path: ["amount"],
  });

export const paymentSchema = z
  .object({
    party: z.number().int().positive("Select a customer."),
    payment_date: z.string().min(1, "Payment date is required."),
    payment_mode: z.enum(["CASH", "BANK", "UPI", "CHEQUE", "OTHER"]),
    // 0 means "no account selected" — mirrors the party-optional convention
    // used elsewhere for a nullable relation field in a numeric form input.
    bank_account: z.number().int().nonnegative(),
    amount: positiveNumber("Amount must be greater than zero."),
    reference_number: z.string().max(100),
    notes: z.string(),
    allocations: z.array(allocationRowSchema),
  })
  .refine(
    (data) => {
      const totalAllocated = data.allocations.reduce((sum, row) => sum + row.amount, 0);
      return totalAllocated <= data.amount;
    },
    { message: "Total allocation cannot exceed the payment amount.", path: ["allocations"] },
  )
  .refine((data) => data.bank_account > 0 || !modeRequiresAccount(data.payment_mode), {
    message: "Select the bank/cash account this payment mode affects.",
    path: ["bank_account"],
  });

export type PaymentFormValues = z.infer<typeof paymentSchema>;
export type AllocationRowFormValues = PaymentFormValues["allocations"][number];

export const PAYMENT_FORM_DEFAULTS: PaymentFormValues = {
  party: 0,
  payment_date: "",
  payment_mode: "CASH",
  bank_account: 0,
  amount: 0,
  reference_number: "",
  notes: "",
  allocations: [],
};

/** Strips display-only fields and drops zero-amount rows — the API only wants real allocations. */
export function toPaymentPayload(values: PaymentFormValues): PaymentInPayload {
  return {
    party: values.party,
    payment_date: values.payment_date,
    amount: values.amount,
    payment_mode: values.payment_mode,
    bank_account: values.bank_account || null,
    reference_number: values.reference_number,
    notes: values.notes,
    allocations: values.allocations
      .filter((row) => row.amount > 0)
      .map((row) => ({ invoice: row.invoice, amount: row.amount })),
  };
}

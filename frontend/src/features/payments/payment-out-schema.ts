import { z } from "zod";

import { modeRequiresAccount } from "@/types/bankAccount";
import type { PaymentOutPayload } from "@/types/payment";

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
 * One row of the allocation table. Mirrors an outstanding purchase bill
 * 1:1 — ``balance_amount`` is a snapshot taken when the row was loaded,
 * used only for the live client-side "cannot exceed outstanding" check;
 * the backend always re-validates against the bill's live balance at
 * save/pay time (see docs/PAYMENT_OUT_MODULE.md). Mirrors
 * features/payments/payment-schema.ts's ``allocationRowSchema`` exactly.
 */
const allocationRowSchema = z
  .object({
    purchase_bill: z.number().int().positive(),
    bill_number: z.string(),
    bill_date: z.string(),
    due_date: z.string(),
    total_amount: z.number(),
    paid_amount: z.number(),
    balance_amount: z.number(),
    amount: nonNegativeNumber("Allocation cannot be negative."),
  })
  .refine((row) => row.amount <= row.balance_amount, {
    message: "Allocation cannot exceed the purchase bill outstanding amount.",
    path: ["amount"],
  });

export const paymentOutSchema = z
  .object({
    party: z.number().int().positive("Select a supplier."),
    payment_date: z.string().min(1, "Payment date is required."),
    payment_mode: z.enum(["CASH", "BANK", "UPI", "CHEQUE", "OTHER"]),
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

export type PaymentOutFormValues = z.infer<typeof paymentOutSchema>;
export type PurchaseBillAllocationRowFormValues = PaymentOutFormValues["allocations"][number];

export const PAYMENT_OUT_FORM_DEFAULTS: PaymentOutFormValues = {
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
export function toPaymentOutPayload(values: PaymentOutFormValues): PaymentOutPayload {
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
      .map((row) => ({ purchase_bill: row.purchase_bill, amount: row.amount })),
  };
}

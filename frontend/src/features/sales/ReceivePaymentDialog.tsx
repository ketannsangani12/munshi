import { useState } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import { useQueryClient } from "@tanstack/react-query";
import { Loader2 } from "lucide-react";
import { Controller, useForm } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";

import { Button } from "@/components/ui/button";
import { DatePicker } from "@/components/ui/date-picker";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { BankAccountSelect } from "@/features/banking/BankAccountSelect";
import { todayIso } from "@/lib/utils";
import { toApiError } from "@/services/apiClient";
import { createPaymentIn, deletePaymentIn, receivePaymentIn } from "@/services/paymentInService";
import { allowedAccountTypeForMode, modeRequiresAccount } from "@/types/bankAccount";
import { PAYMENT_MODE_LABELS, type PaymentMode } from "@/types/payment";
import type { SalesInvoiceListItem } from "@/types/sales";

function formatCurrency(amount: string | number): string {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
  }).format(Number(amount));
}

function receiveSchema(balance: number) {
  return z
    .object({
      payment_date: z.string().min(1, "Payment date is required."),
      payment_mode: z.enum(["CASH", "BANK", "UPI", "CHEQUE", "OTHER"]),
      bank_account: z.number().int().nonnegative(),
      amount: z
        .number()
        .refine((value) => !Number.isNaN(value), "Enter a valid number.")
        .refine((value) => value > 0, "Amount must be greater than zero.")
        .refine(
          (value) => value <= balance,
          `Amount cannot exceed the balance of ${formatCurrency(balance)}.`,
        ),
      reference_number: z.string().max(100),
      notes: z.string(),
    })
    .refine((data) => data.bank_account > 0 || !modeRequiresAccount(data.payment_mode), {
      message: "Please select a bank/cash account for this payment.",
      path: ["bank_account"],
    });
}

type ReceiveValues = z.infer<ReturnType<typeof receiveSchema>>;

interface ReceivePaymentDialogProps {
  invoice: SalesInvoiceListItem | null;
  onOpenChange: (open: boolean) => void;
}

/**
 * Receive a payment against one invoice without leaving the list: records a
 * Payment In for the invoice's customer, allocated entirely to this invoice,
 * and receives it — the same two API calls the Record Payment page makes, so
 * every backend rule (allocation limits, account checks) still applies.
 */
export function ReceivePaymentDialog({ invoice, onOpenChange }: ReceivePaymentDialogProps) {
  return (
    <Dialog open={invoice !== null} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-lg">
        {/* Keyed so each invoice starts from a fresh form. */}
        {invoice && (
          <ReceivePaymentForm
            key={invoice.id}
            invoice={invoice}
            onDone={() => onOpenChange(false)}
          />
        )}
      </DialogContent>
    </Dialog>
  );
}

function ReceivePaymentForm({
  invoice,
  onDone,
}: {
  invoice: SalesInvoiceListItem;
  onDone: () => void;
}) {
  const queryClient = useQueryClient();
  const [formError, setFormError] = useState<string | null>(null);
  const balance = Number(invoice.balance_amount);

  const {
    register,
    control,
    handleSubmit,
    watch,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<ReceiveValues>({
    resolver: zodResolver(receiveSchema(balance)),
    defaultValues: {
      payment_date: todayIso(),
      payment_mode: "CASH",
      bank_account: 0,
      amount: balance,
      reference_number: "",
      notes: "",
    },
  });
  const paymentMode = watch("payment_mode");

  const submit = async (values: ReceiveValues) => {
    setFormError(null);
    let payment;
    try {
      payment = await createPaymentIn({
        party: invoice.party,
        payment_date: values.payment_date,
        amount: values.amount,
        payment_mode: values.payment_mode,
        bank_account: values.bank_account || null,
        reference_number: values.reference_number,
        notes: values.notes,
        allocations: [{ invoice: invoice.id, amount: values.amount }],
      });
    } catch (error) {
      setFormError(toApiError(error).message);
      return;
    }

    try {
      await receivePaymentIn(payment.id);
    } catch (error) {
      // Receiving failed, so don't leave a stray draft behind: remove it and
      // let the user correct the details and try again.
      const message = toApiError(error).message;
      try {
        await deletePaymentIn(payment.id);
        setFormError(message);
      } catch {
        setFormError(`${message} A draft ${payment.payment_number} was kept under Payment In.`);
      }
      return;
    }

    toast.success(
      `Payment of ${formatCurrency(values.amount)} received for ${invoice.invoice_number}.`,
    );
    void queryClient.invalidateQueries({ queryKey: ["sales-invoices"] });
    void queryClient.invalidateQueries({ queryKey: ["payments-in"] });
    void queryClient.invalidateQueries({ queryKey: ["reports"] });
    void queryClient.invalidateQueries({ queryKey: ["receivables"] });
    onDone();
  };

  return (
    <form onSubmit={handleSubmit(submit)} noValidate className="space-y-4">
      <DialogHeader>
        <DialogTitle>Receive Payment</DialogTitle>
        <DialogDescription>
          {invoice.invoice_number} · {invoice.party_name}
        </DialogDescription>
      </DialogHeader>

      <div className="bg-muted/50 grid grid-cols-3 gap-3 rounded-md p-3 text-sm">
        <Figure label="Invoice Total" value={invoice.grand_total} />
        <Figure label="Received" value={invoice.paid_amount} />
        <Figure label="Balance" value={invoice.balance_amount} strong />
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-2">
          <Label htmlFor="receive_amount">Amount *</Label>
          <Input
            id="receive_amount"
            type="number"
            step="0.01"
            min={0}
            autoFocus
            aria-invalid={Boolean(errors.amount)}
            {...register("amount", { valueAsNumber: true })}
          />
          <FieldError message={errors.amount?.message} />
        </div>

        <div className="space-y-2">
          <Label htmlFor="receive_date">Payment Date *</Label>
          <Controller
            control={control}
            name="payment_date"
            render={({ field }) => (
              <DatePicker
                id="receive_date"
                value={field.value}
                onChange={field.onChange}
                aria-invalid={Boolean(errors.payment_date)}
              />
            )}
          />
          <FieldError message={errors.payment_date?.message} />
        </div>

        <div className="space-y-2">
          <Label htmlFor="receive_mode">Payment Mode *</Label>
          <Controller
            control={control}
            name="payment_mode"
            render={({ field }) => (
              <Select
                value={field.value}
                onValueChange={(mode) => {
                  field.onChange(mode as PaymentMode);
                  // A different mode may need a different account type.
                  setValue("bank_account", 0);
                }}
              >
                <SelectTrigger id="receive_mode">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {Object.entries(PAYMENT_MODE_LABELS).map(([mode, label]) => (
                    <SelectItem key={mode} value={mode}>
                      {label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            )}
          />
        </div>

        <div className="space-y-2">
          <Label htmlFor="receive_account">
            Account{modeRequiresAccount(paymentMode) ? " *" : ""}
          </Label>
          <Controller
            control={control}
            name="bank_account"
            render={({ field }) => (
              <BankAccountSelect
                id="receive_account"
                value={field.value || null}
                onChange={(accountId) => field.onChange(accountId ?? 0)}
                accountType={allowedAccountTypeForMode(paymentMode) ?? undefined}
                aria-invalid={Boolean(errors.bank_account)}
              />
            )}
          />
          <FieldError message={errors.bank_account?.message} />
        </div>

        <div className="space-y-2 sm:col-span-2">
          <Label htmlFor="receive_reference">Reference Number</Label>
          <Input
            id="receive_reference"
            placeholder="Cheque no. / UTR / transaction id..."
            {...register("reference_number")}
          />
        </div>

        <div className="space-y-2 sm:col-span-2">
          <Label htmlFor="receive_notes">Notes</Label>
          <Textarea id="receive_notes" rows={2} {...register("notes")} />
        </div>
      </div>

      {formError && (
        <p role="alert" className="bg-destructive/10 text-destructive rounded-md p-3 text-sm">
          {formError}
        </p>
      )}

      <DialogFooter>
        <Button type="button" variant="outline" onClick={onDone} disabled={isSubmitting}>
          Cancel
        </Button>
        <Button type="submit" disabled={isSubmitting}>
          {isSubmitting && <Loader2 className="size-4 animate-spin" />}
          Receive Payment
        </Button>
      </DialogFooter>
    </form>
  );
}

function Figure({
  label,
  value,
  strong = false,
}: {
  label: string;
  value: string;
  strong?: boolean;
}) {
  return (
    <div>
      <p className="text-muted-foreground text-xs">{label}</p>
      <p className={strong ? "font-semibold tabular-nums" : "tabular-nums"}>
        {formatCurrency(value)}
      </p>
    </div>
  );
}

function FieldError({ message }: { message?: string }) {
  if (!message) return null;
  return <p className="text-destructive text-sm">{message}</p>;
}

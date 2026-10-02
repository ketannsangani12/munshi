import { useEffect, useRef, useState } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import { useQuery } from "@tanstack/react-query";
import { Loader2 } from "lucide-react";
import { Controller, useForm } from "react-hook-form";
import { useNavigate } from "react-router";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { DatePicker } from "@/components/ui/date-picker";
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
import { PartySelect } from "@/features/parties/PartySelect";
import { toApiError } from "@/services/apiClient";
import { getOutstandingInvoices } from "@/services/salesInvoiceService";
import { allowedAccountTypeForMode, modeRequiresAccount } from "@/types/bankAccount";
import { PAYMENT_MODE_LABELS } from "@/types/payment";

import { InvoiceAllocationTable } from "./InvoiceAllocationTable";
import {
  PAYMENT_FORM_DEFAULTS,
  paymentSchema,
  type AllocationRowFormValues,
  type PaymentFormValues,
} from "./payment-schema";
import { PaymentSummary } from "./PaymentSummary";

export type PaymentSubmitAction = "draft" | "receive";

interface PaymentFormProps {
  defaultValues?: Partial<PaymentFormValues>;
  onSubmit: (values: PaymentFormValues, action: PaymentSubmitAction) => Promise<void>;
  /** Hidden for a brand-new payment, since there's nothing to receive until it's saved as a draft first. */
  allowReceive?: boolean;
  /** Name of the preselected customer, shown before the picker has fetched it (edit / prefilled forms). */
  partyLabel?: string;
}

function FieldError({ message }: { message?: string }) {
  if (!message) return null;
  return <p className="text-destructive text-sm">{message}</p>;
}

function round2(value: number): number {
  return Math.round((value + Number.EPSILON) * 100) / 100;
}

/**
 * Full create/edit form for a Payment In — Payment Information, Invoice
 * Allocation, Summary, and Notes sections. Used by both
 * /payments/in/new and /payments/in/{id}/edit (edit is DRAFT-only; the
 * caller supplies the existing payment as defaultValues).
 */
export function PaymentForm({
  defaultValues,
  onSubmit,
  allowReceive = true,
  partyLabel,
}: PaymentFormProps) {
  const navigate = useNavigate();
  const [formError, setFormError] = useState<string | null>(null);
  const submitAction = useRef<PaymentSubmitAction>("draft");

  const {
    register,
    handleSubmit,
    control,
    watch,
    setValue,
    getValues,
    formState: { errors, isSubmitting },
  } = useForm<PaymentFormValues>({
    resolver: zodResolver(paymentSchema),
    defaultValues: { ...PAYMENT_FORM_DEFAULTS, ...defaultValues },
  });

  const partyId = watch("party");
  const amount = watch("amount");
  const allocations = watch("allocations");
  const paymentMode = watch("payment_mode");

  const { data: outstandingInvoices, isLoading: isLoadingOutstanding } = useQuery({
    queryKey: ["sales-invoices", "outstanding", partyId],
    queryFn: () => getOutstandingInvoices(partyId),
    enabled: Boolean(partyId),
  });

  // Sync the allocation rows to whatever the party's outstanding invoices
  // currently are — preserving any amount already entered for an invoice
  // that's still outstanding, and keeping (rather than silently dropping)
  // a row for an invoice this draft already allocated to even if it's no
  // longer in the fresh outstanding list (e.g. paid off by another
  // payment meanwhile) so the user can see and fix it instead of losing it.
  useEffect(() => {
    if (!outstandingInvoices) return;
    const current = getValues("allocations");
    const synced: AllocationRowFormValues[] = outstandingInvoices.map((invoice) => {
      const existing = current.find((row) => row.invoice === invoice.id);
      return {
        invoice: invoice.id,
        invoice_number: invoice.invoice_number,
        invoice_date: invoice.invoice_date,
        due_date: invoice.due_date,
        grand_total: Number(invoice.grand_total),
        paid_amount: Number(invoice.paid_amount),
        balance_amount: Number(invoice.balance_amount),
        amount: existing?.amount ?? 0,
      };
    });
    const keptFromElsewhere = current.filter(
      (row) => !outstandingInvoices.some((invoice) => invoice.id === row.invoice),
    );
    setValue("allocations", [...synced, ...keptFromElsewhere]);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [outstandingInvoices]);

  // Not memoized — see features/sales/InvoiceForm.tsx for why: watch()
  // reuses the same array reference for a field array across renders even
  // when nested leaf values change, so a useMemo keyed on it would serve a
  // stale total. Recomputing on every render is cheap for a handful of rows.
  const allocated = round2(
    allocations.reduce((sum, row) => sum + (Number.isFinite(row.amount) ? row.amount : 0), 0),
  );
  const unallocated = round2((amount || 0) - allocated);

  const handleFormSubmit = async (values: PaymentFormValues) => {
    setFormError(null);
    try {
      await onSubmit(values, submitAction.current);
    } catch (error) {
      setFormError(toApiError(error).message);
    }
  };

  return (
    <form onSubmit={handleSubmit(handleFormSubmit)} className="space-y-6" noValidate>
      <Card>
        <CardHeader>
          <CardTitle>Payment Information</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <div className="space-y-2">
            <Label htmlFor="party">Customer *</Label>
            <Controller
              control={control}
              name="party"
              render={({ field }) => (
                <PartySelect
                  value={field.value || null}
                  onChange={(nextPartyId) => {
                    field.onChange(nextPartyId ?? 0);
                    // Changing party invalidates any chosen allocations —
                    // never carry them over to a different customer.
                    setValue("allocations", []);
                  }}
                  filterType="CUSTOMER"
                  valueLabel={partyLabel}
                  placeholder="Select a customer..."
                />
              )}
            />
            <FieldError message={errors.party?.message} />
          </div>

          <div className="space-y-2">
            <Label htmlFor="payment_date">Payment Date *</Label>
            <Controller
              control={control}
              name="payment_date"
              render={({ field }) => (
                <DatePicker
                  id="payment_date"
                  value={field.value}
                  onChange={field.onChange}
                  aria-invalid={Boolean(errors.payment_date)}
                />
              )}
            />
            <FieldError message={errors.payment_date?.message} />
          </div>

          <div className="space-y-2">
            <Label htmlFor="payment_mode">Payment Mode *</Label>
            <Controller
              control={control}
              name="payment_mode"
              render={({ field }) => (
                <Select
                  value={field.value}
                  onValueChange={(mode) => {
                    field.onChange(mode);
                    // Changing mode invalidates a mismatched account type
                    // (e.g. Bank Transfer -> Cash) — never carry it over.
                    setValue("bank_account", 0);
                  }}
                >
                  <SelectTrigger id="payment_mode">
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
            <Label htmlFor="bank_account">
              Account{modeRequiresAccount(paymentMode) ? " *" : ""}
            </Label>
            <Controller
              control={control}
              name="bank_account"
              render={({ field }) => (
                <BankAccountSelect
                  id="bank_account"
                  value={field.value || null}
                  onChange={(accountId) => field.onChange(accountId ?? 0)}
                  accountType={allowedAccountTypeForMode(paymentMode) ?? undefined}
                  aria-invalid={Boolean(errors.bank_account)}
                />
              )}
            />
            <FieldError message={errors.bank_account?.message} />
          </div>

          <div className="space-y-2">
            <Label htmlFor="amount">Amount *</Label>
            <Input
              id="amount"
              type="number"
              step="0.01"
              min="0"
              aria-invalid={Boolean(errors.amount)}
              {...register("amount", { valueAsNumber: true })}
            />
            <FieldError message={errors.amount?.message} />
          </div>

          <div className="space-y-2">
            <Label htmlFor="reference_number">Reference Number</Label>
            <Input
              id="reference_number"
              placeholder="Cheque no. / UTR / transaction id..."
              {...register("reference_number")}
            />
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Invoice Allocation</CardTitle>
        </CardHeader>
        <CardContent>
          <InvoiceAllocationTable
            control={control}
            register={register}
            setValue={setValue}
            getValues={getValues}
            errors={errors}
            isLoading={isLoadingOutstanding}
            hasParty={Boolean(partyId)}
          />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Summary</CardTitle>
        </CardHeader>
        <CardContent>
          <PaymentSummary amount={amount || 0} allocated={allocated} unallocated={unallocated} />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Notes</CardTitle>
        </CardHeader>
        <CardContent>
          <Textarea rows={3} {...register("notes")} />
        </CardContent>
      </Card>

      {formError && (
        <p role="alert" className="bg-destructive/10 text-destructive rounded-md px-3 py-2 text-sm">
          {formError}
        </p>
      )}

      <div className="flex items-center justify-end gap-2">
        <Button
          type="button"
          variant="outline"
          onClick={() => navigate(-1)}
          disabled={isSubmitting}
        >
          Cancel
        </Button>
        <Button
          type="submit"
          variant="outline"
          disabled={isSubmitting}
          onClick={() => (submitAction.current = "draft")}
        >
          {isSubmitting && submitAction.current === "draft" && (
            <Loader2 className="size-4 animate-spin" />
          )}
          Save Draft
        </Button>
        {allowReceive && (
          <Button
            type="submit"
            disabled={isSubmitting}
            onClick={() => (submitAction.current = "receive")}
          >
            {isSubmitting && submitAction.current === "receive" && (
              <Loader2 className="size-4 animate-spin" />
            )}
            Save &amp; Receive
          </Button>
        )}
      </div>
    </form>
  );
}

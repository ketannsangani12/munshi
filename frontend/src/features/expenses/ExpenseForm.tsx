import { useRef, useState } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import { Loader2 } from "lucide-react";
import { Controller, useForm } from "react-hook-form";
import { useNavigate } from "react-router";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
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
import { allowedAccountTypeForMode, modeRequiresAccount } from "@/types/bankAccount";
import { PAYMENT_MODE_LABELS } from "@/types/payment";
import { TAX_MODE_LABELS } from "@/types/sales";

import { EXPENSE_FORM_DEFAULTS, expenseSchema, type ExpenseFormValues } from "./expense-schema";
import { ExpenseCategorySelect } from "./ExpenseCategorySelect";
import { ExpenseTaxSummary } from "./ExpenseTaxSummary";

export type ExpenseSubmitAction = "draft" | "record";

interface ExpenseFormProps {
  defaultValues?: Partial<ExpenseFormValues>;
  onSubmit: (values: ExpenseFormValues, action: ExpenseSubmitAction) => Promise<void>;
  /** Hidden for a brand-new expense, since there's nothing to record until it's saved as a draft first. */
  allowRecord?: boolean;
}

function FieldError({ message }: { message?: string }) {
  if (!message) return null;
  return <p className="text-destructive text-sm">{message}</p>;
}

/**
 * Full create/edit form for an Expense — Expense Information, Amount (GST),
 * and Details sections. Used by both /expenses/new and /expenses/{id}/edit
 * (edit is DRAFT-only; the caller supplies the existing expense as
 * defaultValues). Structurally mirrors features/purchases/PurchaseBillForm.tsx
 * and features/payments/PaymentOutForm.tsx — see those files for the
 * Save Draft / Save & <action> precedent this follows, minus a line-items
 * table (an Expense has none).
 */
export function ExpenseForm({ defaultValues, onSubmit, allowRecord = true }: ExpenseFormProps) {
  const navigate = useNavigate();
  const [formError, setFormError] = useState<string | null>(null);
  const submitAction = useRef<ExpenseSubmitAction>("draft");

  const {
    register,
    handleSubmit,
    control,
    watch,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<ExpenseFormValues>({
    resolver: zodResolver(expenseSchema),
    defaultValues: { ...EXPENSE_FORM_DEFAULTS, ...defaultValues },
  });

  const gstApplicable = watch("gst_applicable");
  const taxMode = watch("tax_mode");
  const gstRate = watch("gst_rate");
  const amount = watch("amount");
  const paymentMode = watch("payment_mode");

  const handleFormSubmit = async (values: ExpenseFormValues) => {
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
          <CardTitle>Expense Information</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <div className="space-y-2">
            <Label htmlFor="expense_date">Expense Date *</Label>
            <Controller
              control={control}
              name="expense_date"
              render={({ field }) => (
                <DatePicker
                  id="expense_date"
                  value={field.value}
                  onChange={field.onChange}
                  aria-invalid={Boolean(errors.expense_date)}
                />
              )}
            />
            <FieldError message={errors.expense_date?.message} />
          </div>

          <div className="space-y-2">
            <Label htmlFor="category">Category *</Label>
            <Controller
              control={control}
              name="category"
              render={({ field }) => (
                <ExpenseCategorySelect
                  id="category"
                  value={field.value}
                  onChange={field.onChange}
                />
              )}
            />
            <FieldError message={errors.category?.message} />
          </div>

          <div className="space-y-2">
            <Label htmlFor="party">Party (optional)</Label>
            <Controller
              control={control}
              name="party"
              render={({ field }) => (
                <PartySelect
                  value={field.value || null}
                  onChange={(partyId) => field.onChange(partyId ?? 0)}
                  filterType="SUPPLIER"
                  placeholder="No party..."
                />
              )}
            />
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
            <Label htmlFor="reference_number">Reference Number</Label>
            <Input
              id="reference_number"
              placeholder="Bill no. / transaction id / cheque no..."
              {...register("reference_number")}
            />
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Amount</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-6 lg:grid-cols-2">
          <div className="space-y-4">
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

            <Controller
              control={control}
              name="gst_applicable"
              render={({ field }) => (
                <div className="flex items-center gap-2">
                  <Checkbox
                    id="gst_applicable"
                    checked={field.value}
                    onCheckedChange={(checked) => {
                      const isChecked = checked === true;
                      field.onChange(isChecked);
                      if (!isChecked) {
                        setValue("tax_mode", "NO_TAX");
                        setValue("gst_rate", 0);
                      } else if (taxMode === "NO_TAX") {
                        setValue("tax_mode", "INTRA_STATE");
                      }
                    }}
                  />
                  <Label htmlFor="gst_applicable" className="cursor-pointer font-normal">
                    GST Applicable
                  </Label>
                </div>
              )}
            />

            {gstApplicable && (
              <div className="grid grid-cols-2 gap-4">
                <div className="space-y-2">
                  <Label htmlFor="tax_mode">Tax Mode *</Label>
                  <Controller
                    control={control}
                    name="tax_mode"
                    render={({ field }) => (
                      <Select value={field.value} onValueChange={field.onChange}>
                        <SelectTrigger id="tax_mode">
                          <SelectValue />
                        </SelectTrigger>
                        <SelectContent>
                          {Object.entries(TAX_MODE_LABELS)
                            .filter(([mode]) => mode !== "NO_TAX")
                            .map(([mode, label]) => (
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
                  <Label htmlFor="gst_rate">GST Rate (%) *</Label>
                  <Input
                    id="gst_rate"
                    type="number"
                    step="0.01"
                    min="0"
                    max="100"
                    aria-invalid={Boolean(errors.gst_rate)}
                    {...register("gst_rate", { valueAsNumber: true })}
                  />
                  <FieldError message={errors.gst_rate?.message} />
                </div>
              </div>
            )}
          </div>

          <ExpenseTaxSummary
            gstApplicable={gstApplicable}
            taxMode={taxMode}
            gstRate={gstRate || 0}
            amount={amount || 0}
          />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Details</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2">
          <div className="space-y-2">
            <Label htmlFor="description">Description</Label>
            <Textarea id="description" rows={3} {...register("description")} />
          </div>
          <div className="space-y-2">
            <Label htmlFor="notes">Notes</Label>
            <Textarea id="notes" rows={3} {...register("notes")} />
          </div>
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
        {allowRecord && (
          <Button
            type="submit"
            disabled={isSubmitting}
            onClick={() => (submitAction.current = "record")}
          >
            {isSubmitting && submitAction.current === "record" && (
              <Loader2 className="size-4 animate-spin" />
            )}
            Save &amp; Record
          </Button>
        )}
      </div>
    </form>
  );
}

import { useEffect, useRef, useState } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import { useQuery } from "@tanstack/react-query";
import { addDays, format, parseISO } from "date-fns";
import { Loader2 } from "lucide-react";
import { Controller, useForm } from "react-hook-form";
import { useNavigate } from "react-router";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { DatePicker } from "@/components/ui/date-picker";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { calculateInvoiceTotals } from "@/features/sales/calculations";
import { PartySelect } from "@/features/parties/PartySelect";
import { PaymentTermSelect } from "@/features/settings/PaymentTermSelect";
import { toApiError } from "@/services/apiClient";
import { getParty } from "@/services/partyService";
import { listPaymentTerms } from "@/services/paymentTermService";
import { TAX_MODE_LABELS } from "@/types/sales";

import {
  PURCHASE_BILL_FORM_DEFAULTS,
  purchaseBillSchema,
  type PurchaseBillFormValues,
} from "./purchase-bill-schema";
import { PurchaseBillItemsTable } from "./PurchaseBillItemsTable";
import { PurchaseBillSummary } from "./PurchaseBillSummary";

export type PurchaseBillSubmitAction = "draft" | "finalize";

interface PurchaseBillFormProps {
  defaultValues?: Partial<PurchaseBillFormValues>;
  onSubmit: (values: PurchaseBillFormValues, action: PurchaseBillSubmitAction) => Promise<void>;
  /** Hidden for a brand-new bill, since there's nothing to finalize until it's saved as a draft first. */
  allowFinalize?: boolean;
}

function FieldError({ message }: { message?: string }) {
  if (!message) return null;
  return <p className="text-destructive text-sm">{message}</p>;
}

/**
 * Full create/edit form for a Purchase Bill — Bill Information, Items,
 * Summary and Additional sections. Used by both /purchases/bills/new and
 * /purchases/bills/{id}/edit (edit is DRAFT-only; the caller enforces that
 * and supplies the existing bill as defaultValues). Structurally mirrors
 * features/sales/InvoiceForm.tsx — see that file for the precedent this
 * follows (due-date mirroring, payment-term auto-resolve on party select).
 */
export function PurchaseBillForm({
  defaultValues,
  onSubmit,
  allowFinalize = true,
}: PurchaseBillFormProps) {
  const navigate = useNavigate();
  const [formError, setFormError] = useState<string | null>(null);
  const submitAction = useRef<PurchaseBillSubmitAction>("draft");

  const {
    register,
    handleSubmit,
    control,
    watch,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<PurchaseBillFormValues>({
    resolver: zodResolver(purchaseBillSchema),
    defaultValues: { ...PURCHASE_BILL_FORM_DEFAULTS, ...defaultValues },
  });

  const items = watch("items");
  const taxMode = watch("tax_mode");
  const discountType = watch("discount_type");
  const discountValue = watch("discount_value");
  const billDate = watch("bill_date");
  const paymentTermId = watch("payment_term");

  // Not memoized: react-hook-form's watch() reuses the same array/object
  // reference for a field array across renders even when nested leaf
  // values change (it mutates internal state in place), so a useMemo
  // keyed on that reference would silently serve a stale calculation. See
  // features/sales/InvoiceForm.tsx for the same note in more detail.
  const totals = calculateInvoiceTotals(taxMode, discountType, discountValue || 0, items);

  // Same list PaymentTermSelect fetches — react-query dedupes the request,
  // this just needs the term's `days` to mirror due_date for display.
  const { data: paymentTerms } = useQuery({
    queryKey: ["payment-terms", "select"],
    queryFn: listPaymentTerms,
    staleTime: 60_000,
  });

  // Due date is authoritatively computed server-side from bill_date +
  // payment_term.days (see apps.purchases.services.stamp_payment_term) —
  // this mirrors that purely so the user sees it update immediately, and
  // is never itself sent to the API (see toPurchaseBillPayload).
  useEffect(() => {
    const term = paymentTerms?.find((candidate) => candidate.id === paymentTermId);
    if (!term || !billDate) return;
    const parsedBillDate = parseISO(billDate);
    if (Number.isNaN(parsedBillDate.getTime())) return;
    setValue("due_date", format(addDays(parsedBillDate, term.days), "yyyy-MM-dd"));
  }, [paymentTerms, paymentTermId, billDate, setValue]);

  // Fired only when the user actively picks a supplier (never on initial
  // mount/defaultValues), so editing an existing draft's already-chosen
  // payment term is never silently clobbered.
  const handlePartyChange = async (partyId: number | null) => {
    setValue("party", partyId ?? 0, { shouldValidate: true });
    if (!partyId) return;
    try {
      const party = await getParty(partyId);
      if (party.resolved_payment_term_id) {
        setValue("payment_term", party.resolved_payment_term_id, { shouldValidate: true });
      }
    } catch {
      // Best-effort UX only — the backend still authoritatively resolves
      // the term server-side if the form is submitted without one chosen.
    }
  };

  const handleFormSubmit = async (values: PurchaseBillFormValues) => {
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
          <CardTitle>Bill Information</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <div className="space-y-2 sm:col-span-2 lg:col-span-1">
            <Label htmlFor="party">Supplier *</Label>
            <Controller
              control={control}
              name="party"
              render={({ field }) => (
                <PartySelect
                  value={field.value || null}
                  onChange={(partyId) => void handlePartyChange(partyId)}
                  filterType="SUPPLIER"
                  placeholder="Select a supplier..."
                />
              )}
            />
            <FieldError message={errors.party?.message} />
          </div>

          <div className="space-y-2">
            <Label htmlFor="bill_date">Bill Date *</Label>
            <Controller
              control={control}
              name="bill_date"
              render={({ field }) => (
                <DatePicker
                  id="bill_date"
                  value={field.value}
                  onChange={field.onChange}
                  aria-invalid={Boolean(errors.bill_date)}
                />
              )}
            />
            <FieldError message={errors.bill_date?.message} />
          </div>

          <div className="space-y-2">
            <Label htmlFor="payment_term">Payment Terms *</Label>
            <Controller
              control={control}
              name="payment_term"
              render={({ field }) => (
                <PaymentTermSelect
                  id="payment_term"
                  value={field.value}
                  onChange={(id) => field.onChange(id ?? 0)}
                />
              )}
            />
            <FieldError message={errors.payment_term?.message} />
          </div>

          <div className="space-y-2">
            <Label htmlFor="due_date">Due Date</Label>
            <DatePicker id="due_date" value={watch("due_date")} onChange={() => {}} disabled />
            <p className="text-muted-foreground text-xs">
              Calculated automatically from the bill date and payment terms.
            </p>
          </div>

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
                    {Object.entries(TAX_MODE_LABELS).map(([mode, label]) => (
                      <SelectItem key={mode} value={mode}>
                        {label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              )}
            />
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Items</CardTitle>
        </CardHeader>
        <CardContent>
          <PurchaseBillItemsTable
            control={control}
            register={register}
            setValue={setValue}
            errors={errors}
            calculatedLines={totals.lines}
          />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Summary</CardTitle>
        </CardHeader>
        <CardContent>
          <PurchaseBillSummary control={control} register={register} totals={totals} />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Additional</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2">
          <div className="space-y-2">
            <Label htmlFor="notes">Notes</Label>
            <Textarea id="notes" rows={3} {...register("notes")} />
          </div>
          <div className="space-y-2">
            <Label htmlFor="terms_and_conditions">Terms &amp; Conditions</Label>
            <Textarea id="terms_and_conditions" rows={3} {...register("terms_and_conditions")} />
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
        {allowFinalize && (
          <Button
            type="submit"
            disabled={isSubmitting}
            onClick={() => (submitAction.current = "finalize")}
          >
            {isSubmitting && submitAction.current === "finalize" && (
              <Loader2 className="size-4 animate-spin" />
            )}
            Save &amp; Finalize
          </Button>
        )}
      </div>
    </form>
  );
}

import { useRef, useState } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import { useQuery } from "@tanstack/react-query";
import { Download, Loader2 } from "lucide-react";
import { Controller, useForm } from "react-hook-form";
import { useNavigate } from "react-router";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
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
import { toApiError } from "@/services/apiClient";
import { getDebitablePurchaseBills, getPurchaseBill } from "@/services/purchaseBillService";
import { DEBIT_NOTE_REASON_LABELS } from "@/types/debitNote";
import { TAX_MODE_LABELS } from "@/types/sales";

import {
  DEBIT_NOTE_FORM_DEFAULTS,
  debitNoteSchema,
  type DebitNoteFormValues,
} from "./debit-note-schema";
import { DebitNoteItemsTable } from "./DebitNoteItemsTable";
import { DebitNoteSummary } from "./DebitNoteSummary";

export type DebitNoteSubmitAction = "draft" | "record";

interface DebitNoteFormProps {
  defaultValues?: Partial<DebitNoteFormValues>;
  onSubmit: (values: DebitNoteFormValues, action: DebitNoteSubmitAction) => Promise<void>;
  /** Hidden for a brand-new debit note, since there's nothing to record until it's saved as a draft first. */
  allowRecord?: boolean;
}

function FieldError({ message }: { message?: string }) {
  if (!message) return null;
  return <p className="text-destructive text-sm">{message}</p>;
}

function formatMoney(amount: string | number): string {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
  }).format(Number(amount));
}

/**
 * Full create/edit form for a Debit Note — Supplier/Bill, Items, Summary
 * and Details sections. Mirrors features/credit-notes/CreditNoteForm.tsx
 * exactly (the sales-side counterpart), with a "Bill Information" panel
 * once a Purchase Bill is selected and a "Load Bill Items" convenience
 * action. Used by both /debit-notes/new and /debit-notes/{id}/edit (edit
 * is DRAFT-only; the caller supplies the existing debit note as
 * defaultValues).
 */
export function DebitNoteForm({ defaultValues, onSubmit, allowRecord = true }: DebitNoteFormProps) {
  const navigate = useNavigate();
  const [formError, setFormError] = useState<string | null>(null);
  const [isLoadingBillItems, setIsLoadingBillItems] = useState(false);
  const submitAction = useRef<DebitNoteSubmitAction>("draft");

  const {
    register,
    handleSubmit,
    control,
    watch,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<DebitNoteFormValues>({
    resolver: zodResolver(debitNoteSchema),
    defaultValues: { ...DEBIT_NOTE_FORM_DEFAULTS, ...defaultValues },
  });

  const partyId = watch("party");
  const purchaseBillId = watch("purchase_bill");
  const items = watch("items");
  const taxMode = watch("tax_mode");
  const discountType = watch("discount_type");
  const discountValue = watch("discount_value");

  // Not memoized: watch() reuses the same array reference for a field
  // array across renders even when nested leaf values change — see
  // features/sales/InvoiceForm.tsx for the same note in more detail.
  const totals = calculateInvoiceTotals(taxMode, discountType, discountValue || 0, items);

  const { data: debitableBills, isLoading: isLoadingBills } = useQuery({
    queryKey: ["purchase-bills", "debitable", partyId],
    queryFn: () => getDebitablePurchaseBills(partyId),
    enabled: Boolean(partyId),
  });

  const selectedBill = debitableBills?.find((bill) => bill.id === purchaseBillId);

  const handlePartyChange = (nextPartyId: number | null) => {
    setValue("party", nextPartyId ?? 0, { shouldValidate: true });
    // Changing supplier invalidates the chosen bill and any loaded items
    // — never carry them over to a different supplier.
    setValue("purchase_bill", 0);
    setValue("items", []);
  };

  const handleBillChange = (nextBillId: number) => {
    setValue("purchase_bill", nextBillId, { shouldValidate: true });
    // Items loaded from the previous bill no longer make sense once the
    // reference bill changes.
    setValue("items", []);
  };

  const handleLoadBillItems = async () => {
    if (!purchaseBillId) return;
    setIsLoadingBillItems(true);
    try {
      const bill = await getPurchaseBill(purchaseBillId);
      setValue(
        "items",
        bill.items.map((line) => ({
          item: line.item,
          item_name: line.item_name,
          item_code: line.item_code,
          unit_name: line.unit_name,
          hsn_sac: line.hsn_sac,
          description: line.description,
          quantity: Number(line.quantity),
          rate: Number(line.rate),
          discount_type: line.discount_type,
          discount_value: Number(line.discount_value),
          gst_rate: Number(line.gst_rate),
        })),
      );
    } catch (error) {
      setFormError(toApiError(error).message);
    } finally {
      setIsLoadingBillItems(false);
    }
  };

  const handleFormSubmit = async (values: DebitNoteFormValues) => {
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
          <CardTitle>Supplier / Purchase Bill</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <div className="space-y-2">
            <Label htmlFor="party">Supplier *</Label>
            <Controller
              control={control}
              name="party"
              render={({ field }) => (
                <PartySelect
                  value={field.value || null}
                  onChange={handlePartyChange}
                  filterType="SUPPLIER"
                  placeholder="Select a supplier..."
                />
              )}
            />
            <FieldError message={errors.party?.message} />
          </div>

          <div className="space-y-2">
            <Label htmlFor="purchase_bill">Purchase Bill *</Label>
            <Controller
              control={control}
              name="purchase_bill"
              render={({ field }) => (
                <Select
                  value={field.value ? String(field.value) : undefined}
                  onValueChange={(value) => handleBillChange(Number(value))}
                  disabled={!partyId || isLoadingBills}
                >
                  <SelectTrigger id="purchase_bill">
                    <SelectValue
                      placeholder={
                        !partyId
                          ? "Select a supplier first"
                          : isLoadingBills
                            ? "Loading bills..."
                            : "Select a bill..."
                      }
                    />
                  </SelectTrigger>
                  <SelectContent>
                    {(debitableBills ?? []).map((bill) => (
                      <SelectItem key={bill.id} value={String(bill.id)}>
                        {bill.bill_number} — {formatMoney(bill.total_amount)}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              )}
            />
            <FieldError message={errors.purchase_bill?.message} />
          </div>

          <div className="space-y-2">
            <Label htmlFor="debit_note_date">Debit Note Date *</Label>
            <Controller
              control={control}
              name="debit_note_date"
              render={({ field }) => (
                <DatePicker
                  id="debit_note_date"
                  value={field.value}
                  onChange={field.onChange}
                  aria-invalid={Boolean(errors.debit_note_date)}
                />
              )}
            />
            <FieldError message={errors.debit_note_date?.message} />
          </div>

          <div className="space-y-2">
            <Label htmlFor="reason">Reason *</Label>
            <Controller
              control={control}
              name="reason"
              render={({ field }) => (
                <Select value={field.value} onValueChange={field.onChange}>
                  <SelectTrigger id="reason">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {Object.entries(DEBIT_NOTE_REASON_LABELS).map(([reason, label]) => (
                      <SelectItem key={reason} value={reason}>
                        {label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              )}
            />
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

          <div className="space-y-2 sm:col-span-2 lg:col-span-3">
            <Label htmlFor="description">Description</Label>
            <Textarea
              id="description"
              rows={2}
              placeholder="e.g. Goods returned to supplier — 10 damaged units."
              {...register("description")}
            />
          </div>
        </CardContent>
      </Card>

      {selectedBill && (
        <Card>
          <CardHeader>
            <CardTitle>Bill Information</CardTitle>
          </CardHeader>
          <CardContent className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
            <div>
              <p className="text-muted-foreground text-xs">Bill Number</p>
              <p className="text-sm font-medium">{selectedBill.bill_number}</p>
            </div>
            <div>
              <p className="text-muted-foreground text-xs">Original Total</p>
              <p className="text-sm font-medium">{formatMoney(selectedBill.total_amount)}</p>
            </div>
            <div>
              <p className="text-muted-foreground text-xs">Paid Amount</p>
              <p className="text-sm font-medium">{formatMoney(selectedBill.paid_amount)}</p>
            </div>
            <div>
              <p className="text-muted-foreground text-xs">Existing Debit Notes</p>
              <p className="text-sm font-medium">{formatMoney(selectedBill.debited_amount)}</p>
            </div>
            <div className="sm:col-span-2 lg:col-span-1">
              <p className="text-muted-foreground text-xs">Outstanding</p>
              <p className="text-sm font-medium">{formatMoney(selectedBill.balance_amount)}</p>
            </div>
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <CardTitle>Items</CardTitle>
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={!purchaseBillId || isLoadingBillItems}
            onClick={() => void handleLoadBillItems()}
          >
            {isLoadingBillItems ? (
              <Loader2 className="size-4 animate-spin" />
            ) : (
              <Download className="size-4" />
            )}
            Load Bill Items
          </Button>
        </CardHeader>
        <CardContent>
          <DebitNoteItemsTable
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
          <DebitNoteSummary control={control} register={register} totals={totals} />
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
          <Controller
            control={control}
            name="return_to_supplier"
            render={({ field }) => (
              <div className="flex items-start gap-2 sm:col-span-2">
                <Checkbox
                  id="return_to_supplier"
                  checked={field.value}
                  onCheckedChange={(checked) => field.onChange(checked === true)}
                />
                <div>
                  <Label htmlFor="return_to_supplier" className="cursor-pointer font-normal">
                    Return items to supplier
                  </Label>
                  <p className="text-muted-foreground text-xs">
                    Check this only if the goods were physically returned to the supplier. Leave
                    unchecked for purely financial debit notes (price corrections, billing
                    corrections, etc.).
                  </p>
                </div>
              </div>
            )}
          />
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

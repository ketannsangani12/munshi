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
import { getCreditableInvoices, getInvoice } from "@/services/salesInvoiceService";
import { CREDIT_NOTE_REASON_LABELS } from "@/types/creditNote";
import { TAX_MODE_LABELS } from "@/types/sales";

import {
  CREDIT_NOTE_FORM_DEFAULTS,
  creditNoteSchema,
  type CreditNoteFormValues,
} from "./credit-note-schema";
import { CreditNoteItemsTable } from "./CreditNoteItemsTable";
import { CreditNoteSummary } from "./CreditNoteSummary";

export type CreditNoteSubmitAction = "draft" | "record";

interface CreditNoteFormProps {
  defaultValues?: Partial<CreditNoteFormValues>;
  onSubmit: (values: CreditNoteFormValues, action: CreditNoteSubmitAction) => Promise<void>;
  /** Hidden for a brand-new credit note, since there's nothing to record until it's saved as a draft first. */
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
 * Full create/edit form for a Credit Note — Customer/Invoice, Items,
 * Summary and Details sections. Mirrors features/purchases/PurchaseBillForm.tsx
 * structurally (Save Draft / Save & Record precedent), with an added
 * "Invoice Information" panel (spec §21) and a "Load Invoice Items"
 * convenience action (spec §22) unique to Credit Notes. Used by both
 * /credit-notes/new and /credit-notes/{id}/edit (edit is DRAFT-only; the
 * caller supplies the existing credit note as defaultValues).
 */
export function CreditNoteForm({
  defaultValues,
  onSubmit,
  allowRecord = true,
}: CreditNoteFormProps) {
  const navigate = useNavigate();
  const [formError, setFormError] = useState<string | null>(null);
  const [isLoadingInvoiceItems, setIsLoadingInvoiceItems] = useState(false);
  const submitAction = useRef<CreditNoteSubmitAction>("draft");

  const {
    register,
    handleSubmit,
    control,
    watch,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<CreditNoteFormValues>({
    resolver: zodResolver(creditNoteSchema),
    defaultValues: { ...CREDIT_NOTE_FORM_DEFAULTS, ...defaultValues },
  });

  const partyId = watch("party");
  const salesInvoiceId = watch("sales_invoice");
  const items = watch("items");
  const taxMode = watch("tax_mode");
  const discountType = watch("discount_type");
  const discountValue = watch("discount_value");

  // Not memoized: watch() reuses the same array reference for a field
  // array across renders even when nested leaf values change — see
  // features/sales/InvoiceForm.tsx for the same note in more detail.
  const totals = calculateInvoiceTotals(taxMode, discountType, discountValue || 0, items);

  const { data: creditableInvoices, isLoading: isLoadingInvoices } = useQuery({
    queryKey: ["sales-invoices", "creditable", partyId],
    queryFn: () => getCreditableInvoices(partyId),
    enabled: Boolean(partyId),
  });

  const selectedInvoice = creditableInvoices?.find((invoice) => invoice.id === salesInvoiceId);

  const handlePartyChange = (nextPartyId: number | null) => {
    setValue("party", nextPartyId ?? 0, { shouldValidate: true });
    // Changing customer invalidates the chosen invoice and any loaded
    // items — never carry them over to a different customer.
    setValue("sales_invoice", 0);
    setValue("items", []);
  };

  const handleInvoiceChange = (nextInvoiceId: number) => {
    setValue("sales_invoice", nextInvoiceId, { shouldValidate: true });
    // Items loaded from the previous invoice no longer make sense once
    // the reference invoice changes.
    setValue("items", []);
  };

  const handleLoadInvoiceItems = async () => {
    if (!salesInvoiceId) return;
    setIsLoadingInvoiceItems(true);
    try {
      const invoice = await getInvoice(salesInvoiceId);
      setValue(
        "items",
        invoice.items.map((line) => ({
          item: line.item,
          item_name: line.item_name,
          item_code: line.item_code,
          unit_name: line.unit,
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
      setIsLoadingInvoiceItems(false);
    }
  };

  const handleFormSubmit = async (values: CreditNoteFormValues) => {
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
          <CardTitle>Customer / Invoice</CardTitle>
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
                  onChange={handlePartyChange}
                  filterType="CUSTOMER"
                  placeholder="Select a customer..."
                />
              )}
            />
            <FieldError message={errors.party?.message} />
          </div>

          <div className="space-y-2">
            <Label htmlFor="sales_invoice">Sales Invoice *</Label>
            <Controller
              control={control}
              name="sales_invoice"
              render={({ field }) => (
                <Select
                  value={field.value ? String(field.value) : undefined}
                  onValueChange={(value) => handleInvoiceChange(Number(value))}
                  disabled={!partyId || isLoadingInvoices}
                >
                  <SelectTrigger id="sales_invoice">
                    <SelectValue
                      placeholder={
                        !partyId
                          ? "Select a customer first"
                          : isLoadingInvoices
                            ? "Loading invoices..."
                            : "Select an invoice..."
                      }
                    />
                  </SelectTrigger>
                  <SelectContent>
                    {(creditableInvoices ?? []).map((invoice) => (
                      <SelectItem key={invoice.id} value={String(invoice.id)}>
                        {invoice.invoice_number} — {formatMoney(invoice.grand_total)}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              )}
            />
            <FieldError message={errors.sales_invoice?.message} />
          </div>

          <div className="space-y-2">
            <Label htmlFor="credit_note_date">Credit Note Date *</Label>
            <Controller
              control={control}
              name="credit_note_date"
              render={({ field }) => (
                <DatePicker
                  id="credit_note_date"
                  value={field.value}
                  onChange={field.onChange}
                  aria-invalid={Boolean(errors.credit_note_date)}
                />
              )}
            />
            <FieldError message={errors.credit_note_date?.message} />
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
                    {Object.entries(CREDIT_NOTE_REASON_LABELS).map(([reason, label]) => (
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
              placeholder="e.g. Customer returned 10 damaged sarees."
              {...register("description")}
            />
          </div>
        </CardContent>
      </Card>

      {selectedInvoice && (
        <Card>
          <CardHeader>
            <CardTitle>Invoice Information</CardTitle>
          </CardHeader>
          <CardContent className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
            <div>
              <p className="text-muted-foreground text-xs">Invoice Number</p>
              <p className="text-sm font-medium">{selectedInvoice.invoice_number}</p>
            </div>
            <div>
              <p className="text-muted-foreground text-xs">Original Total</p>
              <p className="text-sm font-medium">{formatMoney(selectedInvoice.grand_total)}</p>
            </div>
            <div>
              <p className="text-muted-foreground text-xs">Paid Amount</p>
              <p className="text-sm font-medium">{formatMoney(selectedInvoice.paid_amount)}</p>
            </div>
            <div>
              <p className="text-muted-foreground text-xs">Existing Credit Notes</p>
              <p className="text-sm font-medium">{formatMoney(selectedInvoice.credited_amount)}</p>
            </div>
            <div>
              <p className="text-muted-foreground text-xs">Available Credit</p>
              <p className="text-sm font-medium">
                {formatMoney(
                  Number(selectedInvoice.grand_total) - Number(selectedInvoice.credited_amount),
                )}
              </p>
            </div>
            <div className="sm:col-span-2 lg:col-span-1">
              <p className="text-muted-foreground text-xs">Outstanding Amount</p>
              <p className="text-sm font-medium">{formatMoney(selectedInvoice.balance_amount)}</p>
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
            disabled={!salesInvoiceId || isLoadingInvoiceItems}
            onClick={() => void handleLoadInvoiceItems()}
          >
            {isLoadingInvoiceItems ? (
              <Loader2 className="size-4 animate-spin" />
            ) : (
              <Download className="size-4" />
            )}
            Load Invoice Items
          </Button>
        </CardHeader>
        <CardContent>
          <CreditNoteItemsTable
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
          <CreditNoteSummary control={control} register={register} totals={totals} />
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
            name="return_to_stock"
            render={({ field }) => (
              <div className="flex items-start gap-2 sm:col-span-2">
                <Checkbox
                  id="return_to_stock"
                  checked={field.value}
                  onCheckedChange={(checked) => field.onChange(checked === true)}
                />
                <div>
                  <Label htmlFor="return_to_stock" className="cursor-pointer font-normal">
                    Return items to stock
                  </Label>
                  <p className="text-muted-foreground text-xs">
                    Check this only if the goods were physically returned. Leave unchecked for
                    purely financial credit notes (price corrections, billing corrections, etc.).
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

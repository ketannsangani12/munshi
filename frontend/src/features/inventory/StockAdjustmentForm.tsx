import { useState } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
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
import { toApiError } from "@/services/apiClient";
import { STOCK_ADJUSTMENT_REASON_LABELS } from "@/types/inventory";

import {
  STOCK_ADJUSTMENT_FORM_DEFAULTS,
  stockAdjustmentSchema,
  type StockAdjustmentFormValues,
} from "./stock-adjustment-schema";
import { StockAdjustmentItemsTable } from "./StockAdjustmentItemsTable";

export type StockAdjustmentSubmitAction = "draft" | "record";

interface StockAdjustmentFormProps {
  defaultValues?: Partial<StockAdjustmentFormValues>;
  onSubmit: (values: StockAdjustmentFormValues, action: StockAdjustmentSubmitAction) => Promise<void>;
  /** Hidden for a brand-new adjustment, since there's nothing to record until it's saved as a draft first. */
  allowRecord?: boolean;
}

function FieldError({ message }: { message?: string }) {
  if (!message) return null;
  return <p className="text-destructive text-sm">{message}</p>;
}

/**
 * Full create/edit form for a Stock Adjustment — Details and Items
 * sections only, no GST/money calculation at all. Mirrors
 * features/debit-notes/DebitNoteForm.tsx's structure (Save Draft / Save &
 * Record precedent) without the party/bill/summary machinery, since a
 * Stock Adjustment isn't a financial document. Used by both
 * /stock-adjustments/new and /stock-adjustments/{id}/edit (edit is
 * DRAFT-only; the caller supplies the existing adjustment as
 * defaultValues).
 */
export function StockAdjustmentForm({
  defaultValues,
  onSubmit,
  allowRecord = true,
}: StockAdjustmentFormProps) {
  const navigate = useNavigate();
  const [formError, setFormError] = useState<string | null>(null);
  const [submitAction, setSubmitAction] = useState<StockAdjustmentSubmitAction>("draft");

  const {
    register,
    handleSubmit,
    control,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<StockAdjustmentFormValues>({
    resolver: zodResolver(stockAdjustmentSchema),
    defaultValues: { ...STOCK_ADJUSTMENT_FORM_DEFAULTS, ...defaultValues },
  });

  const handleFormSubmit = async (values: StockAdjustmentFormValues) => {
    setFormError(null);
    try {
      await onSubmit(values, submitAction);
    } catch (error) {
      setFormError(toApiError(error).message);
    }
  };

  return (
    <form onSubmit={handleSubmit(handleFormSubmit)} className="space-y-6" noValidate>
      <Card>
        <CardHeader>
          <CardTitle>Details</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2">
          <div className="space-y-2">
            <Label htmlFor="adjustment_date">Adjustment Date *</Label>
            <Controller
              control={control}
              name="adjustment_date"
              render={({ field }) => (
                <DatePicker
                  id="adjustment_date"
                  value={field.value}
                  onChange={field.onChange}
                  aria-invalid={Boolean(errors.adjustment_date)}
                />
              )}
            />
            <FieldError message={errors.adjustment_date?.message} />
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
                    {Object.entries(STOCK_ADJUSTMENT_REASON_LABELS).map(([reason, label]) => (
                      <SelectItem key={reason} value={reason}>
                        {label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              )}
            />
          </div>

          <div className="space-y-2 sm:col-span-2">
            <Label htmlFor="notes">Notes</Label>
            <Textarea
              id="notes"
              rows={2}
              placeholder="e.g. Annual physical count correction."
              {...register("notes")}
            />
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Items</CardTitle>
        </CardHeader>
        <CardContent>
          <StockAdjustmentItemsTable
            control={control}
            register={register}
            setValue={setValue}
            errors={errors}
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
          onClick={() => setSubmitAction("draft")}
        >
          {isSubmitting && submitAction === "draft" && (
            <Loader2 className="size-4 animate-spin" />
          )}
          Save Draft
        </Button>
        {allowRecord && (
          <Button
            type="submit"
            disabled={isSubmitting}
            onClick={() => setSubmitAction("record")}
          >
            {isSubmitting && submitAction === "record" && (
              <Loader2 className="size-4 animate-spin" />
            )}
            Save &amp; Record
          </Button>
        )}
      </div>
    </form>
  );
}

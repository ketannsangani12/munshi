import { useState } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import { Copy, Loader2 } from "lucide-react";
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
import { PaymentTermSelect } from "@/features/settings/PaymentTermSelect";
import { toApiError } from "@/services/apiClient";

import { AddressFields } from "./AddressFields";
import { PARTY_FORM_DEFAULTS, partySchema, type PartyFormValues } from "./party-schema";

interface PartyFormProps {
  defaultValues?: Partial<PartyFormValues>;
  onSubmit: (values: PartyFormValues) => Promise<void>;
  submitLabel?: string;
}

interface FieldErrorProps {
  message?: string;
}

function FieldError({ message }: FieldErrorProps) {
  if (!message) return null;
  return <p className="text-destructive text-sm">{message}</p>;
}

/**
 * Full create/edit form for a Party. Used by both /parties/new and
 * /parties/{id}/edit — the caller supplies ``defaultValues`` (empty for
 * create, the existing party for edit) and an ``onSubmit`` that calls the
 * right service function.
 */
export function PartyForm({ defaultValues, onSubmit, submitLabel = "Save Party" }: PartyFormProps) {
  const navigate = useNavigate();
  const [formError, setFormError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    control,
    getValues,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<PartyFormValues>({
    resolver: zodResolver(partySchema),
    defaultValues: { ...PARTY_FORM_DEFAULTS, ...defaultValues },
  });

  const handleFormSubmit = async (values: PartyFormValues) => {
    setFormError(null);
    try {
      await onSubmit(values);
    } catch (error) {
      setFormError(toApiError(error).message);
    }
  };

  const handleCopyBillingToShipping = () => {
    setValue("shipping", { ...getValues("billing") }, { shouldDirty: true, shouldValidate: true });
  };

  return (
    <form onSubmit={handleSubmit(handleFormSubmit)} className="space-y-6" noValidate>
      <Card>
        <CardHeader>
          <CardTitle>Basic Information</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2">
          <div className="space-y-2 sm:col-span-2">
            <Label htmlFor="name">Party Name *</Label>
            <Input id="name" aria-invalid={Boolean(errors.name)} {...register("name")} />
            <FieldError message={errors.name?.message} />
          </div>

          <div className="space-y-2">
            <Label htmlFor="party_type">Party Type *</Label>
            <Controller
              control={control}
              name="party_type"
              render={({ field }) => (
                <Select value={field.value} onValueChange={field.onChange}>
                  <SelectTrigger id="party_type" aria-invalid={Boolean(errors.party_type)}>
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="CUSTOMER">Customer</SelectItem>
                    <SelectItem value="SUPPLIER">Supplier</SelectItem>
                    <SelectItem value="BOTH">Both</SelectItem>
                  </SelectContent>
                </Select>
              )}
            />
            <FieldError message={errors.party_type?.message} />
          </div>

          <div className="space-y-2">
            <Label htmlFor="contact_person">Contact Person</Label>
            <Input id="contact_person" {...register("contact_person")} />
          </div>

          <div className="space-y-2">
            <Label htmlFor="phone">Phone</Label>
            <Input id="phone" type="tel" {...register("phone")} />
          </div>

          <div className="space-y-2">
            <Label htmlFor="alternate_phone">Alternate Phone</Label>
            <Input id="alternate_phone" type="tel" {...register("alternate_phone")} />
          </div>

          <div className="space-y-2 sm:col-span-2">
            <Label htmlFor="email">Email</Label>
            <Input
              id="email"
              type="email"
              aria-invalid={Boolean(errors.email)}
              {...register("email")}
            />
            <FieldError message={errors.email?.message} />
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Tax Information</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2">
          <div className="space-y-2">
            <Label htmlFor="gstin">GSTIN</Label>
            <Input
              id="gstin"
              placeholder="22AAAAA0000A1Z5"
              aria-invalid={Boolean(errors.gstin)}
              {...register("gstin", {
                onChange: (e) => {
                  e.target.value = e.target.value.toUpperCase();
                },
              })}
            />
            <FieldError message={errors.gstin?.message} />
          </div>

          <div className="space-y-2">
            <Label htmlFor="pan">PAN</Label>
            <Input
              id="pan"
              placeholder="AAAAA0000A"
              aria-invalid={Boolean(errors.pan)}
              {...register("pan", {
                onChange: (e) => {
                  e.target.value = e.target.value.toUpperCase();
                },
              })}
            />
            <FieldError message={errors.pan?.message} />
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Billing Address</CardTitle>
        </CardHeader>
        <CardContent>
          <AddressFields control={control} register={register} errors={errors} prefix="billing" />
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex-row items-center justify-between">
          <CardTitle>Shipping Address</CardTitle>
          <Button type="button" variant="outline" size="sm" onClick={handleCopyBillingToShipping}>
            <Copy className="size-4" />
            Copy from Billing
          </Button>
        </CardHeader>
        <CardContent>
          <AddressFields control={control} register={register} errors={errors} prefix="shipping" />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Financial Information</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2">
          <div className="space-y-2">
            <Label htmlFor="opening_balance">Opening Balance</Label>
            <Input
              id="opening_balance"
              type="number"
              step="0.01"
              min="0"
              aria-invalid={Boolean(errors.opening_balance)}
              {...register("opening_balance", { valueAsNumber: true })}
            />
            <FieldError message={errors.opening_balance?.message} />
          </div>

          <div className="space-y-2">
            <Label htmlFor="opening_balance_type">Balance Type</Label>
            <Controller
              control={control}
              name="opening_balance_type"
              render={({ field }) => (
                <Select value={field.value} onValueChange={field.onChange}>
                  <SelectTrigger id="opening_balance_type">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="RECEIVABLE">Receivable</SelectItem>
                    <SelectItem value="PAYABLE">Payable</SelectItem>
                  </SelectContent>
                </Select>
              )}
            />
          </div>

          <div className="space-y-2">
            <Label htmlFor="opening_balance_date">Opening Balance Date</Label>
            <Controller
              control={control}
              name="opening_balance_date"
              render={({ field }) => (
                <DatePicker
                  id="opening_balance_date"
                  value={field.value ?? ""}
                  onChange={(value) => field.onChange(value || null)}
                  placeholder="Optional"
                />
              )}
            />
            <p className="text-muted-foreground text-xs">
              The date this balance is as of. Leave blank if it predates any transaction.
            </p>
          </div>

          <div className="space-y-2">
            <Label htmlFor="credit_limit">Credit Limit</Label>
            <Input
              id="credit_limit"
              type="number"
              step="0.01"
              min="0"
              aria-invalid={Boolean(errors.credit_limit)}
              {...register("credit_limit", { valueAsNumber: true })}
            />
            <FieldError message={errors.credit_limit?.message} />
          </div>

          <div className="space-y-2">
            <Label htmlFor="payment_term">Payment Terms</Label>
            <Controller
              control={control}
              name="payment_term"
              render={({ field }) => (
                <PaymentTermSelect
                  id="payment_term"
                  value={field.value}
                  onChange={field.onChange}
                  allowCompanyDefault
                />
              )}
            />
            <FieldError message={errors.payment_term?.message} />
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Additional</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor="notes">Notes</Label>
            <Textarea id="notes" rows={3} {...register("notes")} />
          </div>

          <Controller
            control={control}
            name="is_active"
            render={({ field }) => (
              <div className="flex items-center gap-2">
                <Checkbox
                  id="is_active"
                  checked={field.value}
                  onCheckedChange={(checked) => field.onChange(checked === true)}
                />
                <Label htmlFor="is_active" className="cursor-pointer font-normal">
                  Active
                </Label>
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
        <Button type="submit" disabled={isSubmitting}>
          {isSubmitting && <Loader2 className="size-4 animate-spin" />}
          {submitLabel}
        </Button>
      </div>
    </form>
  );
}

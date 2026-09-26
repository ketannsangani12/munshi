import { useState } from "react";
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
import { toApiError } from "@/services/apiClient";
import { BANK_ACCOUNT_TYPE_LABELS } from "@/types/bankAccount";

import {
  BANK_ACCOUNT_FORM_DEFAULTS,
  bankAccountSchema,
  type BankAccountFormValues,
} from "./bank-account-schema";

interface BankAccountFormProps {
  defaultValues?: Partial<BankAccountFormValues>;
  onSubmit: (values: BankAccountFormValues) => Promise<void>;
  submitLabel?: string;
  /** True once the account is no longer new — locks account type/number (spec §48). */
  isEditing?: boolean;
  /** True once the account has effective transactions — locks opening balance/date (spec §48). */
  openingBalanceLocked?: boolean;
}

function FieldError({ message }: { message?: string }) {
  if (!message) return null;
  return <p className="text-destructive text-sm">{message}</p>;
}

/**
 * Full create/edit form for a Bank/Cash Account. Bank-specific fields
 * (Bank Name, Account Number, IFSC, Branch) only show for account_type
 * BANK (spec §5/§47) — CASH accounts skip straight to Opening Balance.
 */
export function BankAccountForm({
  defaultValues,
  onSubmit,
  submitLabel = "Save Account",
  isEditing = false,
  openingBalanceLocked = false,
}: BankAccountFormProps) {
  const navigate = useNavigate();
  const [formError, setFormError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    control,
    watch,
    formState: { errors, isSubmitting },
  } = useForm<BankAccountFormValues>({
    resolver: zodResolver(bankAccountSchema),
    defaultValues: { ...BANK_ACCOUNT_FORM_DEFAULTS, ...defaultValues },
  });

  const accountType = watch("account_type");
  const isBank = accountType === "BANK";

  const handleFormSubmit = async (values: BankAccountFormValues) => {
    setFormError(null);
    try {
      await onSubmit(values);
    } catch (error) {
      setFormError(toApiError(error).message);
    }
  };

  return (
    <form onSubmit={handleSubmit(handleFormSubmit)} className="space-y-6" noValidate>
      <Card>
        <CardHeader>
          <CardTitle>Account Information</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <div className="space-y-2">
            <Label htmlFor="account_type">Account Type *</Label>
            <Controller
              control={control}
              name="account_type"
              render={({ field }) => (
                <Select value={field.value} onValueChange={field.onChange} disabled={isEditing}>
                  <SelectTrigger id="account_type">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {Object.entries(BANK_ACCOUNT_TYPE_LABELS).map(([type, label]) => (
                      <SelectItem key={type} value={type}>
                        {label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              )}
            />
            {isEditing && (
              <p className="text-muted-foreground text-xs">
                Account type can&apos;t be changed after creation.
              </p>
            )}
          </div>

          <div className="space-y-2">
            <Label htmlFor="account_name">Account Name *</Label>
            <Input
              id="account_name"
              placeholder="e.g. HDFC Current Account, Petty Cash"
              aria-invalid={Boolean(errors.account_name)}
              {...register("account_name")}
            />
            <FieldError message={errors.account_name?.message} />
          </div>

          <Controller
            control={control}
            name="is_active"
            render={({ field }) => (
              <div className="flex items-end gap-2 pb-2">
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

      {isBank && (
        <Card>
          <CardHeader>
            <CardTitle>Bank Details</CardTitle>
          </CardHeader>
          <CardContent className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <div className="space-y-2">
              <Label htmlFor="bank_name">Bank Name *</Label>
              <Input
                id="bank_name"
                aria-invalid={Boolean(errors.bank_name)}
                {...register("bank_name")}
              />
              <FieldError message={errors.bank_name?.message} />
            </div>

            <div className="space-y-2">
              <Label htmlFor="account_number">Account Number *</Label>
              <Input
                id="account_number"
                disabled={isEditing}
                aria-invalid={Boolean(errors.account_number)}
                {...register("account_number")}
              />
              {isEditing ? (
                <p className="text-muted-foreground text-xs">
                  Account number can&apos;t be changed after creation.
                </p>
              ) : (
                <FieldError message={errors.account_number?.message} />
              )}
            </div>

            <div className="space-y-2">
              <Label htmlFor="ifsc_code">IFSC Code *</Label>
              <Input
                id="ifsc_code"
                className="uppercase"
                aria-invalid={Boolean(errors.ifsc_code)}
                {...register("ifsc_code")}
              />
              <FieldError message={errors.ifsc_code?.message} />
            </div>

            <div className="space-y-2">
              <Label htmlFor="branch_name">Branch Name</Label>
              <Input id="branch_name" {...register("branch_name")} />
            </div>
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader>
          <CardTitle>Opening Balance</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2">
          <div className="space-y-2">
            <Label htmlFor="opening_balance">Opening Balance</Label>
            <Input
              id="opening_balance"
              type="number"
              step="0.01"
              min="0"
              disabled={openingBalanceLocked}
              aria-invalid={Boolean(errors.opening_balance)}
              {...register("opening_balance", { valueAsNumber: true })}
            />
            <FieldError message={errors.opening_balance?.message} />
          </div>

          <div className="space-y-2">
            <Label htmlFor="opening_balance_date">Opening Balance Date</Label>
            <Controller
              control={control}
              name="opening_balance_date"
              render={({ field }) => (
                <DatePicker
                  id="opening_balance_date"
                  value={field.value}
                  onChange={field.onChange}
                  disabled={openingBalanceLocked}
                />
              )}
            />
          </div>

          {openingBalanceLocked && (
            <p className="text-muted-foreground text-xs sm:col-span-2">
              This account already has effective transactions, so its opening balance can no longer
              be changed here.
            </p>
          )}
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
        <Button type="submit" disabled={isSubmitting}>
          {isSubmitting && <Loader2 className="size-4 animate-spin" />}
          {submitLabel}
        </Button>
      </div>
    </form>
  );
}

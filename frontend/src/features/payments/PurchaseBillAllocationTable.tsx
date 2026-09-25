import { Wand2 } from "lucide-react";
import {
  useFieldArray,
  type Control,
  type FieldErrors,
  type UseFormGetValues,
  type UseFormRegister,
  type UseFormSetValue,
} from "react-hook-form";

import { EmptyState } from "@/components/common/EmptyState";
import { LoadingState } from "@/components/common/LoadingState";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";

import type { PaymentOutFormValues } from "./payment-out-schema";

interface PurchaseBillAllocationTableProps {
  control: Control<PaymentOutFormValues>;
  register: UseFormRegister<PaymentOutFormValues>;
  setValue: UseFormSetValue<PaymentOutFormValues>;
  getValues: UseFormGetValues<PaymentOutFormValues>;
  errors: FieldErrors<PaymentOutFormValues>;
  isLoading: boolean;
  hasParty: boolean;
  disabled?: boolean;
}

function formatMoney(amount: number): string {
  return new Intl.NumberFormat("en-IN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(amount);
}

function round2(value: number): number {
  return Math.round((value + Number.EPSILON) * 100) / 100;
}

function formatDateOnly(iso: string): string {
  if (!iso) return "—";
  return new Intl.DateTimeFormat("en-IN", { dateStyle: "medium" }).format(new Date(iso));
}

/**
 * The outstanding-purchase-bill allocation table — mirrors
 * features/payments/InvoiceAllocationTable.tsx exactly (see that file for
 * the precedent). Rows come entirely from the outstanding bills fetched
 * for the selected supplier (synced in via setValue by the parent
 * PaymentOutForm) — this component never adds/removes rows itself, it
 * only edits each row's ``amount``. "Auto Allocate" fills rows in their
 * existing (oldest-due-first, server-provided) order until the payment
 * amount is exhausted; the user can still edit afterward.
 */
export function PurchaseBillAllocationTable({
  control,
  register,
  setValue,
  getValues,
  errors,
  isLoading,
  hasParty,
  disabled = false,
}: PurchaseBillAllocationTableProps) {
  const { fields } = useFieldArray({ control, name: "allocations" });

  const handleAutoAllocate = () => {
    let remaining = getValues("amount") || 0;
    fields.forEach((_, index) => {
      const balance = getValues(`allocations.${index}.balance_amount`);
      const give = remaining > 0 ? round2(Math.min(balance, remaining)) : 0;
      setValue(`allocations.${index}.amount`, give, { shouldValidate: true });
      remaining = round2(remaining - give);
    });
  };

  if (!hasParty) {
    return (
      <p className="text-muted-foreground text-sm">
        Select a supplier to see their outstanding purchase bills.
      </p>
    );
  }

  if (isLoading) {
    return <LoadingState label="Loading outstanding purchase bills..." />;
  }

  return (
    <div className="space-y-3">
      {fields.length === 0 ? (
        <EmptyState
          title="No outstanding purchase bills for this party."
          description="You can still record this payment — it will be kept as a supplier advance/unallocated payment."
        />
      ) : (
        <>
          <div className="flex justify-end">
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={handleAutoAllocate}
              disabled={disabled}
            >
              <Wand2 className="size-4" />
              Auto Allocate
            </Button>
          </div>

          <div className="overflow-x-auto rounded-lg border">
            <Table className="min-w-[760px]">
              <TableHeader>
                <TableRow>
                  <TableHead>Purchase Bill</TableHead>
                  <TableHead>Bill Date</TableHead>
                  <TableHead>Due Date</TableHead>
                  <TableHead className="text-right">Total</TableHead>
                  <TableHead className="text-right">Paid</TableHead>
                  <TableHead className="text-right">Outstanding</TableHead>
                  <TableHead className="w-36 text-right">Allocation</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {fields.map((field, index) => {
                  const row = getValues(`allocations.${index}`);
                  const rowError = errors.allocations?.[index]?.amount;
                  return (
                    <TableRow key={field.id}>
                      <TableCell className="font-medium">{row.bill_number}</TableCell>
                      <TableCell>{formatDateOnly(row.bill_date)}</TableCell>
                      <TableCell>{formatDateOnly(row.due_date)}</TableCell>
                      <TableCell className="text-right">{formatMoney(row.total_amount)}</TableCell>
                      <TableCell className="text-right">{formatMoney(row.paid_amount)}</TableCell>
                      <TableCell className="text-right">
                        {formatMoney(row.balance_amount)}
                      </TableCell>
                      <TableCell>
                        <Input
                          type="number"
                          step="0.01"
                          min="0"
                          className="h-9 text-right"
                          disabled={disabled}
                          aria-invalid={Boolean(rowError)}
                          {...register(`allocations.${index}.amount`, { valueAsNumber: true })}
                        />
                        {rowError?.message && (
                          <p className="text-destructive mt-1 text-right text-xs">
                            {rowError.message}
                          </p>
                        )}
                      </TableCell>
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>
          </div>
          {typeof errors.allocations?.message === "string" && (
            <p className="text-destructive text-sm">{errors.allocations.message}</p>
          )}
        </>
      )}
    </div>
  );
}

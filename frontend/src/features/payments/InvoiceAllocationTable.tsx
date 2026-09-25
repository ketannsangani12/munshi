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

import type { PaymentFormValues } from "./payment-schema";

interface InvoiceAllocationTableProps {
  control: Control<PaymentFormValues>;
  register: UseFormRegister<PaymentFormValues>;
  setValue: UseFormSetValue<PaymentFormValues>;
  getValues: UseFormGetValues<PaymentFormValues>;
  errors: FieldErrors<PaymentFormValues>;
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
 * The outstanding-invoice allocation table. Rows come entirely from the
 * outstanding invoices fetched for the selected party (synced in via
 * setValue by the parent PaymentForm) — this component never adds/removes
 * rows itself, it only edits each row's ``amount``. "Auto Allocate" fills
 * rows in their existing (oldest-due-first, server-provided) order until
 * the payment amount is exhausted; the user can still edit afterward.
 */
export function InvoiceAllocationTable({
  control,
  register,
  setValue,
  getValues,
  errors,
  isLoading,
  hasParty,
  disabled = false,
}: InvoiceAllocationTableProps) {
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
        Select a customer to see their outstanding invoices.
      </p>
    );
  }

  if (isLoading) {
    return <LoadingState label="Loading outstanding invoices..." />;
  }

  return (
    <div className="space-y-3">
      {fields.length === 0 ? (
        <EmptyState
          title="No outstanding invoices for this party."
          description="You can still record this payment — it will be kept as a customer advance/unallocated payment."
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
                  <TableHead>Invoice</TableHead>
                  <TableHead>Invoice Date</TableHead>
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
                      <TableCell className="font-medium">{row.invoice_number}</TableCell>
                      <TableCell>{formatDateOnly(row.invoice_date)}</TableCell>
                      <TableCell>{formatDateOnly(row.due_date)}</TableCell>
                      <TableCell className="text-right">{formatMoney(row.grand_total)}</TableCell>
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

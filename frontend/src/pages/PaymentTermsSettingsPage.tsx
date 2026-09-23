import { useEffect, useState } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Loader2, Pencil, Plus, Power, PowerOff, Star, Trash2 } from "lucide-react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { ErrorState } from "@/components/common/ErrorState";
import { PageHeader } from "@/components/common/PageHeader";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";
import {
  PAYMENT_TERM_FORM_DEFAULTS,
  paymentTermSchema,
  type PaymentTermFormValues,
} from "@/features/settings/payment-term-schema";
import { toApiError } from "@/services/apiClient";
import {
  createPaymentTerm,
  deletePaymentTerm,
  listPaymentTerms,
  setDefaultPaymentTerm,
  updatePaymentTerm,
} from "@/services/paymentTermService";
import type { PaymentTerm } from "@/types/paymentTerm";

/**
 * Full CRUD management for a company's Payment Terms: create/edit, set
 * default, activate/deactivate, delete. Payment terms are reusable
 * "pay within N days" rules consumed by the Party form and the Sales
 * Invoice form (see PaymentTermSelect) — see docs/PAYMENT_TERMS.md.
 */
export default function PaymentTermsSettingsPage() {
  const queryClient = useQueryClient();

  const [editing, setEditing] = useState<PaymentTerm | null>(null);
  const [formOpen, setFormOpen] = useState(false);
  const [deleting, setDeleting] = useState<PaymentTerm | null>(null);

  const {
    data: terms,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ["payment-terms", "list"],
    queryFn: listPaymentTerms,
  });

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<PaymentTermFormValues>({
    resolver: zodResolver(paymentTermSchema),
    defaultValues: PAYMENT_TERM_FORM_DEFAULTS,
  });

  useEffect(() => {
    if (!formOpen) return;
    reset(
      editing
        ? {
            name: editing.name,
            days: editing.days,
            description: editing.description,
            is_active: editing.is_active,
          }
        : PAYMENT_TERM_FORM_DEFAULTS,
    );
  }, [formOpen, editing, reset]);

  const invalidate = () => void queryClient.invalidateQueries({ queryKey: ["payment-terms"] });

  const openCreateDialog = () => {
    setEditing(null);
    setFormOpen(true);
  };

  const openEditDialog = (term: PaymentTerm) => {
    setEditing(term);
    setFormOpen(true);
  };

  const saveMutation = useMutation({
    mutationFn: (values: PaymentTermFormValues) =>
      editing ? updatePaymentTerm(editing.id, values) : createPaymentTerm(values),
    onSuccess: () => {
      toast.success(
        editing ? "Payment term updated successfully." : "Payment term created successfully.",
      );
      invalidate();
      setFormOpen(false);
    },
    onError: (mutationError) => toast.error(toApiError(mutationError).message),
  });

  const toggleActiveMutation = useMutation({
    mutationFn: (term: PaymentTerm) => updatePaymentTerm(term.id, { is_active: !term.is_active }),
    onSuccess: (updated) => {
      toast.success(
        updated.is_active
          ? "Payment term activated successfully."
          : "Payment term deactivated successfully.",
      );
      invalidate();
    },
    onError: (mutationError) => toast.error(toApiError(mutationError).message),
  });

  const setDefaultMutation = useMutation({
    mutationFn: (term: PaymentTerm) => setDefaultPaymentTerm(term.id),
    onSuccess: (updated) => {
      toast.success(`"${updated.name}" is now the default payment term.`);
      invalidate();
    },
    onError: (mutationError) => toast.error(toApiError(mutationError).message),
  });

  const deleteMutation = useMutation({
    mutationFn: (term: PaymentTerm) => deletePaymentTerm(term.id),
    onSuccess: () => {
      toast.success("Payment term deleted successfully.");
      invalidate();
      setDeleting(null);
    },
    onError: (mutationError) => {
      toast.error(toApiError(mutationError).message);
      setDeleting(null);
    },
  });

  if (isError) {
    return <ErrorState message={toApiError(error).message} onRetry={() => void refetch()} />;
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Payment Terms"
        description="Reusable due-date rules for parties and sales invoices — e.g. Due in 30 Days."
        action={
          <Button onClick={openCreateDialog}>
            <Plus className="size-4" />
            New Payment Term
          </Button>
        }
      />

      {isLoading ? (
        <div className="space-y-2">
          {Array.from({ length: 4 }).map((_, index) => (
            <Skeleton key={index} className="h-12 w-full" />
          ))}
        </div>
      ) : (
        <div className="overflow-hidden rounded-lg border">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Name</TableHead>
                <TableHead>Days</TableHead>
                <TableHead>Default</TableHead>
                <TableHead>Status</TableHead>
                <TableHead className="text-right">Actions</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {(terms ?? []).map((term) => (
                <TableRow key={term.id}>
                  <TableCell>
                    <div className="font-medium">{term.name}</div>
                    {term.description && (
                      <div className="text-muted-foreground text-xs">{term.description}</div>
                    )}
                  </TableCell>
                  <TableCell>{term.display_label}</TableCell>
                  <TableCell>
                    {term.is_default && <Badge variant="success">Default</Badge>}
                  </TableCell>
                  <TableCell>
                    <Badge variant={term.is_active ? "success" : "secondary"}>
                      {term.is_active ? "Active" : "Inactive"}
                    </Badge>
                  </TableCell>
                  <TableCell className="text-right">
                    <div className="flex justify-end gap-1">
                      {!term.is_default && term.is_active && (
                        <Button
                          type="button"
                          variant="ghost"
                          size="icon"
                          aria-label={`Set ${term.name} as default`}
                          disabled={setDefaultMutation.isPending}
                          onClick={() => setDefaultMutation.mutate(term)}
                        >
                          <Star className="size-4" />
                        </Button>
                      )}
                      <Button
                        type="button"
                        variant="ghost"
                        size="icon"
                        aria-label={`Edit ${term.name}`}
                        onClick={() => openEditDialog(term)}
                      >
                        <Pencil className="size-4" />
                      </Button>
                      <Button
                        type="button"
                        variant="ghost"
                        size="icon"
                        aria-label={
                          term.is_active ? `Deactivate ${term.name}` : `Activate ${term.name}`
                        }
                        disabled={toggleActiveMutation.isPending}
                        onClick={() => toggleActiveMutation.mutate(term)}
                      >
                        {term.is_active ? (
                          <PowerOff className="size-4" />
                        ) : (
                          <Power className="size-4" />
                        )}
                      </Button>
                      <Button
                        type="button"
                        variant="ghost"
                        size="icon"
                        aria-label={`Delete ${term.name}`}
                        onClick={() => setDeleting(term)}
                      >
                        <Trash2 className="size-4" />
                      </Button>
                    </div>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}

      <Dialog open={formOpen} onOpenChange={setFormOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{editing ? "Edit Payment Term" : "New Payment Term"}</DialogTitle>
            <DialogDescription>
              {editing
                ? "Existing parties and invoices already using this term keep working — only its name/days/description change."
                : "Available immediately for parties and new invoices in this company."}
            </DialogDescription>
          </DialogHeader>

          <form
            id="payment-term-form"
            onSubmit={handleSubmit((values) => saveMutation.mutate(values))}
            className="space-y-4"
          >
            <div className="space-y-2">
              <Label htmlFor="payment-term-name">Name *</Label>
              <Input
                id="payment-term-name"
                placeholder="e.g. Due in 45 Days"
                aria-invalid={Boolean(errors.name)}
                {...register("name")}
              />
              {errors.name && <p className="text-destructive text-sm">{errors.name.message}</p>}
            </div>

            <div className="space-y-2">
              <Label htmlFor="payment-term-days">Days *</Label>
              <Input
                id="payment-term-days"
                type="number"
                step="1"
                min="0"
                aria-invalid={Boolean(errors.days)}
                {...register("days", { valueAsNumber: true })}
              />
              <p className="text-muted-foreground text-xs">
                0 means due on the invoice date itself.
              </p>
              {errors.days && <p className="text-destructive text-sm">{errors.days.message}</p>}
            </div>

            <div className="space-y-2">
              <Label htmlFor="payment-term-description">Description</Label>
              <Textarea id="payment-term-description" rows={2} {...register("description")} />
            </div>
          </form>

          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => setFormOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" form="payment-term-form" disabled={isSubmitting}>
              {isSubmitting && <Loader2 className="size-4 animate-spin" />}
              {editing ? "Save Changes" : "Create"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <ConfirmDialog
        open={deleting !== null}
        onOpenChange={(open) => !open && setDeleting(null)}
        title="Delete payment term"
        description={`Are you sure you want to delete "${deleting?.name}"? This cannot be undone. If it's the default, or in use by any party or invoice, deletion will be rejected — deactivate it instead.`}
        confirmLabel="Delete"
        variant="destructive"
        isLoading={deleteMutation.isPending}
        onConfirm={() => deleting && deleteMutation.mutate(deleting)}
      />
    </div>
  );
}

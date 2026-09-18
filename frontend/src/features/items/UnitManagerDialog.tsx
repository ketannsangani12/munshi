import { useEffect, useState } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Loader2, Pencil, Power, PowerOff, Trash2, X } from "lucide-react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { toApiError } from "@/services/apiClient";
import { createUnit, deleteUnit, listUnits, updateUnit } from "@/services/unitService";
import type { Unit } from "@/types/item";

import { UNIT_FORM_DEFAULTS, unitSchema, type UnitFormValues } from "./unit-schema";

interface UnitManagerDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

/**
 * Simple list + add/edit form for managing units of measure, opened from
 * the Items page. No unit conversion — see docs/ITEMS_MODULE.md.
 */
export function UnitManagerDialog({ open, onOpenChange }: UnitManagerDialogProps) {
  const queryClient = useQueryClient();
  const [editing, setEditing] = useState<Unit | null>(null);
  const [deleting, setDeleting] = useState<Unit | null>(null);

  const { data, isLoading } = useQuery({
    queryKey: ["units", "manager"],
    queryFn: () => listUnits({ page_size: 200 }),
    enabled: open,
  });
  const units = data?.results ?? [];

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<UnitFormValues>({
    resolver: zodResolver(unitSchema),
    defaultValues: UNIT_FORM_DEFAULTS,
  });

  useEffect(() => {
    reset(
      editing
        ? { name: editing.name, short_name: editing.short_name, is_active: editing.is_active }
        : UNIT_FORM_DEFAULTS,
    );
  }, [editing, reset]);

  const invalidate = () => void queryClient.invalidateQueries({ queryKey: ["units"] });

  const saveMutation = useMutation({
    mutationFn: (values: UnitFormValues) =>
      editing ? updateUnit(editing.id, values) : createUnit(values),
    onSuccess: () => {
      toast.success(editing ? "Unit updated successfully." : "Unit created successfully.");
      invalidate();
      setEditing(null);
    },
    onError: (error) => toast.error(toApiError(error).message),
  });

  const toggleActiveMutation = useMutation({
    mutationFn: (unit: Unit) => updateUnit(unit.id, { is_active: !unit.is_active }),
    onSuccess: (updated) => {
      toast.success(
        updated.is_active ? "Unit activated successfully." : "Unit deactivated successfully.",
      );
      invalidate();
    },
    onError: (error) => toast.error(toApiError(error).message),
  });

  const deleteMutation = useMutation({
    mutationFn: (unit: Unit) => deleteUnit(unit.id),
    onSuccess: () => {
      toast.success("Unit deleted successfully.");
      invalidate();
      setDeleting(null);
    },
    onError: (error) => {
      toast.error(toApiError(error).message);
      setDeleting(null);
    },
  });

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-lg">
        <DialogHeader>
          <DialogTitle>Manage Units</DialogTitle>
          <DialogDescription>
            Units of measure used when pricing and stocking items.
          </DialogDescription>
        </DialogHeader>

        <form
          onSubmit={handleSubmit((values) => saveMutation.mutate(values))}
          className="flex items-end gap-2"
        >
          <div className="flex-1 space-y-1">
            <Label htmlFor="unit-name" className="sr-only">
              Name
            </Label>
            <Input
              id="unit-name"
              placeholder="Unit name (e.g. Piece)"
              aria-invalid={Boolean(errors.name)}
              {...register("name")}
            />
            {errors.name && <p className="text-destructive text-sm">{errors.name.message}</p>}
          </div>
          <div className="w-28 space-y-1">
            <Label htmlFor="unit-short-name" className="sr-only">
              Short name
            </Label>
            <Input
              id="unit-short-name"
              placeholder="pcs"
              aria-invalid={Boolean(errors.short_name)}
              {...register("short_name")}
            />
            {errors.short_name && (
              <p className="text-destructive text-sm">{errors.short_name.message}</p>
            )}
          </div>
          {editing && (
            <Button type="button" variant="outline" size="icon" onClick={() => setEditing(null)}>
              <X className="size-4" />
            </Button>
          )}
          <Button type="submit" disabled={isSubmitting}>
            {isSubmitting && <Loader2 className="size-4 animate-spin" />}
            {editing ? "Update" : "Add"}
          </Button>
        </form>

        <div className="max-h-80 space-y-1 overflow-y-auto">
          {isLoading && (
            <p className="text-muted-foreground py-6 text-center text-sm">Loading...</p>
          )}

          {!isLoading && units.length === 0 && (
            <p className="text-muted-foreground py-6 text-center text-sm">No units yet.</p>
          )}

          {!isLoading &&
            units.map((unit) => (
              <div
                key={unit.id}
                className="flex items-center justify-between gap-2 rounded-md border px-3 py-2"
              >
                <p className="truncate text-sm font-medium">
                  {unit.name} ({unit.short_name})
                  {!unit.is_active && (
                    <span className="text-muted-foreground ml-2 text-xs">Inactive</span>
                  )}
                </p>
                <div className="flex shrink-0 items-center gap-1">
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon"
                    aria-label={`Edit ${unit.name}`}
                    onClick={() => setEditing(unit)}
                  >
                    <Pencil className="size-4" />
                  </Button>
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon"
                    aria-label={
                      unit.is_active ? `Deactivate ${unit.name}` : `Activate ${unit.name}`
                    }
                    onClick={() => toggleActiveMutation.mutate(unit)}
                  >
                    {unit.is_active ? (
                      <PowerOff className="size-4" />
                    ) : (
                      <Power className="size-4" />
                    )}
                  </Button>
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon"
                    aria-label={`Delete ${unit.name}`}
                    onClick={() => setDeleting(unit)}
                  >
                    <Trash2 className="size-4" />
                  </Button>
                </div>
              </div>
            ))}
        </div>
      </DialogContent>

      <ConfirmDialog
        open={deleting !== null}
        onOpenChange={(isOpen) => !isOpen && setDeleting(null)}
        title="Delete unit"
        description={`Are you sure you want to delete "${deleting?.name}"? This cannot be undone.`}
        confirmLabel="Delete"
        variant="destructive"
        isLoading={deleteMutation.isPending}
        onConfirm={() => deleting && deleteMutation.mutate(deleting)}
      />
    </Dialog>
  );
}

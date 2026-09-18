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
import {
  createItemCategory,
  deleteItemCategory,
  listItemCategories,
  updateItemCategory,
} from "@/services/itemCategoryService";
import type { ItemCategory } from "@/types/item";

import { CATEGORY_FORM_DEFAULTS, categorySchema, type CategoryFormValues } from "./category-schema";

interface CategoryManagerDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

/**
 * Simple list + add/edit form for managing item categories, opened from the
 * Items page. Categories are lightweight reference data, so this stays a
 * dialog rather than a dedicated page/route.
 */
export function CategoryManagerDialog({ open, onOpenChange }: CategoryManagerDialogProps) {
  const queryClient = useQueryClient();
  const [editing, setEditing] = useState<ItemCategory | null>(null);
  const [deleting, setDeleting] = useState<ItemCategory | null>(null);

  const { data, isLoading } = useQuery({
    queryKey: ["item-categories", "manager"],
    queryFn: () => listItemCategories({ page_size: 200 }),
    enabled: open,
  });
  const categories = data?.results ?? [];

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<CategoryFormValues>({
    resolver: zodResolver(categorySchema),
    defaultValues: CATEGORY_FORM_DEFAULTS,
  });

  useEffect(() => {
    reset(
      editing
        ? { name: editing.name, description: editing.description, is_active: editing.is_active }
        : CATEGORY_FORM_DEFAULTS,
    );
  }, [editing, reset]);

  const invalidate = () => void queryClient.invalidateQueries({ queryKey: ["item-categories"] });

  const saveMutation = useMutation({
    mutationFn: (values: CategoryFormValues) =>
      editing ? updateItemCategory(editing.id, values) : createItemCategory(values),
    onSuccess: () => {
      toast.success(editing ? "Category updated successfully." : "Category created successfully.");
      invalidate();
      setEditing(null);
    },
    onError: (error) => toast.error(toApiError(error).message),
  });

  const toggleActiveMutation = useMutation({
    mutationFn: (category: ItemCategory) =>
      updateItemCategory(category.id, { is_active: !category.is_active }),
    onSuccess: (updated) => {
      toast.success(
        updated.is_active
          ? "Category activated successfully."
          : "Category deactivated successfully.",
      );
      invalidate();
    },
    onError: (error) => toast.error(toApiError(error).message),
  });

  const deleteMutation = useMutation({
    mutationFn: (category: ItemCategory) => deleteItemCategory(category.id),
    onSuccess: () => {
      toast.success("Category deleted successfully.");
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
          <DialogTitle>Manage Categories</DialogTitle>
          <DialogDescription>Group items for easier browsing and filtering.</DialogDescription>
        </DialogHeader>

        <form
          onSubmit={handleSubmit((values) => saveMutation.mutate(values))}
          className="flex items-end gap-2"
        >
          <div className="flex-1 space-y-1">
            <Label htmlFor="category-name" className="sr-only">
              Name
            </Label>
            <Input
              id="category-name"
              placeholder="Category name"
              aria-invalid={Boolean(errors.name)}
              {...register("name")}
            />
            {errors.name && <p className="text-destructive text-sm">{errors.name.message}</p>}
          </div>
          <div className="flex-1 space-y-1">
            <Label htmlFor="category-description" className="sr-only">
              Description
            </Label>
            <Input
              id="category-description"
              placeholder="Description (optional)"
              {...register("description")}
            />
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

          {!isLoading && categories.length === 0 && (
            <p className="text-muted-foreground py-6 text-center text-sm">No categories yet.</p>
          )}

          {!isLoading &&
            categories.map((category) => (
              <div
                key={category.id}
                className="flex items-center justify-between gap-2 rounded-md border px-3 py-2"
              >
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium">
                    {category.name}
                    {!category.is_active && (
                      <span className="text-muted-foreground ml-2 text-xs">Inactive</span>
                    )}
                  </p>
                  {category.description && (
                    <p className="text-muted-foreground truncate text-xs">{category.description}</p>
                  )}
                </div>
                <div className="flex shrink-0 items-center gap-1">
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon"
                    aria-label={`Edit ${category.name}`}
                    onClick={() => setEditing(category)}
                  >
                    <Pencil className="size-4" />
                  </Button>
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon"
                    aria-label={
                      category.is_active
                        ? `Deactivate ${category.name}`
                        : `Activate ${category.name}`
                    }
                    onClick={() => toggleActiveMutation.mutate(category)}
                  >
                    {category.is_active ? (
                      <PowerOff className="size-4" />
                    ) : (
                      <Power className="size-4" />
                    )}
                  </Button>
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon"
                    aria-label={`Delete ${category.name}`}
                    onClick={() => setDeleting(category)}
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
        title="Delete category"
        description={`Are you sure you want to delete "${deleting?.name}"? This cannot be undone.`}
        confirmLabel="Delete"
        variant="destructive"
        isLoading={deleteMutation.isPending}
        onConfirm={() => deleting && deleteMutation.mutate(deleting)}
      />
    </Dialog>
  );
}

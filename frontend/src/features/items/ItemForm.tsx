import { useEffect, useState } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import { Loader2 } from "lucide-react";
import { Controller, useForm } from "react-hook-form";
import { useNavigate } from "react-router";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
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

import { CategorySelect } from "./CategorySelect";
import { ITEM_FORM_DEFAULTS, itemSchema, type ItemFormValues } from "./item-schema";
import { UnitSelect } from "./UnitSelect";

interface ItemFormProps {
  defaultValues?: Partial<ItemFormValues>;
  onSubmit: (values: ItemFormValues) => Promise<void>;
  submitLabel?: string;
}

function FieldError({ message }: { message?: string }) {
  if (!message) return null;
  return <p className="text-destructive text-sm">{message}</p>;
}

/**
 * Full create/edit form for an Item. Used by both /items/new and
 * /items/{id}/edit — the caller supplies ``defaultValues`` (empty for
 * create, the existing item for edit) and an ``onSubmit`` that calls the
 * right service function.
 */
export function ItemForm({ defaultValues, onSubmit, submitLabel = "Save Item" }: ItemFormProps) {
  const navigate = useNavigate();
  const [formError, setFormError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    control,
    watch,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<ItemFormValues>({
    resolver: zodResolver(itemSchema),
    defaultValues: { ...ITEM_FORM_DEFAULTS, ...defaultValues },
  });

  const itemType = watch("item_type");
  const isService = itemType === "SERVICE";
  const trackInventory = watch("track_inventory");

  // Service items don't carry physical stock — force it to zero the moment
  // the type becomes SERVICE, mirroring the backend's own validation.
  useEffect(() => {
    if (isService) {
      setValue("opening_stock", 0);
      setValue("opening_stock_rate", 0);
      setValue("track_inventory", false);
    }
  }, [isService, setValue]);

  const handleFormSubmit = async (values: ItemFormValues) => {
    setFormError(null);
    try {
      await onSubmit({
        ...values,
        opening_stock_date: values.opening_stock_date || null,
      });
    } catch (error) {
      setFormError(toApiError(error).message);
    }
  };

  return (
    <form onSubmit={handleSubmit(handleFormSubmit)} className="space-y-6" noValidate>
      <Card>
        <CardHeader>
          <CardTitle>Basic Information</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2">
          <div className="space-y-2 sm:col-span-2">
            <Label htmlFor="name">Item Name *</Label>
            <Input id="name" aria-invalid={Boolean(errors.name)} {...register("name")} />
            <FieldError message={errors.name?.message} />
          </div>

          <div className="space-y-2">
            <Label htmlFor="item_code">Item Code</Label>
            <Input id="item_code" placeholder="e.g. CHU-001" {...register("item_code")} />
            <FieldError message={errors.item_code?.message} />
          </div>

          <div className="space-y-2">
            <Label htmlFor="item_type">Item Type *</Label>
            <Controller
              control={control}
              name="item_type"
              render={({ field }) => (
                <Select value={field.value} onValueChange={field.onChange}>
                  <SelectTrigger id="item_type">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="PRODUCT">Product</SelectItem>
                    <SelectItem value="SERVICE">Service</SelectItem>
                    <SelectItem value="MATERIAL">Material</SelectItem>
                  </SelectContent>
                </Select>
              )}
            />
          </div>

          <div className="space-y-2">
            <Label htmlFor="category">Category *</Label>
            <Controller
              control={control}
              name="category"
              render={({ field }) => (
                <CategorySelect id="category" value={field.value} onChange={field.onChange} />
              )}
            />
            <FieldError message={errors.category?.message} />
          </div>

          <div className="space-y-2">
            <Label htmlFor="unit">Unit *</Label>
            <Controller
              control={control}
              name="unit"
              render={({ field }) => (
                <UnitSelect id="unit" value={field.value} onChange={field.onChange} />
              )}
            />
            <FieldError message={errors.unit?.message} />
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Pricing</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2">
          <div className="space-y-2">
            <Label htmlFor="sale_price">Sale Price</Label>
            <Input
              id="sale_price"
              type="number"
              step="0.01"
              min="0"
              aria-invalid={Boolean(errors.sale_price)}
              {...register("sale_price", { valueAsNumber: true })}
            />
            <FieldError message={errors.sale_price?.message} />
          </div>

          <div className="space-y-2">
            <Label htmlFor="purchase_price">Purchase Price</Label>
            <Input
              id="purchase_price"
              type="number"
              step="0.01"
              min="0"
              aria-invalid={Boolean(errors.purchase_price)}
              {...register("purchase_price", { valueAsNumber: true })}
            />
            <FieldError message={errors.purchase_price?.message} />
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Tax</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2">
          <div className="space-y-2">
            <Label htmlFor="hsn_sac">HSN/SAC</Label>
            <Input id="hsn_sac" {...register("hsn_sac")} />
          </div>

          <div className="space-y-2">
            <Label htmlFor="gst_rate">GST Rate (%)</Label>
            <Input
              id="gst_rate"
              type="number"
              step="0.01"
              min="0"
              max="100"
              aria-invalid={Boolean(errors.gst_rate)}
              {...register("gst_rate", { valueAsNumber: true })}
            />
            <FieldError message={errors.gst_rate?.message} />
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Inventory</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <Controller
            control={control}
            name="track_inventory"
            render={({ field }) => (
              <div className="flex items-center gap-2">
                <Checkbox
                  id="track_inventory"
                  checked={field.value}
                  disabled={isService}
                  onCheckedChange={(checked) => field.onChange(checked === true)}
                />
                <Label htmlFor="track_inventory" className="cursor-pointer font-normal">
                  Track Inventory
                </Label>
              </div>
            )}
          />
          {isService && (
            <p className="text-muted-foreground text-xs">
              Service items don't carry physical stock.
            </p>
          )}
          <FieldError message={errors.track_inventory?.message} />

          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-2">
              <Label htmlFor="opening_stock">Opening Stock</Label>
              <Input
                id="opening_stock"
                type="number"
                step="0.001"
                min="0"
                disabled={isService}
                aria-invalid={Boolean(errors.opening_stock)}
                {...register("opening_stock", { valueAsNumber: true })}
              />
              <FieldError message={errors.opening_stock?.message} />
            </div>

            <div className="space-y-2">
              <Label htmlFor="opening_stock_rate">Opening Stock Rate</Label>
              <Input
                id="opening_stock_rate"
                type="number"
                step="0.01"
                min="0"
                disabled={isService}
                aria-invalid={Boolean(errors.opening_stock_rate)}
                {...register("opening_stock_rate", { valueAsNumber: true })}
              />
              <FieldError message={errors.opening_stock_rate?.message} />
            </div>

            {trackInventory && (
              <>
                <div className="space-y-2">
                  <Label htmlFor="opening_stock_date">Opening Stock Date</Label>
                  <Input
                    id="opening_stock_date"
                    type="date"
                    {...register("opening_stock_date")}
                  />
                  <FieldError message={errors.opening_stock_date?.message} />
                </div>

                <div className="space-y-2">
                  <Label htmlFor="minimum_stock_level">Minimum Stock Level</Label>
                  <Input
                    id="minimum_stock_level"
                    type="number"
                    step="0.001"
                    min="0"
                    aria-invalid={Boolean(errors.minimum_stock_level)}
                    {...register("minimum_stock_level", { valueAsNumber: true })}
                  />
                  <FieldError message={errors.minimum_stock_level?.message} />
                </div>
              </>
            )}
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Additional</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor="description">Description</Label>
            <Textarea id="description" rows={3} {...register("description")} />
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

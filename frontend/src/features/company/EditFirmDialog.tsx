import { useState, type ReactNode } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Loader2, Plus, Trash2 } from "lucide-react";
import { Controller, useFieldArray, useForm } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";

import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";
import { INDIAN_STATES_AND_UTS } from "@/lib/geography";
import { cn } from "@/lib/utils";
import { toApiError } from "@/services/apiClient";
import { updateCompanyProfile } from "@/services/companyService";
import {
  BUSINESS_TYPE_LABELS,
  type CompanyImageChanges,
  type CompanyProfile,
} from "@/types/company";

import { ImagePicker } from "./ImagePicker";

const GSTIN_RE = /^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}$/;
const NONE = "__none__";
const PHONE_MAX = 20;
const DESCRIPTION_MAX = 160;
const MAX_ADDITIONAL = 10;

const firmSchema = z.object({
  name: z.string().trim().min(1, "Business name is required.").max(255),
  gstin: z
    .string()
    .trim()
    .transform((value) => value.toUpperCase())
    .refine((value) => value === "" || GSTIN_RE.test(value), "Enter a valid 15-character GSTIN."),
  phone: z
    .string()
    .trim()
    .max(PHONE_MAX)
    .refine(
      (value) => value === "" || /^[0-9+\-\s()]{6,20}$/.test(value),
      "Enter a valid phone number.",
    ),
  email: z
    .string()
    .trim()
    .refine(
      (value) => value === "" || z.email().safeParse(value).success,
      "Enter a valid email address.",
    ),
  address: z.string(),
  pincode: z
    .string()
    .trim()
    .refine(
      (value) => value === "" || /^[1-9][0-9]{5}$/.test(value),
      "Enter a valid 6-digit pincode.",
    ),
  state: z.string(),
  business_type: z.string(),
  business_category: z.string().trim().max(100),
  description: z.string().trim().max(DESCRIPTION_MAX),
  additional_fields: z
    .array(
      z.object({
        label: z.string().trim().min(1, "Give this field a name.").max(40),
        value: z.string().trim().max(100),
        show_on_invoice: z.boolean(),
      }),
    )
    .max(MAX_ADDITIONAL)
    .refine(
      (fields) => new Set(fields.map((f) => f.label.trim().toLowerCase())).size === fields.length,
      "Each field needs a different name.",
    ),
});

type FirmValues = z.input<typeof firmSchema>;

/** An outlined field with its label sitting on the border, as on the printed forms. */
function OutlinedField({
  label,
  htmlFor,
  required,
  error,
  counter,
  children,
}: {
  label: string;
  htmlFor: string;
  required?: boolean;
  error?: string;
  counter?: string;
  children: ReactNode;
}) {
  return (
    <div className="space-y-1">
      <div className="relative">
        <label
          htmlFor={htmlFor}
          className={cn(
            "bg-background absolute -top-2 left-3 z-10 px-1 text-xs",
            error ? "text-destructive" : "text-muted-foreground",
          )}
        >
          {label}
          {required && " *"}
        </label>
        {children}
      </div>
      {(error || counter) && (
        <div className="flex justify-between gap-2 text-xs">
          <span className="text-destructive">{error}</span>
          {counter && <span className="text-muted-foreground tabular-nums">{counter}</span>}
        </div>
      )}
    </div>
  );
}

interface EditFirmDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  profile: CompanyProfile;
}

export function EditFirmDialog({ open, onOpenChange, profile }: EditFirmDialogProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[92svh] overflow-y-auto sm:max-w-3xl">
        {/* Remounted on every open, so it always starts from the saved profile. */}
        {open && <EditFirmForm profile={profile} onDone={() => onOpenChange(false)} />}
      </DialogContent>
    </Dialog>
  );
}

function EditFirmForm({ profile, onDone }: { profile: CompanyProfile; onDone: () => void }) {
  const queryClient = useQueryClient();
  const [images, setImages] = useState<CompanyImageChanges>({});
  const [formError, setFormError] = useState<string | null>(null);

  const {
    register,
    control,
    handleSubmit,
    watch,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<FirmValues>({
    resolver: zodResolver(firmSchema),
    defaultValues: {
      name: profile.name,
      gstin: profile.gstin,
      phone: profile.phone,
      email: profile.email,
      address: profile.address,
      pincode: profile.pincode,
      state: profile.state,
      business_type: profile.business_type,
      business_category: profile.business_category,
      description: profile.description,
      additional_fields: profile.additional_fields,
    },
  });
  const extra = useFieldArray({ control, name: "additional_fields" });

  const gstin = (watch("gstin") ?? "").trim().toUpperCase();
  const phone = watch("phone") ?? "";
  const description = watch("description") ?? "";

  const save = useMutation({
    mutationFn: (values: FirmValues) => {
      const parsed = firmSchema.parse(values);
      return updateCompanyProfile(
        { ...parsed, business_type: parsed.business_type as CompanyProfile["business_type"] },
        images,
      );
    },
    onSuccess: (saved) => {
      queryClient.setQueryData(["company-profile"], saved);
      // Printed invoices read the letterhead from the invoice detail.
      void queryClient.invalidateQueries({ queryKey: ["sales-invoices"] });
      toast.success("Firm details saved.");
      onDone();
    },
    onError: (error) => {
      const apiError = toApiError(error);
      let mapped = false;
      for (const [field, messages] of Object.entries(apiError.details ?? {})) {
        if (field in firmSchema.shape) {
          setError(field as keyof FirmValues, { message: messages.join(" ") });
          mapped = true;
        }
      }
      setFormError(mapped ? null : apiError.message);
    },
  });

  return (
    <form
      onSubmit={handleSubmit((values) => save.mutateAsync(values).catch(() => undefined))}
      noValidate
    >
      <DialogHeader>
        <DialogTitle className="text-xl">Edit Firm</DialogTitle>
      </DialogHeader>

      <div className="mt-6 grid gap-6 sm:grid-cols-[1fr_1.4fr] sm:items-center">
        <div className="flex justify-center">
          <ImagePicker
            label="Logo"
            currentUrl={profile.logo_url}
            value={images.logo}
            onChange={(logo) => setImages((current) => ({ ...current, logo }))}
            className="size-44"
            hint="PNG, JPG or WEBP · up to 2 MB"
          />
        </div>

        <div className="space-y-5">
          <OutlinedField
            label="Business Name"
            htmlFor="firm_name"
            required
            error={errors.name?.message}
          >
            <Input
              id="firm_name"
              className="h-12"
              autoFocus
              {...register("name")}
              aria-invalid={Boolean(errors.name)}
            />
          </OutlinedField>

          <OutlinedField label="GSTIN" htmlFor="firm_gstin" error={errors.gstin?.message}>
            <Input
              id="firm_gstin"
              className="h-12 pr-11 uppercase"
              maxLength={15}
              placeholder="e.g. 24ABCDE1234F1Z5"
              {...register("gstin")}
              aria-invalid={Boolean(errors.gstin)}
            />
            {GSTIN_RE.test(gstin) && (
              <CheckCircle2
                className="text-success absolute top-1/2 right-3 size-5 -translate-y-1/2"
                aria-label="Valid GSTIN format"
              />
            )}
          </OutlinedField>

          <OutlinedField
            label="Phone No."
            htmlFor="firm_phone"
            error={errors.phone?.message}
            counter={`${phone.length}/${PHONE_MAX}`}
          >
            <Input
              id="firm_phone"
              className="h-12"
              inputMode="tel"
              maxLength={PHONE_MAX}
              {...register("phone")}
              aria-invalid={Boolean(errors.phone)}
            />
          </OutlinedField>

          <OutlinedField label="Email ID" htmlFor="firm_email" error={errors.email?.message}>
            <Input
              id="firm_email"
              type="email"
              className="h-12"
              {...register("email")}
              aria-invalid={Boolean(errors.email)}
            />
          </OutlinedField>
        </div>
      </div>

      <Tabs defaultValue="details" className="mt-6">
        <TabsList className="w-full justify-start">
          <TabsTrigger value="details">Business Details</TabsTrigger>
          <TabsTrigger value="additional">Additional Fields</TabsTrigger>
        </TabsList>

        <TabsContent value="details" className="mt-6">
          <div className="grid gap-x-6 gap-y-5 sm:grid-cols-2">
            <div className="space-y-5">
              <OutlinedField label="Business Address" htmlFor="firm_address">
                <Textarea id="firm_address" rows={4} {...register("address")} />
              </OutlinedField>

              <OutlinedField label="Pincode" htmlFor="firm_pincode" error={errors.pincode?.message}>
                <Input
                  id="firm_pincode"
                  className="h-12"
                  inputMode="numeric"
                  maxLength={6}
                  {...register("pincode")}
                  aria-invalid={Boolean(errors.pincode)}
                />
              </OutlinedField>

              <OutlinedField label="State" htmlFor="firm_state">
                <Controller
                  control={control}
                  name="state"
                  render={({ field }) => (
                    <Select
                      value={field.value || NONE}
                      onValueChange={(value) => field.onChange(value === NONE ? "" : value)}
                    >
                      <SelectTrigger id="firm_state" className="h-12">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value={NONE}>Select state</SelectItem>
                        {INDIAN_STATES_AND_UTS.map((state) => (
                          <SelectItem key={state} value={state}>
                            {state}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  )}
                />
              </OutlinedField>

              <OutlinedField
                label="Business Description"
                htmlFor="firm_description"
                error={errors.description?.message}
                counter={`${description.length}/${DESCRIPTION_MAX}`}
              >
                <Input
                  id="firm_description"
                  className="h-12"
                  maxLength={DESCRIPTION_MAX}
                  {...register("description")}
                />
              </OutlinedField>
            </div>

            <div className="space-y-5">
              <OutlinedField label="Business Type" htmlFor="firm_type">
                <Controller
                  control={control}
                  name="business_type"
                  render={({ field }) => (
                    <Select
                      value={field.value || NONE}
                      onValueChange={(value) => field.onChange(value === NONE ? "" : value)}
                    >
                      <SelectTrigger id="firm_type" className="h-12">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value={NONE}>Select business type</SelectItem>
                        {Object.entries(BUSINESS_TYPE_LABELS).map(([value, label]) => (
                          <SelectItem key={value} value={value}>
                            {label}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  )}
                />
              </OutlinedField>

              <OutlinedField label="Business Category" htmlFor="firm_category">
                <Input
                  id="firm_category"
                  className="h-12"
                  placeholder="e.g. Embroidery"
                  maxLength={100}
                  {...register("business_category")}
                />
              </OutlinedField>

              <div className="space-y-1">
                <p className="text-muted-foreground text-xs">Signature (printed on invoices)</p>
                <ImagePicker
                  label="Signature"
                  currentUrl={profile.signature_url}
                  value={images.signature}
                  onChange={(signature) => setImages((current) => ({ ...current, signature }))}
                  className="h-40 w-full"
                  hint="A clear photo or scan · up to 2 MB"
                />
              </div>
            </div>
          </div>
        </TabsContent>

        <TabsContent value="additional" className="mt-6 space-y-4">
          <p className="text-muted-foreground text-sm">
            Add your own details, such as PAN, MSME/Udyam No. or bank details. Ticked fields are
            printed on invoices.
          </p>
          {extra.fields.map((field, index) => (
            <div
              key={field.id}
              className="grid items-start gap-3 sm:grid-cols-[1fr_1.4fr_auto_auto]"
            >
              <OutlinedField
                label="Field Name"
                htmlFor={`extra_label_${index}`}
                error={errors.additional_fields?.[index]?.label?.message}
              >
                <Input
                  id={`extra_label_${index}`}
                  className="h-11"
                  maxLength={40}
                  {...register(`additional_fields.${index}.label`)}
                />
              </OutlinedField>
              <OutlinedField label="Value" htmlFor={`extra_value_${index}`}>
                <Input
                  id={`extra_value_${index}`}
                  className="h-11"
                  maxLength={100}
                  {...register(`additional_fields.${index}.value`)}
                />
              </OutlinedField>
              <Controller
                control={control}
                name={`additional_fields.${index}.show_on_invoice`}
                render={({ field: checkbox }) => (
                  <label className="flex h-11 items-center gap-2 text-sm whitespace-nowrap">
                    <Checkbox
                      checked={checkbox.value}
                      onCheckedChange={(checked) => checkbox.onChange(checked === true)}
                    />
                    Show on invoice
                  </label>
                )}
              />
              <Button
                type="button"
                variant="ghost"
                size="icon"
                className="size-11"
                aria-label="Remove field"
                onClick={() => extra.remove(index)}
              >
                <Trash2 className="size-4" />
              </Button>
            </div>
          ))}
          {errors.additional_fields?.root?.message && (
            <p className="text-destructive text-sm">{errors.additional_fields.root.message}</p>
          )}
          {errors.additional_fields?.message && (
            <p className="text-destructive text-sm">{errors.additional_fields.message}</p>
          )}
          {extra.fields.length < MAX_ADDITIONAL && (
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => extra.append({ label: "", value: "", show_on_invoice: true })}
            >
              <Plus className="size-4" />
              Add field
            </Button>
          )}
        </TabsContent>
      </Tabs>

      {formError && (
        <p role="alert" className="bg-destructive/10 text-destructive mt-4 rounded-md p-3 text-sm">
          {formError}
        </p>
      )}

      <DialogFooter className="mt-6">
        <Button type="button" variant="outline" onClick={onDone} disabled={isSubmitting}>
          Cancel
        </Button>
        <Button type="submit" disabled={isSubmitting} className="min-w-28">
          {isSubmitting && <Loader2 className="size-4 animate-spin" />}
          Save
        </Button>
      </DialogFooter>
    </form>
  );
}

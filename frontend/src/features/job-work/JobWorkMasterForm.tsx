import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQueryClient, type QueryKey } from "@tanstack/react-query";
import { Loader2 } from "lucide-react";
import { useState } from "react";
import { Controller, useForm } from "react-hook-form";
import { Link, useNavigate } from "react-router";
import { toast } from "sonner";
import { z } from "zod";

import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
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

import { JobWorkStatusDialog } from "./JobWorkStatus";

interface JobWorkFormValues {
  primary: string;
  secondary: string;
  is_active: boolean;
  notes: string;
}

interface TextField {
  name: string;
  label: string;
  validation: z.ZodString;
  type?: "text" | "tel";
  placeholder?: string;
}

interface JobWorkMasterFormProps<RecordType extends { id: number }> {
  entity: "machine" | "karigar";
  route: string;
  fields: { primary: TextField; secondary: TextField };
  record?: JobWorkFormValues & { id: number };
  keys: { all: QueryKey; detail: (id: number) => QueryKey };
  saveRecord: (values: JobWorkFormValues) => Promise<RecordType>;
}

function FieldError({ id, message }: { id: string; message?: string }) {
  return (
    message && (
      <p id={id} className="text-destructive text-sm" role="alert">
        {message}
      </p>
    )
  );
}

export function JobWorkMasterForm<RecordType extends { id: number }>({
  entity,
  route,
  fields,
  record,
  keys,
  saveRecord,
}: JobWorkMasterFormProps<RecordType>) {
  const title = entity === "machine" ? "Machine" : "Karigar";
  const schema = z.object({
    primary: fields.primary.validation,
    secondary: fields.secondary.validation,
    is_active: z.boolean(),
    notes: z.string().trim(),
  });
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [pendingValues, setPendingValues] = useState<JobWorkFormValues | null>(null);

  const {
    register,
    control,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<JobWorkFormValues>({
    resolver: zodResolver(schema),
    defaultValues: {
      primary: record?.primary ?? "",
      secondary: record?.secondary ?? "",
      is_active: record?.is_active ?? true,
      notes: record?.notes ?? "",
    },
  });

  const saveMutation = useMutation({
    mutationFn: saveRecord,
    onSuccess: (saved) => {
      queryClient.setQueryData(keys.detail(saved.id), saved);
      void queryClient.invalidateQueries({ queryKey: keys.all });
      toast.success(record ? `${title} updated.` : `${title} added.`);
      navigate(record ? `${route}/${saved.id}` : route);
    },
  });

  const save = async (values: JobWorkFormValues) => {
    try {
      await saveMutation.mutateAsync(values);
    } catch (error) {
      const apiError = toApiError(error);
      const apiFieldNames = {
        primary: fields.primary.name,
        secondary: fields.secondary.name,
        is_active: "is_active",
        notes: "notes",
      } as const;
      const invalidFields = (Object.keys(apiFieldNames) as (keyof JobWorkFormValues)[]).filter(
        (field) => apiError.details?.[apiFieldNames[field]]?.length,
      );
      for (const field of invalidFields) {
        setError(field, {
          type: "server",
          message: apiError.details?.[apiFieldNames[field]].join(" "),
        });
      }
      const nonFieldErrors = apiError.details?.non_field_errors;
      if (nonFieldErrors?.length || invalidFields.length === 0) {
        setError("root.server", {
          type: "server",
          message: nonFieldErrors?.join(" ") || apiError.message,
        });
      }
    } finally {
      setPendingValues(null);
    }
  };

  const onSubmit = async (values: JobWorkFormValues) => {
    if (record && values.is_active !== record.is_active) {
      setPendingValues(values);
      return;
    }
    await save(values);
  };

  const busy = isSubmitting || saveMutation.isPending;

  return (
    <>
      <form className="space-y-4" onSubmit={handleSubmit(onSubmit)} noValidate>
        <Card>
          <CardContent className="grid gap-4 sm:grid-cols-2">
            {(["primary", "secondary"] as const).map((key) => {
              const field = fields[key];
              const errorId = `${field.name}_error`;
              return (
                <div key={key} className="min-w-0 space-y-2">
                  <Label htmlFor={field.name}>{field.label}</Label>
                  <Input
                    id={field.name}
                    type={field.type ?? "text"}
                    placeholder={field.placeholder}
                    autoComplete={field.type === "tel" ? "tel" : undefined}
                    required={key === "primary"}
                    aria-invalid={Boolean(errors[key])}
                    aria-describedby={errors[key] ? errorId : undefined}
                    {...register(key)}
                  />
                  <FieldError id={errorId} message={errors[key]?.message} />
                </div>
              );
            })}
            <div className="space-y-2">
              <Label htmlFor="is_active">Status</Label>
              <Controller
                name="is_active"
                control={control}
                render={({ field }) => (
                  <Select
                    value={field.value ? "active" : "inactive"}
                    onValueChange={(value) => field.onChange(value === "active")}
                  >
                    <SelectTrigger
                      id="is_active"
                      ref={field.ref}
                      onBlur={field.onBlur}
                      aria-invalid={Boolean(errors.is_active)}
                      aria-describedby={errors.is_active ? "is_active_error" : undefined}
                      className="w-full"
                    >
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="active">Active</SelectItem>
                      <SelectItem value="inactive">Inactive</SelectItem>
                    </SelectContent>
                  </Select>
                )}
              />
              <FieldError id="is_active_error" message={errors.is_active?.message} />
            </div>
            <div className="space-y-2 sm:col-span-2">
              <Label htmlFor="notes">Notes</Label>
              <Textarea
                id="notes"
                aria-invalid={Boolean(errors.notes)}
                aria-describedby={errors.notes ? "notes_error" : undefined}
                {...register("notes")}
              />
              <FieldError id="notes_error" message={errors.notes?.message} />
            </div>
          </CardContent>
        </Card>

        <FieldError id={`${entity}_form_error`} message={errors.root?.server?.message} />

        <div className="flex flex-wrap justify-end gap-2">
          <Button asChild variant="outline">
            <Link to={record ? `${route}/${record.id}` : route}>Cancel</Link>
          </Button>
          <Button type="submit" disabled={busy}>
            {busy && <Loader2 className="size-4 animate-spin" />}
            Save
          </Button>
        </div>
      </form>

      <JobWorkStatusDialog
        entity={entity}
        recordName={record ? `${title} ${record.primary}` : ""}
        nextActive={pendingValues?.is_active ?? null}
        isSaving={saveMutation.isPending}
        onCancel={() => setPendingValues(null)}
        onConfirm={() => {
          if (pendingValues) void save(pendingValues);
        }}
      />
    </>
  );
}

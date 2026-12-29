import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Loader2 } from "lucide-react";
import { useRef, useState, type FormEvent } from "react";
import { Controller, useForm } from "react-hook-form";
import { useNavigate } from "react-router";
import { toast } from "sonner";
import { z } from "zod";

import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { DatePicker } from "@/components/ui/date-picker";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { UnitSelect } from "@/features/items/UnitSelect";
import { PartySelect } from "@/features/parties/PartySelect";
import { toApiError } from "@/services/apiClient";
import {
  createJobWorkEntry,
  createMachineJobWorkEntry,
  entryKeys,
  updateJobWorkEntry,
} from "@/services/jobWorkEntryService";
import { karigarKeys } from "@/services/karigarService";
import { machineKeys } from "@/services/machineService";
import type { JobWorkEntry, JobWorkEntryPayload } from "@/types/jobWorkEntry";
import type { Machine } from "@/types/machine";

import { AssignmentPicker } from "./AssignmentPicker";
import { entrySchema, jobWorkToday } from "./entry-schema";
import { entriesRoute } from "./useJobWorkEntry";
import { useKarigarOptions } from "./useKarigars";

type EntryFormValues = JobWorkEntryPayload & { karigar: number };

export function JobWorkEntryForm({
  entry,
  defaultUnit = 0,
  notesOnly = false,
  machine,
  onClose,
  onSubmittingChange,
}: {
  entry?: JobWorkEntry;
  defaultUnit?: number;
  notesOnly?: boolean;
  machine?: Pick<Machine, "id">;
  onClose?: () => void;
  onSubmittingChange?: (submitting: boolean) => void;
}) {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [partyLabel, setPartyLabel] = useState(entry?.party_name);
  const [activeSubmit, setActiveSubmit] = useState<"save" | "another">("save");
  const saving = useRef(false);
  const karigars = useKarigarOptions(Boolean(machine));
  const schema = entrySchema.extend({
    karigar: machine ? z.number().int().positive("Select a karigar.") : z.number(),
  });
  const {
    register,
    control,
    handleSubmit,
    reset,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<EntryFormValues>({
    resolver: zodResolver(schema),
    defaultValues: {
      party: entry?.party ?? 0,
      challan_number: entry?.challan_number ?? "",
      received_date: entry?.received_date ?? jobWorkToday(),
      design_number: entry?.design_number ?? "",
      quantity: entry?.quantity ?? "",
      unit: entry?.unit ?? defaultUnit,
      notes: entry?.notes ?? "",
      karigar: 0,
    },
  });

  const mutation = useMutation({
    mutationFn: ({ karigar, ...values }: EntryFormValues) => {
      if (machine) return createMachineJobWorkEntry(machine.id, { ...values, karigar });
      return entry
        ? updateJobWorkEntry(entry.id, notesOnly ? { notes: values.notes } : values)
        : createJobWorkEntry(values);
    },
  });

  const save = async (values: EntryFormValues, addAnother: boolean) => {
    try {
      const saved = await mutation.mutateAsync(values);
      queryClient.setQueryData(entryKeys.detail(saved.id), saved);
      void queryClient.invalidateQueries({ queryKey: entryKeys.all });
      if (machine) {
        void queryClient.invalidateQueries({ queryKey: machineKeys.all });
        void queryClient.invalidateQueries({ queryKey: karigarKeys.all });
        toast.success("Job work entry added. Production started.");
      } else {
        toast.success(entry ? "Job work entry updated." : "Job work entry added.");
      }
      if (addAnother) {
        reset({ ...values, design_number: "", quantity: "", notes: "" });
      } else if (onClose) {
        onClose();
      } else {
        navigate(`${entriesRoute}/${saved.id}`);
      }
    } catch (error) {
      const apiError = toApiError(error);
      const fields = Object.keys(schema.shape) as (keyof EntryFormValues)[];
      let hasFieldErrors = false;
      for (const field of fields) {
        const messages = apiError.details?.[field];
        if (messages?.length) {
          setError(field, { type: "server", message: messages.join(" ") });
          hasFieldErrors = true;
        }
      }
      const nonFieldErrors = apiError.details?.machine || apiError.details?.non_field_errors;
      if (!hasFieldErrors || nonFieldErrors?.length) {
        setError("root.server", { message: nonFieldErrors?.join(" ") || apiError.message });
      }
    }
  };

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (saving.current) return;
    saving.current = true;
    onSubmittingChange?.(true);
    const submitter = (event.nativeEvent as SubmitEvent).submitter;
    const addAnother =
      !machine && !entry && submitter instanceof HTMLButtonElement && submitter.value === "another";
    setActiveSubmit(addAnother ? "another" : "save");
    try {
      await handleSubmit((values) => save(values, addAnother))(event);
    } finally {
      saving.current = false;
      onSubmittingChange?.(false);
    }
  };

  const invalid = (field: keyof EntryFormValues) => ({
    "aria-invalid": Boolean(errors[field]),
    "aria-describedby": errors[field] ? `${field}_error` : undefined,
  });
  const fieldError = (field: keyof EntryFormValues) =>
    errors[field]?.message && (
      <p id={`${field}_error`} role="alert" className="text-destructive text-sm">
        {errors[field].message}
      </p>
    );

  return (
    <form onSubmit={submit} noValidate className="space-y-4">
      <Card>
        <CardContent className="grid gap-4 sm:grid-cols-2">
          {!notesOnly && (
            <>
              <div className="space-y-2 sm:col-span-2">
                <Label htmlFor="party">Party (required)</Label>
                <Controller
                  control={control}
                  name="party"
                  render={({ field }) => (
                    <PartySelect
                      id="party"
                      value={field.value || null}
                      valueLabel={partyLabel}
                      onChange={(id, party) => {
                        field.onChange(id ?? 0);
                        setPartyLabel(party?.name);
                      }}
                      {...invalid("party")}
                    />
                  )}
                />
                {fieldError("party")}
              </div>
              <div className="space-y-2">
                <Label htmlFor="challan_number">Challan Number (required)</Label>
                <Input
                  id="challan_number"
                  type="text"
                  placeholder="e.g. 00125"
                  required
                  {...register("challan_number")}
                  {...invalid("challan_number")}
                />
                {fieldError("challan_number")}
              </div>
              <div className="space-y-2">
                <Label htmlFor="received_date">Received Date (required)</Label>
                <Controller
                  control={control}
                  name="received_date"
                  render={({ field }) => (
                    <DatePicker
                      id="received_date"
                      value={field.value}
                      onChange={field.onChange}
                      {...invalid("received_date")}
                    />
                  )}
                />
                {fieldError("received_date")}
              </div>
              <div className="space-y-2 sm:col-span-2">
                <Label htmlFor="design_number">Design Number (required)</Label>
                <Input
                  id="design_number"
                  type="text"
                  required
                  {...register("design_number")}
                  {...invalid("design_number")}
                />
                {fieldError("design_number")}
              </div>
              <div className="space-y-2">
                <Label htmlFor="quantity">Quantity (required)</Label>
                <Input
                  id="quantity"
                  type="number"
                  inputMode="decimal"
                  min="0.001"
                  step="0.001"
                  required
                  {...register("quantity")}
                  {...invalid("quantity")}
                />
                {fieldError("quantity")}
              </div>
              <div className="space-y-2 [&_button]:w-full">
                <Label htmlFor="unit">Unit (required)</Label>
                <Controller
                  control={control}
                  name="unit"
                  render={({ field }) => (
                    <UnitSelect
                      id="unit"
                      value={field.value}
                      valueLabel={field.value === entry?.unit ? entry.unit_name : undefined}
                      onChange={field.onChange}
                      {...invalid("unit")}
                    />
                  )}
                />
                {fieldError("unit")}
              </div>
            </>
          )}
          {machine && (
            <div className="min-w-0 space-y-2 sm:col-span-2">
              <Label htmlFor="karigar">Karigar (required)</Label>
              <Controller
                control={control}
                name="karigar"
                render={({ field }) => (
                  <AssignmentPicker
                    id="karigar"
                    label="karigar"
                    value={field.value}
                    onChange={field.onChange}
                    options={karigars.data ?? []}
                    loading={karigars.isPending}
                    error={karigars.isError}
                    invalid={Boolean(errors.karigar)}
                  />
                )}
              />
              {fieldError("karigar")}
            </div>
          )}
          <div className="space-y-2 sm:col-span-2">
            <Label htmlFor="notes">Notes</Label>
            <Textarea id="notes" {...register("notes")} {...invalid("notes")} />
            {fieldError("notes")}
          </div>
        </CardContent>
      </Card>

      {errors.root?.server?.message && (
        <p role="alert" className="text-destructive text-sm">
          {errors.root.server.message}
        </p>
      )}

      <div className="flex flex-wrap justify-end gap-2">
        <Button
          type="button"
          variant="outline"
          disabled={isSubmitting}
          onClick={
            onClose ?? (() => navigate(entry ? `${entriesRoute}/${entry.id}` : entriesRoute))
          }
        >
          Cancel
        </Button>
        <Button type="submit" value="save" disabled={isSubmitting}>
          {isSubmitting && activeSubmit === "save" && <Loader2 className="size-4 animate-spin" />}
          {machine ? "Save & Start Production" : "Save"}
        </Button>
        {!machine && !entry && (
          <Button type="submit" value="another" variant="outline" disabled={isSubmitting}>
            {isSubmitting && activeSubmit === "another" && (
              <Loader2 className="size-4 animate-spin" />
            )}
            Save &amp; Add Another
          </Button>
        )}
      </div>
    </form>
  );
}

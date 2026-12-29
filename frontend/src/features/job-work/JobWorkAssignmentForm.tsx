import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Loader2 } from "lucide-react";
import { useRef, type FormEvent } from "react";
import { Controller, useForm } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";

import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { DatePicker } from "@/components/ui/date-picker";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { formatReportValue } from "@/features/reports/report-format";
import { formatDate } from "@/lib/utils";
import { toApiError } from "@/services/apiClient";
import { createAssignment, updateAssignment } from "@/services/jobWorkAssignmentService";
import { listAvailableMachineOptions, machineKeys } from "@/services/machineService";
import type { JobWorkAssignment, JobWorkAssignmentPayload } from "@/types/jobWorkAssignment";
import type { JobWorkEntry } from "@/types/jobWorkEntry";

import { AssignmentPicker } from "./AssignmentPicker";
import { invalidateAssignmentQueries } from "./assignment-queries";
import { quantityFromThousandths, quantityInThousandths } from "./assignment-rules";
import { jobWorkQuantitySchema, jobWorkToday } from "./entry-schema";
import { useKarigarOptions } from "./useKarigars";

export function JobWorkAssignmentForm({
  entry,
  assignment,
  onClose,
  onSubmittingChange,
}: {
  entry: JobWorkEntry;
  assignment?: JobWorkAssignment;
  onClose: () => void;
  onSubmittingChange?: (submitting: boolean) => void;
}) {
  const client = useQueryClient();
  const submitting = useRef(false);
  const machines = useQuery({
    queryKey: machineKeys.options(),
    queryFn: listAvailableMachineOptions,
  });
  const karigars = useKarigarOptions();
  const available =
    quantityInThousandths(entry.unassigned_quantity) +
    quantityInThousandths(assignment?.assigned_quantity ?? "");
  const schema = z.object({
    machine: z.number().int().positive("Select a machine."),
    karigar: z.number().int().positive("Select a karigar."),
    assigned_quantity: jobWorkQuantitySchema.refine(
      (value) => quantityInThousandths(value) <= available,
      `Enter at most ${formatReportValue("quantity", quantityFromThousandths(available))} ${entry.unit_name}.`,
    ),
    assignment_date: z
      .string()
      .date("Select an assignment date.")
      .refine((value) => value >= entry.received_date, "Assignment date cannot be before receipt.")
      .refine((value) => value <= jobWorkToday(), "Assignment date cannot be in the future."),
    notes: z.string().trim(),
  });
  const {
    control,
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<JobWorkAssignmentPayload>({
    resolver: zodResolver(schema),
    defaultValues: {
      machine: assignment?.machine ?? 0,
      karigar: assignment?.karigar ?? 0,
      assigned_quantity: assignment?.assigned_quantity ?? entry.unassigned_quantity,
      assignment_date: assignment?.assignment_date ?? jobWorkToday(),
      notes: assignment?.notes ?? "",
    },
  });
  const mutation = useMutation({
    mutationFn: (values: JobWorkAssignmentPayload) =>
      assignment ? updateAssignment(assignment.id, values) : createAssignment(entry.id, values),
  });

  async function save(values: JobWorkAssignmentPayload) {
    try {
      const saved = await mutation.mutateAsync(values);
      invalidateAssignmentQueries(client, saved);
    } catch (error) {
      const apiError = toApiError(error);
      if (apiError.details?.machine?.length) void machines.refetch();
      const fields = Object.keys(schema.shape) as (keyof JobWorkAssignmentPayload)[];
      let hasFields = false;
      for (const field of fields) {
        const messages = apiError.details?.[field];
        if (messages?.length) {
          setError(field, { type: "server", message: messages.join(" ") });
          hasFields = true;
        }
      }
      if (!hasFields || apiError.details?.non_field_errors?.length) {
        setError("root.server", {
          message: apiError.details?.non_field_errors?.join(" ") || apiError.message,
        });
      }
      return;
    }
    toast.success(assignment ? "Assignment updated." : "Assignment saved. Production started.");
    onClose();
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting.current) return;
    submitting.current = true;
    onSubmittingChange?.(true);
    try {
      await handleSubmit(save)(event);
    } finally {
      submitting.current = false;
      onSubmittingChange?.(false);
    }
  }

  const machineOptions =
    machines.data?.map(({ id, machine_number, machine_name }) => ({
      id,
      label: machine_name ? `${machine_number} — ${machine_name}` : machine_number,
    })) ?? [];
  if (assignment && !machineOptions.some((option) => option.id === assignment.machine)) {
    machineOptions.push({ id: assignment.machine, label: assignment.machine_number });
  }
  const noAvailableMachines = machines.isSuccess && machineOptions.length === 0;
  const karigarOptions = karigars.data ?? [];
  const fieldError = (field: keyof JobWorkAssignmentPayload) =>
    errors[field]?.message && (
      <p id={`${field}_error`} role="alert" className="text-destructive text-sm">
        {errors[field].message}
      </p>
    );
  const accessibility = (field: keyof JobWorkAssignmentPayload) => ({
    "aria-invalid": Boolean(errors[field]),
    "aria-describedby": errors[field] ? `${field}_error` : undefined,
  });

  return (
    <form noValidate onSubmit={submit} className="space-y-4">
      <Card>
        <CardContent>
          <dl className="[&_dt]:text-muted-foreground grid gap-3 text-sm sm:grid-cols-2">
            {[
              ["Party", entry.party_name],
              ["Challan Number", entry.challan_number],
              ["Design Number", entry.design_number],
              ["Received Date", formatDate(entry.received_date)],
              ["Received Quantity", formatReportValue("quantity", entry.received_quantity)],
            ].map(([label, value]) => (
              <div key={label} className="min-w-0 break-words">
                <dt>{label}</dt>
                <dd>{value}</dd>
              </div>
            ))}
          </dl>
        </CardContent>
      </Card>
      <Card>
        <CardContent className="grid gap-4 sm:grid-cols-2">
          <div className="min-w-0 space-y-2">
            <Label htmlFor="machine">Machine (required)</Label>
            <Controller
              name="machine"
              control={control}
              render={({ field }) => (
                <AssignmentPicker
                  id="machine"
                  label="machine"
                  value={field.value}
                  onChange={field.onChange}
                  options={machineOptions}
                  loading={machines.isPending}
                  error={machines.isError}
                  invalid={Boolean(errors.machine)}
                  selectedLabel={
                    assignment && field.value === assignment.machine
                      ? assignment.machine_number
                      : undefined
                  }
                />
              )}
            />
            {fieldError("machine")}
            {noAvailableMachines && (
              <p className="text-muted-foreground text-sm" role="status">
                No machines are available. Complete a running job or cancel a pending assignment
                to free a machine.
              </p>
            )}
          </div>
          <div className="min-w-0 space-y-2">
            <Label htmlFor="karigar">Karigar (required)</Label>
            <Controller
              name="karigar"
              control={control}
              render={({ field }) => (
                <AssignmentPicker
                  id="karigar"
                  label="karigar"
                  value={field.value}
                  onChange={field.onChange}
                  options={karigarOptions}
                  loading={karigars.isPending}
                  error={karigars.isError}
                  invalid={Boolean(errors.karigar)}
                  selectedLabel={
                    assignment && field.value === assignment.karigar
                      ? `${assignment.karigar_name} (ID ${assignment.karigar})`
                      : undefined
                  }
                />
              )}
            />
            {fieldError("karigar")}
          </div>
          <div className="space-y-2">
            <Label htmlFor="assigned_quantity">Assigned Quantity (required)</Label>
            <Input
              id="assigned_quantity"
              type="number"
              inputMode="decimal"
              min="0.001"
              step="0.001"
              required
              {...register("assigned_quantity")}
              {...accessibility("assigned_quantity")}
            />
            {fieldError("assigned_quantity")}
          </div>
          <div className="space-y-2">
            <Label htmlFor="assignment_date">Assignment Date (required)</Label>
            <Controller
              name="assignment_date"
              control={control}
              render={({ field }) => (
                <DatePicker
                  id="assignment_date"
                  value={field.value}
                  onChange={field.onChange}
                  {...accessibility("assignment_date")}
                />
              )}
            />
            {fieldError("assignment_date")}
          </div>
          <div className="space-y-2 sm:col-span-2">
            <Label htmlFor="assignment_notes">Notes</Label>
            <Textarea id="assignment_notes" {...register("notes")} {...accessibility("notes")} />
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
        <Button type="button" variant="outline" disabled={isSubmitting} onClick={onClose}>
          Cancel
        </Button>
        <Button type="submit" disabled={isSubmitting || noAvailableMachines}>
          {isSubmitting && <Loader2 className="size-4 animate-spin" />}
          Save Assignment
        </Button>
      </div>
    </form>
  );
}

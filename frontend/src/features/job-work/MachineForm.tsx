import { z } from "zod";

import { createMachine, machineKeys, updateMachine } from "@/services/machineService";
import type { Machine, MachinePayload } from "@/types/machine";

import { JobWorkMasterForm } from "./JobWorkMasterForm";

const fields = {
  primary: {
    name: "machine_number",
    label: "Machine Number (required)",
    placeholder: "M-01",
    validation: z
      .string()
      .trim()
      .min(1, "Machine number is required.")
      .max(50, "Machine number must be at most 50 characters."),
  },
  secondary: {
    name: "machine_name",
    label: "Machine Name",
    validation: z.string().trim().max(150, "Machine name must be at most 150 characters."),
  },
};

export function MachineForm({ machine }: { machine?: Machine }) {
  return (
    <JobWorkMasterForm
      entity="machine"
      route="/job-work/machines"
      fields={fields}
      keys={machineKeys}
      record={
        machine && { ...machine, primary: machine.machine_number, secondary: machine.machine_name }
      }
      saveRecord={({ primary, secondary, is_active, notes }) => {
        const payload: MachinePayload = {
          machine_number: primary,
          machine_name: secondary,
          is_active,
          notes,
        };
        return machine ? updateMachine(machine.id, payload) : createMachine(payload);
      }}
    />
  );
}

import type { CurrentProduction, MachineProductionStatus } from "./jobWork";

export interface MachinePayload {
  machine_number: string;
  machine_name: string;
  is_active: boolean;
  notes: string;
}

export interface Machine extends MachinePayload {
  id: number;
  production_status: MachineProductionStatus;
  current_assignment: CurrentProduction | null;
  pending_assignment_count: number;
  created_by: number | null;
  created_at: string;
  updated_at: string;
}

export type MachineOption = Pick<Machine, "id" | "machine_number" | "machine_name">;

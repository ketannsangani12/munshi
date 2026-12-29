import type { CurrentProduction } from "./jobWork";

export interface KarigarPayload {
  name: string;
  mobile_number: string;
  is_active: boolean;
  notes: string;
}

export interface Karigar extends KarigarPayload {
  id: number;
  running_assignment_count: number;
  current_machine_numbers: string[];
  current_challan_numbers: string[];
  current_assignments: CurrentProduction[];
  created_by: number | null;
  created_at: string;
  updated_at: string;
}

export type KarigarOption = Pick<Karigar, "id" | "name">;

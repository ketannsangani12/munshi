export const JOB_WORK_STATUS_LABELS = {
  RECEIVED: "Received",
  ASSIGNED: "Assigned",
  IN_PROGRESS: "In Progress",
  COMPLETED: "Completed",
  READY_TO_DELIVER: "Ready to Deliver",
  DELIVERED: "Delivered",
} as const;

export type JobWorkEntryStatus = keyof typeof JOB_WORK_STATUS_LABELS;

export const ASSIGNMENT_PROGRESS_LABELS = {
  UNASSIGNED: "Unassigned",
  PARTIALLY_ASSIGNED: "Partially Assigned",
  FULLY_ASSIGNED: "Fully Assigned",
} as const;

export type AssignmentProgress = keyof typeof ASSIGNMENT_PROGRESS_LABELS;

export const PRODUCTION_PROGRESS_LABELS = {
  NOT_STARTED: "Not Started",
  PARTIALLY_COMPLETED: "Partially Completed",
  FULLY_COMPLETED: "Fully Completed",
} as const;

export type ProductionProgress = keyof typeof PRODUCTION_PROGRESS_LABELS;

export interface JobWorkEntryPayload {
  party: number;
  challan_number: string;
  design_number: string;
  received_date: string;
  quantity: string;
  unit: number;
  notes: string;
}

export interface JobWorkEntry extends JobWorkEntryPayload {
  id: number;
  party_name: string;
  unit_name: string;
  status: JobWorkEntryStatus;
  created_by: number | null;
  created_by_name: string;
  created_at: string;
  updated_at: string;
  received_quantity: string;
  assigned_quantity: string;
  unassigned_quantity: string;
  pending_production_quantity: string;
  in_production_quantity: string;
  completed_quantity: string;
  ready_quantity: string;
  available_ready_quantity: string;
  delivered_quantity: string;
  remaining_to_deliver_quantity: string;
  delivery_status: "PENDING" | "READY_TO_DELIVER" | "PARTIALLY_DELIVERED" | "DELIVERED";
  remaining_production_quantity: string;
  production_completion_percentage: string;
  assignment_percentage: string;
  assignment_progress: AssignmentProgress;
  active_assignment_count: number;
  has_assignments: boolean;
  assigned_machines: { id: number; machine_number: string }[];
  assigned_karigars: { id: number; name: string }[];
}

export interface JobWorkEntryListParams {
  search?: string;
  party?: number;
  challan_number?: string;
  design_number?: string;
  received_date_from?: string;
  received_date_to?: string;
  status?: JobWorkEntryStatus;
  unit?: number;
  ordering?: string;
  machine?: number;
  karigar?: number;
  assignment_progress?: AssignmentProgress;
  production_progress?: ProductionProgress;
  delivery_status?: "PENDING" | "READY_TO_DELIVER" | "PARTIALLY_DELIVERED" | "DELIVERED";
  page?: number;
  page_size?: number;
}

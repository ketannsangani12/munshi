export interface JobWorkAssignmentPayload {
  machine: number;
  karigar: number;
  assigned_quantity: string;
  assignment_date: string;
  notes: string;
}

export interface JobWorkAssignment extends JobWorkAssignmentPayload {
  id: number;
  job_work_entry: number;
  machine_number: string;
  machine_name: string;
  karigar_name: string;
  unit: number;
  unit_name: string;
  status: "ASSIGNED" | "IN_PROGRESS" | "COMPLETED" | "CANCELLED";
  started_at: string | null;
  started_by: number | null;
  completed_at: string | null;
  completed_by: number | null;
  ready_at: string | null;
  ready_by: number | null;
  production_duration_seconds: number | null;
  assigned_by_name: string;
  assigned_at: string;
  updated_at: string;
  cancelled_at: string | null;
  cancelled_by_name: string;
  cancellation_reason: string;
}

export interface JobWorkHistory {
  id: number;
  assignment: number | null;
  action_type:
    | "ASSIGNMENT_CREATED"
    | "ASSIGNMENT_UPDATED"
    | "ASSIGNMENT_CANCELLED"
    | "STATUS_CHANGED"
    | "PRODUCTION_STARTED"
    | "PRODUCTION_COMPLETED"
    | "READY_TO_DELIVER"
    | "DELIVERY_RECORDED";
  description: string;
  performed_by_name: string;
  created_at: string;
}

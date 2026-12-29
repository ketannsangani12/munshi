export type MachineProductionStatus = "RUNNING" | "IDLE";

export interface CurrentProduction {
  id: number;
  job_work_entry: number;
  party_name: string;
  challan_number: string;
  design_number: string;
  machine_number: string;
  karigar_name: string;
  assigned_quantity: string;
  unit_name: string;
  started_at: string;
}

export interface JobWorkListParams {
  search?: string;
  is_active?: boolean;
  production_status?: MachineProductionStatus;
  page: number;
  page_size: number;
}

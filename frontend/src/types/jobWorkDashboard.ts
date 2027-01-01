export interface JobWorkDashboardEntry {
  id: number;
  job_number: string;
  challan_number: string;
  design_number: string;
  party: string;
  received_date: string;
  status: string;
  unit: string;
  received: string;
  assigned: string;
  pending_assignment: string;
  completed: string;
  in_production: string;
  ready: string;
  delivered: string;
  remaining_delivery: string;
  delivery_status: string;
}

export interface JobWorkDashboard {
  filters: { start_date: string | null; end_date: string | null; party: number | null };
  current: Record<string, number>;
  quantities: Array<Record<string, string | number>>;
  activity: Record<string, number | string>;
  machines: {
    active: number;
    in_production: number;
    assigned_not_started: number;
    available: number;
    global: boolean;
    workload: Array<Record<string, string | number>>;
  };
  karigars: {
    active: number;
    with_assignments: number;
    without_assignments: number;
    global: boolean;
    workload: Array<Record<string, string | number>>;
  };
  pending: JobWorkDashboardEntry[];
  production: Array<Record<string, string | number>>;
  ready: JobWorkDashboardEntry[];
  deliveries: Array<Record<string, string | number>>;
  history: Array<Record<string, string | number>>;
}

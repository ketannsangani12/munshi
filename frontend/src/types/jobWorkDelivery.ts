export interface JobWorkDelivery {
  id: number;
  job_work_entry: number;
  party_name: string;
  challan_number: string;
  delivery_date: string;
  quantity: string;
  notes: string;
  created_by: number | null;
  created_by_name: string;
  created_at: string;
  updated_at: string;
}

export interface JobWorkDeliveryPayload {
  challan_number: string;
  delivery_date: string;
  quantity: string;
  notes: string;
}

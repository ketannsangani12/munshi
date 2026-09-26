import type { InvoiceStatus } from "./sales";
import type { PurchaseBillStatus } from "./purchaseBill";

/** Mirrors apps.receivables.services.AgingBucket. */
export type AgingBucket =
  | "NOT_DUE"
  | "DUE_TODAY"
  | "OVERDUE_1_30"
  | "OVERDUE_31_60"
  | "OVERDUE_61_90"
  | "OVERDUE_91_180"
  | "OVERDUE_180_PLUS";

export type DueStatus = "ALL" | "NOT_DUE" | "DUE_TODAY" | "OVERDUE";

export const AGING_BUCKET_LABELS: Record<AgingBucket, string> = {
  NOT_DUE: "Not Due",
  DUE_TODAY: "Due Today",
  OVERDUE_1_30: "1-30 Days Overdue",
  OVERDUE_31_60: "31-60 Days Overdue",
  OVERDUE_61_90: "61-90 Days Overdue",
  OVERDUE_91_180: "91-180 Days Overdue",
  OVERDUE_180_PLUS: "180+ Days Overdue",
};

/** The five buckets that together make up "Overdue" — used to render an aging breakdown table. */
export const OVERDUE_BUCKETS: AgingBucket[] = [
  "OVERDUE_1_30",
  "OVERDUE_31_60",
  "OVERDUE_61_90",
  "OVERDUE_91_180",
  "OVERDUE_180_PLUS",
];

// ---------------------------------------------------------------------------
// Receivable
// ---------------------------------------------------------------------------

/** One row of GET /api/receivables/ (ReceivableInvoiceSerializer). */
export interface ReceivableInvoiceRow {
  id: number;
  invoice_number: string;
  invoice_date: string;
  due_date: string;
  party_id: number;
  customer_name: string;
  invoice_total: string;
  paid_amount: string;
  credited_amount: string;
  outstanding: string;
  status: InvoiceStatus;
  status_display: string;
  days_overdue: number;
  aging_bucket: AgingBucket;
  aging_bucket_display: string;
}

/** GET /api/receivables/summary/ (ReceivableSummarySerializer). */
export interface ReceivableSummary {
  as_of_date: string;
  total_receivable: string;
  not_due: string;
  due_today: string;
  overdue: string;
  overdue_1_30: string;
  overdue_31_60: string;
  overdue_61_90: string;
  overdue_91_180: string;
  overdue_180_plus: string;
  customers_with_outstanding: number;
}

/** One row of GET /api/receivables/customers/ (ReceivableCustomerSerializer). */
export interface ReceivableCustomerRow {
  party_id: number;
  customer_name: string;
  total_outstanding: string;
  not_due: string;
  due_today: string;
  overdue: string;
  oldest_due_date: string | null;
  last_payment_date: string | null;
  invoice_count: number;
}

export interface ReceivableListParams {
  customer?: number;
  aging_bucket?: AgingBucket;
  due_status?: DueStatus;
  as_of_date?: string;
  from_date?: string;
  to_date?: string;
  search?: string;
  ordering?: string;
  page?: number;
  page_size?: number;
}

export interface ReceivableSummaryParams {
  customer?: number;
  as_of_date?: string;
  from_date?: string;
  to_date?: string;
}

export interface ReceivableCustomerListParams {
  as_of_date?: string;
  search?: string;
  page?: number;
  page_size?: number;
}

// ---------------------------------------------------------------------------
// Payable
// ---------------------------------------------------------------------------

/** One row of GET /api/payables/ (PayableBillSerializer). */
export interface PayableBillRow {
  id: number;
  bill_number: string;
  bill_date: string;
  due_date: string;
  party_id: number;
  supplier_name: string;
  bill_total: string;
  paid_amount: string;
  debited_amount: string;
  outstanding: string;
  status: PurchaseBillStatus;
  status_display: string;
  days_overdue: number;
  aging_bucket: AgingBucket;
  aging_bucket_display: string;
}

/** GET /api/payables/summary/ (PayableSummarySerializer). */
export interface PayableSummary {
  as_of_date: string;
  total_payable: string;
  not_due: string;
  due_today: string;
  overdue: string;
  overdue_1_30: string;
  overdue_31_60: string;
  overdue_61_90: string;
  overdue_91_180: string;
  overdue_180_plus: string;
  suppliers_with_outstanding: number;
}

/** One row of GET /api/payables/suppliers/ (PayableSupplierSerializer). */
export interface PayableSupplierRow {
  party_id: number;
  supplier_name: string;
  total_outstanding: string;
  not_due: string;
  due_today: string;
  overdue: string;
  oldest_due_date: string | null;
  last_payment_date: string | null;
  bill_count: number;
}

export interface PayableListParams {
  supplier?: number;
  aging_bucket?: AgingBucket;
  due_status?: DueStatus;
  as_of_date?: string;
  from_date?: string;
  to_date?: string;
  search?: string;
  ordering?: string;
  page?: number;
  page_size?: number;
}

export interface PayableSummaryParams {
  supplier?: number;
  as_of_date?: string;
  from_date?: string;
  to_date?: string;
}

export interface PayableSupplierListParams {
  as_of_date?: string;
  search?: string;
  page?: number;
  page_size?: number;
}

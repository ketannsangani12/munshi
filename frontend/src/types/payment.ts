import type { BankAccountBrief } from "./bankAccount";

/** Mirrors apps.payments.models.PaymentIn.Status. */
export type PaymentInStatus = "DRAFT" | "RECEIVED" | "CANCELLED";

/** Mirrors apps.payments.models.PaymentIn.PaymentMode. */
export type PaymentMode = "CASH" | "BANK" | "UPI" | "CHEQUE" | "OTHER";

/** Row shape returned by GET /api/payments/in/ (PaymentInListSerializer). */
export interface PaymentInListItem {
  id: number;
  payment_number: string;
  payment_date: string;
  party: number;
  party_name: string;
  amount: string;
  allocated_amount: string;
  unallocated_amount: string;
  payment_mode: PaymentMode;
  reference_number: string;
  status: PaymentInStatus;
}

/** One allocation row, as returned within the payment detail (PaymentInAllocationSerializer). */
export interface PaymentAllocationRow {
  id: number;
  invoice: {
    id: number;
    invoice_number: string;
    invoice_date: string;
    due_date: string;
    grand_total: string;
  };
  amount: string;
}

/** Party summary embedded in the payment detail response (PaymentPartySerializer). */
export interface PaymentParty {
  id: number;
  name: string;
  phone: string;
  email: string;
  gstin: string;
  billing_address: string;
}

/** Full shape returned by GET /api/payments/in/{id}/ (PaymentInDetailSerializer). */
export interface PaymentIn {
  id: number;
  payment_number: string;
  party: PaymentParty;
  payment_date: string;
  amount: string;
  payment_mode: PaymentMode;
  /** Which bank/cash account received this payment — null for pre-Banking-module records or non-account modes. */
  bank_account: BankAccountBrief | null;
  reference_number: string;
  notes: string;
  status: PaymentInStatus;
  allocated_amount: string;
  unallocated_amount: string;
  allocations: PaymentAllocationRow[];
  created_by_name: string;
  created_at: string;
  updated_at: string;
}

/** One allocation's input for create/update (AllocationInputSerializer). */
export interface PaymentAllocationPayload {
  invoice: number;
  amount: number;
}

/** Payload accepted by POST/PUT/PATCH /api/payments/in/ (PaymentInCreateUpdateSerializer). */
export interface PaymentInPayload {
  party: number;
  payment_date: string;
  amount: number;
  payment_mode: PaymentMode;
  bank_account: number | null;
  reference_number: string;
  notes: string;
  allocations: PaymentAllocationPayload[];
}

export interface PaymentInListParams {
  search?: string;
  status?: PaymentInStatus;
  payment_mode?: PaymentMode;
  party?: number;
  date_from?: string;
  date_to?: string;
  ordering?: string;
  page?: number;
  page_size?: number;
}

export const PAYMENT_STATUS_LABELS: Record<PaymentInStatus, string> = {
  DRAFT: "Draft",
  RECEIVED: "Received",
  CANCELLED: "Cancelled",
};

export const PAYMENT_MODE_LABELS: Record<PaymentMode, string> = {
  CASH: "Cash",
  BANK: "Bank",
  UPI: "UPI",
  CHEQUE: "Cheque",
  OTHER: "Other",
};

// ---------------------------------------------------------------------------
// Payment Out — the mirror image of Payment In above, against Purchase
// Bills instead of Sales Invoices. ``PaymentMode``/``PAYMENT_MODE_LABELS``
// are reused as-is (same backend enum — see apps.payments.models.PaymentOut.PaymentMode).
// ---------------------------------------------------------------------------

/** Mirrors apps.payments.models.PaymentOut.Status. */
export type PaymentOutStatus = "DRAFT" | "PAID" | "CANCELLED";

/** Row shape returned by GET /api/payments/out/ (PaymentOutListSerializer). */
export interface PaymentOutListItem {
  id: number;
  payment_number: string;
  payment_date: string;
  party: number;
  party_name: string;
  amount: string;
  allocated_amount: string;
  unallocated_amount: string;
  payment_mode: PaymentMode;
  reference_number: string;
  status: PaymentOutStatus;
}

/** One allocation row, as returned within the payment detail (PaymentOutAllocationSerializer). */
export interface PurchaseBillAllocationRow {
  id: number;
  purchase_bill: {
    id: number;
    bill_number: string;
    bill_date: string;
    due_date: string;
    total_amount: string;
  };
  amount: string;
}

/** Full shape returned by GET /api/payments/out/{id}/ (PaymentOutDetailSerializer). */
export interface PaymentOut {
  id: number;
  payment_number: string;
  party: PaymentParty;
  payment_date: string;
  amount: string;
  payment_mode: PaymentMode;
  bank_account: BankAccountBrief | null;
  reference_number: string;
  notes: string;
  status: PaymentOutStatus;
  allocated_amount: string;
  unallocated_amount: string;
  allocations: PurchaseBillAllocationRow[];
  created_by_name: string;
  created_at: string;
  updated_at: string;
}

/** One allocation's input for create/update (OutAllocationInputSerializer). */
export interface PurchaseBillAllocationPayload {
  purchase_bill: number;
  amount: number;
}

/** Payload accepted by POST/PUT/PATCH /api/payments/out/ (PaymentOutCreateUpdateSerializer). */
export interface PaymentOutPayload {
  party: number;
  payment_date: string;
  amount: number;
  payment_mode: PaymentMode;
  bank_account: number | null;
  reference_number: string;
  notes: string;
  allocations: PurchaseBillAllocationPayload[];
}

export interface PaymentOutListParams {
  search?: string;
  status?: PaymentOutStatus;
  payment_mode?: PaymentMode;
  party?: number;
  date_from?: string;
  date_to?: string;
  ordering?: string;
  page?: number;
  page_size?: number;
}

export const PAYMENT_OUT_STATUS_LABELS: Record<PaymentOutStatus, string> = {
  DRAFT: "Draft",
  PAID: "Paid",
  CANCELLED: "Cancelled",
};

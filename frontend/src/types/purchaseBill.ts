import type { PaymentMode, PaymentOutStatus } from "./payment";
import type { DiscountType, TaxMode } from "./sales";

/** Mirrors apps.purchases.models.PurchaseBill.Status. OVERDUE is display-only — see the backend docstring. */
export type PurchaseBillStatus =
  "DRAFT" | "UNPAID" | "PARTIALLY_PAID" | "PAID" | "OVERDUE" | "CANCELLED";

export type { DiscountType, TaxMode };

/** One Payment Out allocation applied to a bill (PurchaseBillDetailSerializer.payment_history). */
export interface BillPaymentHistoryRow {
  payment_id: number;
  payment_number: string;
  payment_date: string;
  payment_mode: PaymentMode;
  reference_number: string;
  payment_status: PaymentOutStatus;
  /** This allocation's share, not the whole payment. */
  amount: string;
}

/** Row shape returned by GET /api/purchase-bills/ (PurchaseBillListSerializer). */
export interface PurchaseBillListItem {
  id: number;
  bill_number: string;
  bill_date: string;
  due_date: string;
  payment_term_name: string;
  party: number;
  party_name: string;
  total_amount: string;
  paid_amount: string;
  /** Sum of valid Debit Note adjustments against this bill — see docs/DEBIT_NOTE_MODULE.md. */
  debited_amount: string;
  balance_amount: string;
  status: PurchaseBillStatus;
}

/**
 * Row shape returned by GET /api/purchase-bills/outstanding/?party={id}
 * (OutstandingPurchaseBillSerializer) — used by the Payment Out allocation table.
 */
export interface OutstandingPurchaseBill {
  id: number;
  bill_number: string;
  bill_date: string;
  due_date: string;
  total_amount: string;
  paid_amount: string;
  debited_amount: string;
  balance_amount: string;
  status: PurchaseBillStatus;
}

/**
 * Row shape returned by GET /api/purchase-bills/debitable/?party={id}
 * (DebitablePurchaseBillSerializer) — used by the Debit Note form's
 * Purchase Bill selector and "Bill Information" panel.
 */
export interface DebitablePurchaseBill {
  id: number;
  bill_number: string;
  bill_date: string;
  due_date: string;
  total_amount: string;
  paid_amount: string;
  debited_amount: string;
  balance_amount: string;
  status: PurchaseBillStatus;
}

/** One bill line, as returned within the bill detail (PurchaseBillItemSerializer). */
export interface PurchaseBillItemRow {
  id: number;
  item: number;
  item_name: string;
  item_code: string;
  hsn_sac: string;
  unit_name: string;
  description: string;
  quantity: string;
  rate: string;
  discount_type: DiscountType;
  discount_value: string;
  discount_amount: string;
  taxable_amount: string;
  gst_rate: string;
  cgst_amount: string;
  sgst_amount: string;
  igst_amount: string;
  tax_amount: string;
  line_total: string;
  sort_order: number;
}

/** Supplier summary embedded in the bill detail response. */
export interface BillParty {
  id: number;
  name: string;
  phone: string;
  gstin: string;
  billing_address: string;
}

/** Full shape returned by GET /api/purchase-bills/{id}/ (PurchaseBillDetailSerializer). */
export interface PurchaseBill {
  id: number;
  bill_number: string;
  party: BillParty;
  bill_date: string;
  due_date: string;
  /**
   * Snapshot fields, frozen when the term was resolved — never re-derived
   * from the live PaymentTerm or the party's current term. See
   * docs/PAYMENT_TERMS.md "Why the snapshot exists".
   */
  payment_term: number | null;
  payment_term_name: string;
  payment_term_days: number | null;
  tax_mode: TaxMode;
  discount_type: DiscountType;
  discount_value: string;
  subtotal: string;
  item_discount: string;
  invoice_discount: string;
  taxable_amount: string;
  cgst_amount: string;
  sgst_amount: string;
  igst_amount: string;
  tax_amount: string;
  round_off: string;
  total_amount: string;
  paid_amount: string;
  debited_amount: string;
  balance_amount: string;
  status: PurchaseBillStatus;
  notes: string;
  terms_and_conditions: string;
  items: PurchaseBillItemRow[];
  payment_history: BillPaymentHistoryRow[];
  created_by_name: string;
  created_at: string;
  updated_at: string;
}

/** One line's input for create/update (PurchaseBillItemInputSerializer). */
export interface PurchaseBillItemPayload {
  item: number;
  description: string;
  quantity: number;
  rate: number;
  discount_type: DiscountType;
  discount_value: number;
  gst_rate: number;
}

/** Payload accepted by POST/PUT/PATCH /api/purchase-bills/ (PurchaseBillCreateUpdateSerializer). */
export interface PurchaseBillPayload {
  party: number;
  bill_date: string;
  /** due_date is never sent — the backend computes it from bill_date + payment_term.days. */
  payment_term: number;
  tax_mode: TaxMode;
  discount_type: DiscountType;
  discount_value: number;
  notes: string;
  terms_and_conditions: string;
  items: PurchaseBillItemPayload[];
}

export interface PurchaseBillListParams {
  search?: string;
  status?: PurchaseBillStatus;
  party?: number;
  date_from?: string;
  date_to?: string;
  due_date_from?: string;
  due_date_to?: string;
  ordering?: string;
  page?: number;
  page_size?: number;
}

export const PURCHASE_BILL_STATUS_LABELS: Record<PurchaseBillStatus, string> = {
  DRAFT: "Draft",
  UNPAID: "Unpaid",
  PARTIALLY_PAID: "Partially Paid",
  PAID: "Paid",
  OVERDUE: "Overdue",
  CANCELLED: "Cancelled",
};

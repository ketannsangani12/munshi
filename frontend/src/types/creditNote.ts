import type { DiscountType, TaxMode } from "./sales";

export type { DiscountType, TaxMode };

/** Mirrors apps.credit_notes.models.CreditNote.Status. */
export type CreditNoteStatus =
  "DRAFT" | "RECORDED" | "PARTIALLY_ADJUSTED" | "FULLY_ADJUSTED" | "CANCELLED";

/** Mirrors apps.credit_notes.models.CreditNote.Reason. */
export type CreditNoteReason =
  | "SALES_RETURN"
  | "PRICE_ADJUSTMENT"
  | "BILLING_CORRECTION"
  | "DISCOUNT"
  | "DAMAGED_GOODS"
  | "OTHER";

/** Row shape returned by GET /api/credit-notes/ (CreditNoteListSerializer). */
export interface CreditNoteListItem {
  id: number;
  credit_note_number: string;
  credit_note_date: string;
  party: number;
  party_name: string;
  sales_invoice: number;
  sales_invoice_number: string;
  reason: CreditNoteReason;
  total_amount: string;
  adjusted_amount: string;
  remaining_amount: string;
  status: CreditNoteStatus;
}

/**
 * Row shape returned by GET /api/sales/invoices/creditable/?party={id}
 * (CreditableInvoiceSerializer) — used by the Credit Note form's Sales
 * Invoice selector and "Invoice Information" panel.
 */
export interface CreditableInvoice {
  id: number;
  invoice_number: string;
  invoice_date: string;
  due_date: string;
  grand_total: string;
  paid_amount: string;
  credited_amount: string;
  balance_amount: string;
  status: string;
}

/** One credit note line, as returned within the detail (CreditNoteItemSerializer). */
export interface CreditNoteItemRow {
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

/** Customer summary embedded in the credit note detail response. */
export interface CreditNoteParty {
  id: number;
  name: string;
  phone: string;
  gstin: string;
  billing_address: string;
}

/** Sales Invoice summary embedded in the credit note detail response (CreditNoteInvoiceSerializer). */
export interface CreditNoteInvoice {
  id: number;
  invoice_number: string;
  invoice_date: string;
  grand_total: string;
  paid_amount: string;
  credited_amount: string;
  balance_amount: string;
}

/** Full shape returned by GET /api/credit-notes/{id}/ (CreditNoteDetailSerializer). */
export interface CreditNote {
  id: number;
  credit_note_number: string;
  party: CreditNoteParty;
  sales_invoice: CreditNoteInvoice;
  credit_note_date: string;
  reason: CreditNoteReason;
  description: string;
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
  adjusted_amount: string;
  remaining_amount: string;
  status: CreditNoteStatus;
  notes: string;
  terms_and_conditions: string;
  /** Whether recording this credit note returns its items to stock — see apps.inventory. */
  return_to_stock: boolean;
  items: CreditNoteItemRow[];
  created_by_name: string;
  created_at: string;
  updated_at: string;
}

/** One line's input for create/update (CreditNoteItemInputSerializer). */
export interface CreditNoteItemPayload {
  item: number;
  description: string;
  quantity: number;
  rate: number;
  discount_type: DiscountType;
  discount_value: number;
  gst_rate: number;
}

/** Payload accepted by POST/PUT/PATCH /api/credit-notes/ (CreditNoteCreateUpdateSerializer). */
export interface CreditNotePayload {
  party: number;
  sales_invoice: number;
  credit_note_date: string;
  reason: CreditNoteReason;
  description: string;
  tax_mode: TaxMode;
  discount_type: DiscountType;
  discount_value: number;
  notes: string;
  terms_and_conditions: string;
  return_to_stock: boolean;
  items: CreditNoteItemPayload[];
}

export interface CreditNoteListParams {
  search?: string;
  status?: CreditNoteStatus;
  reason?: CreditNoteReason;
  party?: number;
  sales_invoice?: number;
  date_from?: string;
  date_to?: string;
  ordering?: string;
  page?: number;
  page_size?: number;
}

export const CREDIT_NOTE_STATUS_LABELS: Record<CreditNoteStatus, string> = {
  DRAFT: "Draft",
  RECORDED: "Recorded",
  PARTIALLY_ADJUSTED: "Partially Adjusted",
  FULLY_ADJUSTED: "Fully Adjusted",
  CANCELLED: "Cancelled",
};

export const CREDIT_NOTE_REASON_LABELS: Record<CreditNoteReason, string> = {
  SALES_RETURN: "Sales Return",
  PRICE_ADJUSTMENT: "Price Adjustment",
  BILLING_CORRECTION: "Billing Correction",
  DISCOUNT: "Discount",
  DAMAGED_GOODS: "Damaged Goods",
  OTHER: "Other",
};

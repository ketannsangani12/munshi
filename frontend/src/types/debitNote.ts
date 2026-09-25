import type { DiscountType, TaxMode } from "./sales";

export type { DiscountType, TaxMode };

/** Mirrors apps.debit_notes.models.DebitNote.Status. */
export type DebitNoteStatus =
  "DRAFT" | "RECORDED" | "PARTIALLY_ADJUSTED" | "FULLY_ADJUSTED" | "CANCELLED";

/** Mirrors apps.debit_notes.models.DebitNote.Reason. */
export type DebitNoteReason =
  | "PURCHASE_RETURN"
  | "PRICE_ADJUSTMENT"
  | "BILLING_CORRECTION"
  | "DISCOUNT"
  | "DAMAGED_GOODS"
  | "OTHER";

/** Row shape returned by GET /api/debit-notes/ (DebitNoteListSerializer). */
export interface DebitNoteListItem {
  id: number;
  debit_note_number: string;
  debit_note_date: string;
  party: number;
  party_name: string;
  purchase_bill: number;
  purchase_bill_number: string;
  reason: DebitNoteReason;
  total_amount: string;
  adjusted_amount: string;
  remaining_amount: string;
  status: DebitNoteStatus;
}

/** One debit note line, as returned within the detail (DebitNoteItemSerializer). */
export interface DebitNoteItemRow {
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

/** Supplier summary embedded in the debit note detail response. */
export interface DebitNoteParty {
  id: number;
  name: string;
  phone: string;
  gstin: string;
  billing_address: string;
}

/** Purchase Bill summary embedded in the debit note detail response (DebitNoteBillSerializer). */
export interface DebitNoteBill {
  id: number;
  bill_number: string;
  bill_date: string;
  total_amount: string;
  paid_amount: string;
  debited_amount: string;
  balance_amount: string;
}

/** Full shape returned by GET /api/debit-notes/{id}/ (DebitNoteDetailSerializer). */
export interface DebitNote {
  id: number;
  debit_note_number: string;
  party: DebitNoteParty;
  purchase_bill: DebitNoteBill;
  debit_note_date: string;
  reason: DebitNoteReason;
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
  status: DebitNoteStatus;
  notes: string;
  terms_and_conditions: string;
  /** Whether recording this debit note returns its items to the supplier — see apps.inventory. */
  return_to_supplier: boolean;
  items: DebitNoteItemRow[];
  created_by_name: string;
  created_at: string;
  updated_at: string;
}

/** One line's input for create/update (DebitNoteItemInputSerializer). */
export interface DebitNoteItemPayload {
  item: number;
  description: string;
  quantity: number;
  rate: number;
  discount_type: DiscountType;
  discount_value: number;
  gst_rate: number;
}

/** Payload accepted by POST/PUT/PATCH /api/debit-notes/ (DebitNoteCreateUpdateSerializer). */
export interface DebitNotePayload {
  party: number;
  purchase_bill: number;
  debit_note_date: string;
  reason: DebitNoteReason;
  description: string;
  tax_mode: TaxMode;
  discount_type: DiscountType;
  discount_value: number;
  notes: string;
  terms_and_conditions: string;
  return_to_supplier: boolean;
  items: DebitNoteItemPayload[];
}

export interface DebitNoteListParams {
  search?: string;
  status?: DebitNoteStatus;
  reason?: DebitNoteReason;
  party?: number;
  purchase_bill?: number;
  date_from?: string;
  date_to?: string;
  ordering?: string;
  page?: number;
  page_size?: number;
}

export const DEBIT_NOTE_STATUS_LABELS: Record<DebitNoteStatus, string> = {
  DRAFT: "Draft",
  RECORDED: "Recorded",
  PARTIALLY_ADJUSTED: "Partially Adjusted",
  FULLY_ADJUSTED: "Fully Adjusted",
  CANCELLED: "Cancelled",
};

export const DEBIT_NOTE_REASON_LABELS: Record<DebitNoteReason, string> = {
  PURCHASE_RETURN: "Purchase Return",
  PRICE_ADJUSTMENT: "Price Adjustment",
  BILLING_CORRECTION: "Billing Correction",
  DISCOUNT: "Discount",
  DAMAGED_GOODS: "Damaged Goods",
  OTHER: "Other",
};

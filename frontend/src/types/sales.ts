/** Mirrors apps.sales.models.SalesInvoice.Status. OVERDUE is display-only — see the backend docstring. */
export type InvoiceStatus =
  | "DRAFT"
  | "UNPAID"
  | "PARTIALLY_PAID"
  | "PAID"
  | "OVERDUE"
  | "CANCELLED";

/** Mirrors apps.sales.models.SalesInvoice.TaxMode. */
export type TaxMode = "INTRA_STATE" | "INTER_STATE" | "NO_TAX";

/** Mirrors apps.sales.models.SalesInvoice.DiscountType / SalesInvoiceItem.DiscountType. */
export type DiscountType = "PERCENTAGE" | "FIXED";

/** Row shape returned by GET /api/sales/invoices/ (SalesInvoiceListSerializer). */
export interface SalesInvoiceListItem {
  id: number;
  invoice_number: string;
  invoice_date: string;
  due_date: string;
  party: number;
  party_name: string;
  grand_total: string;
  paid_amount: string;
  balance_amount: string;
  status: InvoiceStatus;
}

/**
 * Row shape returned by GET /api/sales/invoices/outstanding/?party={id}
 * (OutstandingInvoiceSerializer) — used by the Payment In allocation table.
 */
export interface OutstandingInvoice {
  id: number;
  invoice_number: string;
  invoice_date: string;
  due_date: string;
  grand_total: string;
  paid_amount: string;
  balance_amount: string;
  status: InvoiceStatus;
}

/** One invoice line, as returned within the invoice detail (SalesInvoiceItemSerializer). */
export interface SalesInvoiceItemRow {
  id: number;
  item: number;
  item_name: string;
  item_code: string;
  hsn_sac: string;
  unit: string;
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
  amount: string;
  sort_order: number;
}

/** Party summary embedded in the invoice detail response. */
export interface InvoiceParty {
  id: number;
  name: string;
  phone: string;
  gstin: string;
  billing_address: string;
}

/** Full shape returned by GET /api/sales/invoices/{id}/ (SalesInvoiceDetailSerializer). */
export interface SalesInvoice {
  id: number;
  invoice_number: string;
  party: InvoiceParty;
  invoice_date: string;
  due_date: string;
  tax_mode: TaxMode;
  discount_type: DiscountType;
  discount_value: string;
  subtotal: string;
  discount_amount: string;
  taxable_amount: string;
  cgst_amount: string;
  sgst_amount: string;
  igst_amount: string;
  tax_amount: string;
  grand_total: string;
  paid_amount: string;
  balance_amount: string;
  status: InvoiceStatus;
  notes: string;
  terms_and_conditions: string;
  items: SalesInvoiceItemRow[];
  created_by_name: string;
  created_at: string;
  updated_at: string;
}

/** One line's input for create/update (SalesInvoiceItemInputSerializer). */
export interface SalesInvoiceItemPayload {
  item: number;
  description: string;
  quantity: number;
  rate: number;
  discount_type: DiscountType;
  discount_value: number;
  gst_rate: number;
}

/** Payload accepted by POST/PUT/PATCH /api/sales/invoices/ (SalesInvoiceCreateUpdateSerializer). */
export interface SalesInvoicePayload {
  party: number;
  invoice_date: string;
  due_date: string;
  tax_mode: TaxMode;
  discount_type: DiscountType;
  discount_value: number;
  notes: string;
  terms_and_conditions: string;
  items: SalesInvoiceItemPayload[];
}

export interface SalesInvoiceListParams {
  search?: string;
  status?: InvoiceStatus;
  party?: number;
  date_from?: string;
  date_to?: string;
  ordering?: string;
  page?: number;
  page_size?: number;
}

export const INVOICE_STATUS_LABELS: Record<InvoiceStatus, string> = {
  DRAFT: "Draft",
  UNPAID: "Unpaid",
  PARTIALLY_PAID: "Partially Paid",
  PAID: "Paid",
  OVERDUE: "Overdue",
  CANCELLED: "Cancelled",
};

export const TAX_MODE_LABELS: Record<TaxMode, string> = {
  INTRA_STATE: "Intra-state (CGST + SGST)",
  INTER_STATE: "Inter-state (IGST)",
  NO_TAX: "No tax",
};

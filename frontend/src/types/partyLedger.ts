/** Which side of a BOTH party's history to view — never mixed together (spec §8/§22). */
export type LedgerType = "CUSTOMER" | "SUPPLIER";

/** Mirrors the entry_type values apps.parties.services.get_party_ledger_entries produces. */
export type LedgerEntryType =
  | "OPENING_BALANCE"
  | "SALES_INVOICE"
  | "PAYMENT_IN"
  | "CREDIT_NOTE"
  | "PURCHASE_BILL"
  | "PAYMENT_OUT"
  | "DEBIT_NOTE";

export type LedgerBalanceLabel = "Receivable" | "Payable" | "Advance" | "Settled";

/** One row of GET /api/parties/{id}/ledger/ (PartyLedgerEntrySerializer). */
export interface PartyLedgerEntry {
  id: string;
  entry_type: LedgerEntryType;
  entry_type_display: string;
  transaction_date: string | null;
  transaction_number: string;
  description: string;
  debit_amount: string;
  credit_amount: string;
  balance: string;
  balance_label: LedgerBalanceLabel;
  reference_type: LedgerEntryType;
  reference_id: number | null;
  payment_mode: string | null;
  notes: string;
}

/** GET /api/parties/{id}/ledger/summary/ (PartyLedgerSummarySerializer). */
export interface PartyLedgerSummary {
  party: {
    id: number;
    name: string;
    party_type: "CUSTOMER" | "SUPPLIER" | "BOTH";
    phone: string;
    email: string;
  };
  ledger_type: LedgerType;
  from_date: string | null;
  to_date: string | null;
  opening_balance: string;
  opening_balance_label: LedgerBalanceLabel;
  total_debit: string;
  total_credit: string;
  closing_balance: string;
  closing_balance_label: LedgerBalanceLabel;
  entry_count: number;
  total_sales_invoices?: string;
  total_payments_in?: string;
  total_credit_notes?: string;
  total_purchase_bills?: string;
  total_payments_out?: string;
  total_debit_notes?: string;
}

export interface PartyLedgerParams {
  ledger_type?: LedgerType;
  from_date?: string;
  to_date?: string;
  transaction_type?: LedgerEntryType;
  search?: string;
  page?: number;
  page_size?: number;
}

export const LEDGER_ENTRY_TYPE_LABELS: Record<LedgerEntryType, string> = {
  OPENING_BALANCE: "Opening Balance",
  SALES_INVOICE: "Sales Invoice",
  PAYMENT_IN: "Payment In",
  CREDIT_NOTE: "Credit Note",
  PURCHASE_BILL: "Purchase Bill",
  PAYMENT_OUT: "Payment Out",
  DEBIT_NOTE: "Debit Note",
};

/** Route each entry type's reference_id links to (spec §20) — null for the non-clickable Opening Balance row. */
export const LEDGER_ENTRY_ROUTES: Partial<Record<LedgerEntryType, string>> = {
  SALES_INVOICE: "/sales/invoices",
  PAYMENT_IN: "/payments/in",
  CREDIT_NOTE: "/credit-notes",
  PURCHASE_BILL: "/purchases/bills",
  PAYMENT_OUT: "/payments/out",
  DEBIT_NOTE: "/debit-notes",
};

export const CUSTOMER_ENTRY_TYPES: LedgerEntryType[] = ["SALES_INVOICE", "PAYMENT_IN", "CREDIT_NOTE"];
export const SUPPLIER_ENTRY_TYPES: LedgerEntryType[] = [
  "PURCHASE_BILL",
  "PAYMENT_OUT",
  "DEBIT_NOTE",
];

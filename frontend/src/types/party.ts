/** Mirrors apps.parties.models.Party.PartyType. */
export type PartyType = "CUSTOMER" | "SUPPLIER" | "BOTH";

/** Mirrors apps.parties.models.Party.OpeningBalanceType. */
export type OpeningBalanceType = "RECEIVABLE" | "PAYABLE";

/** Row shape returned by GET /api/parties/ (PartyListSerializer). */
export interface PartyListItem {
  id: number;
  name: string;
  party_type: PartyType;
  contact_person: string;
  phone: string;
  gstin: string;
  opening_balance: string;
  opening_balance_type: OpeningBalanceType;
  is_active: boolean;
}

/** Full shape returned by GET /api/parties/{id}/ (PartyDetailSerializer). */
export interface Party extends PartyListItem {
  alternate_phone: string;
  email: string;
  billing_address: string;
  billing_city: string;
  billing_state: string;
  billing_pincode: string;
  billing_country: string;
  shipping_address: string;
  shipping_city: string;
  shipping_state: string;
  shipping_pincode: string;
  shipping_country: string;
  pan: string;
  credit_limit: string;
  /** This party's own payment term override, or null to use the company default. */
  payment_term: number | null;
  /** Resolved (party override, else company default) — see apps.settings.services.resolve_payment_term. */
  payment_term_name: string | null;
  payment_term_days: number | null;
  /** True when payment_term is null, i.e. this party is following whatever the company default is. */
  uses_company_default: boolean;
  /** The id of the PaymentTerm that would apply to a new invoice for this party right now. */
  resolved_payment_term_id: number | null;
  notes: string;
  created_at: string;
  updated_at: string;
}

/** Payload accepted by POST/PUT/PATCH /api/parties/ (PartyCreateUpdateSerializer). */
export interface PartyPayload {
  name: string;
  party_type: PartyType;
  contact_person: string;
  phone: string;
  alternate_phone: string;
  email: string;
  billing_address: string;
  billing_city: string;
  billing_state: string;
  billing_pincode: string;
  billing_country: string;
  shipping_address: string;
  shipping_city: string;
  shipping_state: string;
  shipping_pincode: string;
  shipping_country: string;
  gstin: string;
  pan: string;
  opening_balance: number;
  opening_balance_type: OpeningBalanceType;
  credit_limit: number;
  /** null = use the company default payment term (never silently copies its days). */
  payment_term: number | null;
  notes: string;
  is_active: boolean;
}

export interface PartyListParams {
  search?: string;
  party_type?: PartyType;
  is_active?: boolean;
  ordering?: string;
  page?: number;
  page_size?: number;
}

/** Placeholder ledger structure until Sales/Purchase/Payment modules exist. */
export interface PartyLedgerResponse {
  party: { id: number; name: string };
  opening_balance: string;
  opening_balance_type: OpeningBalanceType;
  entries: unknown[];
  closing_balance: string;
  closing_balance_type: OpeningBalanceType;
}

export const PARTY_TYPE_LABELS: Record<PartyType, string> = {
  CUSTOMER: "Customer",
  SUPPLIER: "Supplier",
  BOTH: "Both",
};

export const OPENING_BALANCE_TYPE_LABELS: Record<OpeningBalanceType, string> = {
  RECEIVABLE: "Receivable",
  PAYABLE: "Payable",
};

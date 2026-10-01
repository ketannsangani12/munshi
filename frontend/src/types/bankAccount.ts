/** Mirrors apps.banking.models.BankAccount.AccountType. */
export type BankAccountType = "BANK" | "CASH";

/** Row shape returned by GET /api/banking/accounts/ (BankAccountListSerializer). */
export interface BankAccountListItem {
  id: number;
  account_name: string;
  account_type: BankAccountType;
  bank_name: string;
  account_number_masked: string;
  opening_balance: string;
  current_balance: string;
  is_active: boolean;
}

/** Full shape returned by GET /api/banking/accounts/{id}/ (BankAccountDetailSerializer). */
export interface BankAccount {
  id: number;
  account_name: string;
  account_type: BankAccountType;
  bank_name: string;
  account_number_masked: string;
  ifsc_code: string;
  branch_name: string;
  opening_balance: string;
  /** The date opening_balance is as of; null means "always in effect". */
  opening_balance_date: string | null;
  current_balance: string;
  /** When true, opening_balance/opening_balance_date can no longer be edited (spec §48). */
  has_effective_transactions: boolean;
  is_active: boolean;
  notes: string;
  created_by_name: string;
  created_at: string;
  updated_at: string;
}

/** Lean account summary embedded in Payment In/Payment Out/Expense responses (BankAccountBriefSerializer). */
export interface BankAccountBrief {
  id: number;
  account_name: string;
  account_type: BankAccountType;
  bank_name: string;
  account_number_masked: string;
}

/** Payload accepted by POST/PUT/PATCH /api/banking/accounts/ (BankAccountCreateUpdateSerializer). */
export interface BankAccountPayload {
  account_name: string;
  account_type: BankAccountType;
  bank_name: string;
  account_number: string;
  ifsc_code: string;
  branch_name: string;
  opening_balance: number;
  opening_balance_date: string | null;
  notes: string;
  is_active: boolean;
}

export interface BankAccountListParams {
  search?: string;
  account_type?: BankAccountType;
  is_active?: boolean;
  ordering?: string;
}

/** GET /api/banking/accounts/{id}/summary/ response (BankAccountSummarySerializer). */
export interface BankAccountSummary {
  account: { id: number; account_name: string; account_type: BankAccountType };
  from_date: string | null;
  to_date: string | null;
  opening_balance: string;
  total_money_in: string;
  total_money_out: string;
  closing_balance: string;
  entry_count: number;
}

/** Mirrors apps.banking.services.ENTRY_TYPE_LABELS keys. */
export type BankAccountTransactionType =
  "OPENING_BALANCE" | "PAYMENT_IN" | "PAYMENT_OUT" | "EXPENSE";

/**
 * One ledger row (BankAccountTransactionSerializer) — returned by both
 * GET /api/banking/ledger/ and GET /api/banking/accounts/{id}/transactions/.
 */
export interface BankAccountTransaction {
  id: string;
  entry_type: BankAccountTransactionType;
  entry_type_display: string;
  transaction_type: BankAccountTransactionType;
  transaction_type_label: string;
  transaction_id: number | null;
  transaction_date: string | null;
  transaction_number: string;
  description: string;
  party_name: string;
  payment_mode: string;
  money_in: string;
  money_out: string;
  balance: string;
  reference_type: string;
  reference_id: number | null;
}

/** Account block on GET /api/banking/ledger/ — account number only ever masked. */
export interface BankLedgerAccount {
  id: number;
  account_name: string;
  account_type: BankAccountType;
  bank_name: string;
  masked_account_number: string;
  is_active: boolean;
}

/** GET /api/banking/ledger/ — the standard paginated envelope plus account + whole-range summary. */
export interface BankLedgerResponse {
  count: number;
  next: string | null;
  previous: string | null;
  results: BankAccountTransaction[];
  account: BankLedgerAccount;
  summary: BankAccountSummary;
}

export interface BankLedgerParams {
  account: number;
  from_date?: string;
  to_date?: string;
  transaction_type?: BankAccountTransactionType;
  search?: string;
  page?: number;
  page_size?: number;
}

export const BANK_TRANSACTION_TYPE_LABELS: Record<BankAccountTransactionType, string> = {
  OPENING_BALANCE: "Opening Balance",
  PAYMENT_IN: "Payment In",
  PAYMENT_OUT: "Payment Out",
  EXPENSE: "Expense",
};

export interface BankAccountTransactionParams {
  from_date?: string;
  to_date?: string;
  transaction_type?: BankAccountTransactionType;
  search?: string;
  page?: number;
  page_size?: number;
}

export const BANK_ACCOUNT_TYPE_LABELS: Record<BankAccountType, string> = {
  BANK: "Bank",
  CASH: "Cash",
};

/** Where a transaction preview row's reference_type navigates to. Mirrors AppRoutes.tsx. */
export const TRANSACTION_DETAIL_ROUTES: Record<string, (id: number) => string> = {
  PAYMENT_IN: (id) => `/payments/in/${id}`,
  PAYMENT_OUT: (id) => `/payments/out/${id}`,
  EXPENSE: (id) => `/expenses/${id}`,
};

/**
 * Mirrors apps.banking.services.ACCOUNT_TYPE_BY_PAYMENT_MODE exactly — kept
 * as literal payment-mode strings (not importing PaymentMode from
 * ./payment) purely to avoid a circular import, the same reason the
 * backend keeps this module dependency-free of apps.payments.
 */
const ACCOUNT_TYPE_BY_PAYMENT_MODE: Record<string, BankAccountType | null> = {
  CASH: "CASH",
  BANK: "BANK",
  UPI: "BANK",
  CHEQUE: "BANK",
  OTHER: null,
};

/** Whether this payment mode requires a bank/cash account to be selected at all. */
export function modeRequiresAccount(paymentMode: string): boolean {
  return ACCOUNT_TYPE_BY_PAYMENT_MODE[paymentMode] != null;
}

/** The single account type this payment mode may post to, or null if unconstrained (OTHER). */
export function allowedAccountTypeForMode(paymentMode: string): BankAccountType | null {
  return ACCOUNT_TYPE_BY_PAYMENT_MODE[paymentMode] ?? null;
}

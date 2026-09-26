import type { BankAccountBrief } from "./bankAccount";
import type { PaymentMode } from "./payment";
import type { TaxMode } from "./sales";

export type { TaxMode };

/** Mirrors apps.expenses.models.Expense.Status. */
export type ExpenseStatus = "DRAFT" | "RECORDED" | "CANCELLED";

/** Mirrors apps.expenses.models.ExpenseCategory. */
export interface ExpenseCategory {
  id: number;
  name: string;
  description: string;
  is_active: boolean;
}

/** Payload accepted by POST/PUT/PATCH /api/expense-categories/. */
export interface ExpenseCategoryPayload {
  name: string;
  description: string;
  is_active: boolean;
}

/** Read-only category summary embedded in an expense response. */
export interface ExpenseCategorySummary {
  id: number;
  name: string;
}

/** Read-only party summary embedded in an expense response. */
export interface ExpenseParty {
  id: number;
  name: string;
  phone: string;
  gstin: string;
  billing_address: string;
}

/** Row shape returned by GET /api/expenses/ (ExpenseListSerializer). */
export interface ExpenseListItem {
  id: number;
  expense_number: string;
  expense_date: string;
  category: number;
  category_name: string;
  party: number | null;
  party_name: string;
  payment_mode: PaymentMode;
  amount: string;
  tax_amount: string;
  total_amount: string;
  status: ExpenseStatus;
}

/** Full shape returned by GET /api/expenses/{id}/ (ExpenseDetailSerializer). */
export interface Expense {
  id: number;
  expense_number: string;
  expense_date: string;
  category: ExpenseCategorySummary;
  party: ExpenseParty | null;
  description: string;
  payment_mode: PaymentMode;
  bank_account: BankAccountBrief | null;
  gst_applicable: boolean;
  tax_mode: TaxMode;
  amount: string;
  gst_rate: string;
  taxable_amount: string;
  cgst_amount: string;
  sgst_amount: string;
  igst_amount: string;
  tax_amount: string;
  total_amount: string;
  reference_number: string;
  notes: string;
  status: ExpenseStatus;
  created_by_name: string;
  created_at: string;
  updated_at: string;
}

/** Payload accepted by POST/PUT/PATCH /api/expenses/ (ExpenseCreateUpdateSerializer). */
export interface ExpensePayload {
  expense_date: string;
  category: number;
  party: number | null;
  description: string;
  payment_mode: PaymentMode;
  bank_account: number | null;
  gst_applicable: boolean;
  tax_mode: TaxMode;
  gst_rate: number;
  amount: number;
  reference_number: string;
  notes: string;
}

export interface ExpenseListParams {
  search?: string;
  category?: number;
  party?: number;
  payment_mode?: PaymentMode;
  status?: ExpenseStatus;
  date_from?: string;
  date_to?: string;
  ordering?: string;
  page?: number;
  page_size?: number;
}

export const EXPENSE_STATUS_LABELS: Record<ExpenseStatus, string> = {
  DRAFT: "Draft",
  RECORDED: "Recorded",
  CANCELLED: "Cancelled",
};

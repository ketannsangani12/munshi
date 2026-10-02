import type { ReportRow } from "./report";

/** GET /api/reports/dashboard/ — money arrives as exact decimal strings. */
export interface DashboardMonth {
  month: string;
  label: string;
  sales: string;
  purchases: string;
  money_in: string;
  money_out: string;
}

export interface DashboardData {
  as_of: string;
  financial_year: { start: string; end: string; label: string };
  kpis: {
    sales_fy: string;
    sales_this_month: string;
    sales_last_month: string;
    invoice_count_fy: number;
    purchases_fy: string;
    purchases_this_month: string;
    purchases_last_month: string;
    money_in_fy: string;
    money_out_fy: string;
    receivable: string;
    receivable_overdue: string;
    payable: string;
    payable_overdue: string;
    cash_bank_balance: string;
    low_stock_count: number;
  };
  monthly: DashboardMonth[];
  receivable_aging: { key: string; label: string; amount: string }[];
  accounts: { id: number; name: string; account_type: "BANK" | "CASH"; balance: string }[];
  top_customers: { party_id: number; name: string; sales: string; invoices: number }[];
  low_stock: {
    id: number;
    name: string;
    unit: string;
    current_stock: string;
    minimum_stock_level: string;
    status: "LOW_STOCK" | "OUT_OF_STOCK";
  }[];
  recent_transactions: ReportRow[];
}

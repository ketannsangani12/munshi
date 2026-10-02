import type { ReportValueKind } from "@/types/report";

/** Drill-down targets for a column's `link_type` — the existing detail pages. */
export const REPORT_LINK_ROUTES: Record<string, (id: number) => string> = {
  SALES_INVOICE: (id) => `/sales/invoices/${id}`,
  PURCHASE_BILL: (id) => `/purchases/bills/${id}`,
  PAYMENT_IN: (id) => `/payments/in/${id}`,
  PAYMENT_OUT: (id) => `/payments/out/${id}`,
  EXPENSE: (id) => `/expenses/${id}`,
  CREDIT_NOTE: (id) => `/credit-notes/${id}`,
  DEBIT_NOTE: (id) => `/debit-notes/${id}`,
  PARTY: (id) => `/parties/${id}`,
  BANK_ACCOUNT: (id) => `/banking/accounts/${id}`,
  STOCK_ITEM: (id) => `/inventory/${id}`,
};

const currency = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  maximumFractionDigits: 2,
});
const quantity = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 3 });
const integer = new Intl.NumberFormat("en-IN");

/** "2026-09-25" -> "25/09/2026" — read straight from the ISO date, so no timezone can shift it. */
function formatDate(iso: string): string {
  const [year, month, day] = iso.slice(0, 10).split("-");
  return year && month && day ? `${day}/${month}/${year}` : iso;
}

/** Display text for one report value; money/quantities arrive as exact decimal strings. */
export function formatReportValue(kind: ReportValueKind, value: unknown): string {
  if (value === null || value === undefined || value === "") return "—";
  switch (kind) {
    case "money":
      return currency.format(Number(value));
    case "quantity":
      return quantity.format(Number(value));
    case "integer":
      return integer.format(Number(value));
    case "percent":
      return `${Number(value)}%`;
    case "date":
      return formatDate(String(value));
    default:
      return String(value);
  }
}

export function isNumericKind(kind: ReportValueKind): boolean {
  return kind === "money" || kind === "quantity" || kind === "integer" || kind === "percent";
}

type BadgeVariant = "default" | "secondary" | "outline" | "success" | "warning" | "destructive";

const STATUS_VARIANTS: Record<string, BadgeVariant> = {
  PAID: "success",
  RECEIVED: "success",
  RECORDED: "success",
  FULLY_ADJUSTED: "success",
  IN_STOCK: "success",
  NOT_DUE: "success",
  PARTIALLY_PAID: "warning",
  PARTIALLY_ADJUSTED: "warning",
  LOW_STOCK: "warning",
  DUE_TODAY: "warning",
  UNPAID: "secondary",
  OVERDUE: "destructive",
  CANCELLED: "destructive",
  OUT_OF_STOCK: "destructive",
  OVERDUE_1_30: "destructive",
  OVERDUE_31_60: "destructive",
  OVERDUE_61_90: "destructive",
  OVERDUE_91_180: "destructive",
  OVERDUE_180_PLUS: "destructive",
};

export function statusVariant(code: unknown): BadgeVariant {
  return STATUS_VARIANTS[String(code)] ?? "outline";
}

import type { PaginatedResponse } from "./api";

/**
 * Reports are rendered from the definitions the backend publishes at
 * GET /api/reports/ (apps/reports/registry.py) — columns, summary fields,
 * filters and orderings — so the screen, PDF and CSV always agree.
 */

export type ReportValueKind =
  | "text"
  | "money"
  | "quantity"
  | "date"
  | "integer"
  | "percent"
  /** A code whose display text is in the row's `<key>_label`. */
  | "status";

export interface ReportColumn {
  key: string;
  label: string;
  kind: ReportValueKind;
  /** A fixed link type (see REPORT_LINK_ROUTES), or `FILTER:<param>` to narrow the report. */
  link_type: string | null;
  /** Row key holding a per-row link type (mixed-source reports). */
  link_type_key: string | null;
  link_id_key: string | null;
  export_only: boolean;
}

export interface ReportSummaryField {
  key: string;
  label: string;
  kind: ReportValueKind;
  tone: "positive" | "negative" | "muted" | null;
  /** Secondary figures shown beneath the main value (e.g. Received / Balance). */
  details: ReportSummaryField[];
}

export interface ReportFilterChoice {
  value: string;
  label: string;
}

export interface ReportFilterSpec {
  name: string;
  label: string;
  required: boolean;
  choices: ReportFilterChoice[];
}

export interface ReportDefinition {
  slug: string;
  title: string;
  description: string;
  columns: ReportColumn[];
  summary_fields: ReportSummaryField[];
  filters: ReportFilterSpec[];
  orderings: ReportFilterChoice[];
  default_ordering: string | null;
  empty_message: string;
  /** Restricts the party picker to customers or suppliers. */
  party_type: "CUSTOMER" | "SUPPLIER" | null;
}

/** A report row: values are pre-formatted strings (money as "1234.50"), numbers, or null. */
export type ReportRow = Record<string, string | number | boolean | null>;

export interface ReportSection {
  key: string;
  title: string;
  columns: ReportColumn[];
  rows: ReportRow[];
}

export interface ReportAppliedFilter {
  name: string;
  label: string;
  value: string;
}

export interface ReportResponse extends PaginatedResponse<ReportRow> {
  report: string;
  /** Totals over every matching row — never just the current page. */
  summary: Record<string, string | number | null>;
  sections: ReportSection[];
  applied_filters: ReportAppliedFilter[];
}

/** Query parameters: the report's declared filters plus page/page_size/ordering. */
export type ReportQueryParams = Record<string, string | number | undefined>;

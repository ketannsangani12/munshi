import type { ReactNode } from "react";
import { Link } from "react-router";

import { Badge } from "@/components/ui/badge";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { cn } from "@/lib/utils";
import type { ReportColumn, ReportRow } from "@/types/report";

import {
  formatReportValue,
  isNumericKind,
  REPORT_LINK_ROUTES,
  statusVariant,
} from "./report-format";

interface ReportTableProps {
  columns: ReportColumn[];
  rows: ReportRow[];
  /** Called for `FILTER:<param>` links — e.g. clicking a category narrows the report to it. */
  onFilter?: (param: string, value: string) => void;
  /** Renders a trailing "Actions" cell per row (e.g. the Sales Report's invoice menu). */
  renderActions?: (row: ReportRow) => ReactNode;
}

/** A stable identity per row, so per-row UI state survives refetches and removals. */
function rowKey(row: ReportRow, index: number): string {
  const id = row.id ?? row.transaction_id;
  return id === null || id === undefined ? `row-${index}` : `${row.transaction_type ?? ""}-${id}`;
}

/**
 * The one table every report (and every report section) renders with,
 * driven by the backend's column definitions. Read-only: links go to the
 * source documents, which remain the only place to change anything.
 */
export function ReportTable({ columns, rows, onFilter, renderActions }: ReportTableProps) {
  const visible = columns.filter((column) => !column.export_only);

  return (
    <div className="overflow-x-auto rounded-lg border">
      <Table className="min-w-[640px]">
        <TableHeader>
          <TableRow>
            {visible.map((column) => (
              <TableHead
                key={column.key}
                className={cn("whitespace-normal", isNumericKind(column.kind) && "text-right")}
              >
                {column.label}
              </TableHead>
            ))}
            {renderActions && (
              <TableHead className="bg-background sticky right-0 border-l text-right">
                Actions
              </TableHead>
            )}
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map((row, index) => (
            <TableRow key={rowKey(row, index)}>
              {visible.map((column) => (
                <TableCell
                  key={column.key}
                  className={cn(
                    isNumericKind(column.kind) && "text-right tabular-nums",
                    column.kind === "text" ? "whitespace-normal" : "whitespace-nowrap",
                  )}
                >
                  <ReportCell column={column} row={row} onFilter={onFilter} />
                </TableCell>
              ))}
              {renderActions && (
                <TableCell className="bg-background sticky right-0 border-l text-right">
                  {renderActions(row)}
                </TableCell>
              )}
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}

function ReportCell({
  column,
  row,
  onFilter,
}: {
  column: ReportColumn;
  row: ReportRow;
  onFilter?: (param: string, value: string) => void;
}) {
  const value = row[column.key];

  if (column.kind === "status") {
    if (value === null || value === undefined || value === "") return <>—</>;
    return (
      <Badge variant={statusVariant(value)}>{String(row[`${column.key}_label`] ?? value)}</Badge>
    );
  }

  const text = formatReportValue(column.kind, value);
  const linkType = column.link_type_key
    ? String(row[column.link_type_key] ?? "")
    : column.link_type;
  const linkId = column.link_id_key ? row[column.link_id_key] : null;
  if (!linkType || linkId === null || linkId === undefined || text === "—") {
    return <>{text}</>;
  }

  if (linkType.startsWith("FILTER:") && onFilter) {
    return (
      <button
        type="button"
        className="text-primary hover:underline"
        onClick={() => onFilter(linkType.slice("FILTER:".length), String(linkId))}
      >
        {text}
      </button>
    );
  }

  const route = REPORT_LINK_ROUTES[linkType]?.(Number(linkId));
  return route ? (
    <Link to={route} className="text-primary font-medium hover:underline">
      {text}
    </Link>
  ) : (
    <>{text}</>
  );
}

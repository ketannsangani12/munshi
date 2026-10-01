import { Link } from "react-router";

import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { TRANSACTION_DETAIL_ROUTES, type BankAccountTransaction } from "@/types/bankAccount";

import { BankTransactionTypeBadge } from "./BankTransactionTypeBadge";

function formatCurrency(amount: string): string {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
  }).format(Number(amount));
}

function formatDateOnly(iso: string): string {
  return new Intl.DateTimeFormat("en-IN", { dateStyle: "medium" }).format(new Date(iso));
}

interface BankLedgerTableProps {
  rows: BankAccountTransaction[];
  /** Hide the Party/Description columns for a compact preview (e.g. Account Detail). */
  compact?: boolean;
}

/**
 * The one ledger table, shared by the Bank Ledger page and the Account
 * Detail preview so the two can never render transactions differently.
 * Read-only by design: rows link to their source Payment In/Out/Expense,
 * which remain the only place to change a money movement.
 */
export function BankLedgerTable({ rows, compact = false }: BankLedgerTableProps) {
  return (
    <div className="overflow-x-auto rounded-lg border">
      <Table className={compact ? "min-w-[640px]" : "min-w-[880px]"}>
        <TableHeader>
          <TableRow>
            <TableHead>Date</TableHead>
            <TableHead>Transaction</TableHead>
            <TableHead>Reference</TableHead>
            {!compact && <TableHead>Party / Description</TableHead>}
            <TableHead className="text-right">Money In</TableHead>
            <TableHead className="text-right">Money Out</TableHead>
            <TableHead className="text-right">Balance</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map((row) => {
            const route =
              row.reference_id !== null
                ? TRANSACTION_DETAIL_ROUTES[row.reference_type]?.(row.reference_id)
                : undefined;
            return (
              <TableRow key={row.id}>
                <TableCell className="whitespace-nowrap">
                  {row.transaction_date ? formatDateOnly(row.transaction_date) : "—"}
                </TableCell>
                <TableCell>
                  <BankTransactionTypeBadge type={row.transaction_type} />
                </TableCell>
                <TableCell className="font-medium whitespace-nowrap">
                  {route ? (
                    <Link to={route} className="text-primary hover:underline">
                      {row.transaction_number}
                    </Link>
                  ) : (
                    row.transaction_number || "—"
                  )}
                </TableCell>
                {!compact && (
                  <TableCell>
                    {row.party_name && <div className="font-medium">{row.party_name}</div>}
                    <div className="text-muted-foreground text-xs">{row.description}</div>
                  </TableCell>
                )}
                <TableCell className="text-right whitespace-nowrap">
                  {Number(row.money_in) > 0 ? formatCurrency(row.money_in) : "—"}
                </TableCell>
                <TableCell className="text-right whitespace-nowrap">
                  {Number(row.money_out) > 0 ? formatCurrency(row.money_out) : "—"}
                </TableCell>
                <TableCell className="text-right font-medium whitespace-nowrap">
                  {formatCurrency(row.balance)}
                </TableCell>
              </TableRow>
            );
          })}
        </TableBody>
      </Table>
    </div>
  );
}

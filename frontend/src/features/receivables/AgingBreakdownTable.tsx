import { Table, TableBody, TableCell, TableRow } from "@/components/ui/table";
import { AGING_BUCKET_LABELS, OVERDUE_BUCKETS, type AgingBucket } from "@/types/receivablePayable";

interface AgingBreakdownTableProps {
  notDue: string;
  dueToday: string;
  buckets: Record<AgingBucket, string>;
  total: string;
}

function formatCurrency(amount: string): string {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
  }).format(Number(amount));
}

/**
 * Spec §17/§18's "Aging Breakdown" block — Not Due / Due Today / each of
 * the five overdue buckets, then a reconciling Total row. Shared by both
 * the customer (Receivable) and supplier (Payable) detail pages, since
 * the shape is identical either way.
 */
export function AgingBreakdownTable({ notDue, dueToday, buckets, total }: AgingBreakdownTableProps) {
  return (
    <Table>
      <TableBody>
        <TableRow>
          <TableCell>{AGING_BUCKET_LABELS.NOT_DUE}</TableCell>
          <TableCell className="text-right">{formatCurrency(notDue)}</TableCell>
        </TableRow>
        <TableRow>
          <TableCell>{AGING_BUCKET_LABELS.DUE_TODAY}</TableCell>
          <TableCell className="text-right">{formatCurrency(dueToday)}</TableCell>
        </TableRow>
        {OVERDUE_BUCKETS.map((bucket) => (
          <TableRow key={bucket}>
            <TableCell>{AGING_BUCKET_LABELS[bucket]}</TableCell>
            <TableCell className="text-right">{formatCurrency(buckets[bucket])}</TableCell>
          </TableRow>
        ))}
        <TableRow className="border-t font-semibold">
          <TableCell>Total</TableCell>
          <TableCell className="text-right">{formatCurrency(total)}</TableCell>
        </TableRow>
      </TableBody>
    </Table>
  );
}

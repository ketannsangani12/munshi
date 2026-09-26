import { Card, CardContent } from "@/components/ui/card";

function formatCurrency(amount: string): string {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
  }).format(Number(amount));
}

interface AgingSummaryCardsProps {
  totalLabel: string;
  total: string;
  notDue: string;
  dueToday: string;
  overdue: string;
  /** Shown as a fifth card on the company-wide dashboards (spec §6/§7); omitted on a single party's detail page. */
  partiesWithOutstanding?: { label: string; count: number };
}

/**
 * The "Total / Not Due / Due Today / Overdue" summary card row, shared by
 * the Receivables dashboard, Payables dashboard, and both party detail
 * pages (spec §6/§7/§17/§18) — one component so the four pages can never
 * drift into showing this differently.
 */
export function AgingSummaryCards({
  totalLabel,
  total,
  notDue,
  dueToday,
  overdue,
  partiesWithOutstanding,
}: AgingSummaryCardsProps) {
  return (
    <div className={`grid gap-4 sm:grid-cols-2 ${partiesWithOutstanding ? "lg:grid-cols-5" : "lg:grid-cols-4"}`}>
      <Card>
        <CardContent className="pt-6">
          <p className="text-muted-foreground text-xs">{totalLabel}</p>
          <p className="text-xl font-semibold">{formatCurrency(total)}</p>
        </CardContent>
      </Card>
      <Card>
        <CardContent className="pt-6">
          <p className="text-muted-foreground text-xs">Not Due</p>
          <p className="text-xl font-semibold">{formatCurrency(notDue)}</p>
        </CardContent>
      </Card>
      <Card>
        <CardContent className="pt-6">
          <p className="text-muted-foreground text-xs">Due Today</p>
          <p className="text-xl font-semibold">{formatCurrency(dueToday)}</p>
        </CardContent>
      </Card>
      <Card>
        <CardContent className="pt-6">
          <p className="text-muted-foreground text-xs">Overdue</p>
          <p className="text-destructive text-xl font-semibold">{formatCurrency(overdue)}</p>
        </CardContent>
      </Card>
      {partiesWithOutstanding && (
        <Card>
          <CardContent className="pt-6">
            <p className="text-muted-foreground text-xs">{partiesWithOutstanding.label}</p>
            <p className="text-xl font-semibold">{partiesWithOutstanding.count}</p>
          </CardContent>
        </Card>
      )}
    </div>
  );
}

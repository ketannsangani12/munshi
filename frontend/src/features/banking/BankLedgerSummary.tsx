import { Card, CardContent } from "@/components/ui/card";
import type { BankAccountSummary } from "@/types/bankAccount";

function formatCurrency(amount: string): string {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
  }).format(Number(amount));
}

/** Opening / Money In / Money Out / Closing for the whole selected range — never just one page. */
export function BankLedgerSummary({ summary }: { summary: BankAccountSummary }) {
  const cards = [
    { label: "Opening Balance", value: summary.opening_balance, className: "" },
    { label: "Money In", value: summary.total_money_in, className: "text-success" },
    { label: "Money Out", value: summary.total_money_out, className: "text-destructive" },
    { label: "Closing Balance", value: summary.closing_balance, className: "" },
  ];
  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
      {cards.map((card) => (
        <Card key={card.label}>
          <CardContent className="pt-6">
            <p className="text-muted-foreground text-xs">{card.label}</p>
            <p className={`text-xl font-semibold ${card.className}`}>
              {formatCurrency(card.value)}
            </p>
          </CardContent>
        </Card>
      ))}
    </div>
  );
}

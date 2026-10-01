import { useQuery } from "@tanstack/react-query";
import {
  BookOpenCheck,
  CalendarDays,
  Clock,
  Hourglass,
  Landmark,
  List,
  type LucideIcon,
  Package,
  Percent,
  Receipt,
  ShoppingCart,
  TrendingUp,
  Wallet,
  BadgeIndianRupee,
} from "lucide-react";
import { Link } from "react-router";

import { ErrorState } from "@/components/common/ErrorState";
import { PageHeader } from "@/components/common/PageHeader";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { toApiError } from "@/services/apiClient";
import { listReports } from "@/services/reportService";

const GROUPS: { title: string; slugs: string[] }[] = [
  { title: "Sales & Purchase", slugs: ["sales", "purchases", "tax"] },
  { title: "Transactions", slugs: ["day-book", "all-transactions"] },
  { title: "Payments & Expenses", slugs: ["payment-in", "payment-out", "expenses"] },
  { title: "Outstanding", slugs: ["sale-aging", "purchase-aging"] },
  { title: "Bank & Stock", slugs: ["bank-cash", "stock"] },
];

const ICONS: Record<string, LucideIcon> = {
  sales: TrendingUp,
  purchases: ShoppingCart,
  tax: Percent,
  "day-book": CalendarDays,
  "all-transactions": List,
  "payment-in": Wallet,
  "payment-out": BadgeIndianRupee,
  expenses: Receipt,
  "sale-aging": Clock,
  "purchase-aging": Hourglass,
  "bank-cash": Landmark,
  stock: Package,
};

export default function ReportsPage() {
  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["reports", "catalog"],
    queryFn: listReports,
    staleTime: Infinity,
  });

  return (
    <div className="space-y-6">
      <PageHeader
        title="Reports"
        description="Read-only summaries built from your invoices, bills, payments, expenses, bank accounts and stock."
      />

      {isLoading ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {Array.from({ length: 6 }).map((_, index) => (
            <Skeleton key={index} className="h-24" />
          ))}
        </div>
      ) : isError ? (
        <ErrorState message={toApiError(error).message} onRetry={() => void refetch()} />
      ) : (
        GROUPS.map((group) => {
          const reports = group.slugs
            .map((slug) => data?.find((report) => report.slug === slug))
            .filter((report) => report !== undefined);
          if (reports.length === 0) return null;
          return (
            <section key={group.title} className="space-y-3">
              <h2 className="text-muted-foreground text-xs font-medium tracking-wider uppercase">
                {group.title}
              </h2>
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                {reports.map((report) => {
                  const Icon = ICONS[report.slug] ?? BookOpenCheck;
                  return (
                    <Link key={report.slug} to={`/reports/${report.slug}`} className="group">
                      <Card className="group-hover:border-primary h-full transition-colors">
                        <CardContent className="flex gap-3 p-4">
                          <span className="bg-primary/10 text-primary flex size-9 shrink-0 items-center justify-center rounded-lg">
                            <Icon className="size-4" />
                          </span>
                          <div className="min-w-0">
                            <p className="text-sm font-semibold">{report.title}</p>
                            <p className="text-muted-foreground mt-0.5 text-xs">
                              {report.description}
                            </p>
                          </div>
                        </CardContent>
                      </Card>
                    </Link>
                  );
                })}
              </div>
            </section>
          );
        })
      )}
    </div>
  );
}

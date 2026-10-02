import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  CalendarDays,
  HandCoins,
  Landmark,
  PackageCheck,
  ShoppingCart,
  TrendingUp,
  Wallet,
} from "lucide-react";
import { Link } from "react-router";

import { ErrorState } from "@/components/common/ErrorState";
import { PageHeader } from "@/components/common/PageHeader";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { BarList } from "@/features/dashboard/BarList";
import { money, moneyWhole } from "@/features/dashboard/format";
import { StatTile } from "@/features/dashboard/StatTile";
import { TrendChart } from "@/features/dashboard/TrendChart";
import { REPORT_LINK_ROUTES } from "@/features/reports/report-format";
import { formatDate } from "@/lib/utils";
import { toApiError } from "@/services/apiClient";
import { getDashboard } from "@/services/dashboardService";

const MONTH_NAMES = [
  "January",
  "February",
  "March",
  "April",
  "May",
  "June",
  "July",
  "August",
  "September",
  "October",
  "November",
  "December",
];

/**
 * The business at a glance for the current financial year — every figure
 * comes from GET /api/reports/dashboard/, which uses the same rules as the
 * reports, and each tile links to the report behind it.
 */
export default function DashboardPage() {
  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["dashboard"],
    queryFn: getDashboard,
  });

  if (isLoading) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-10 w-64" />
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {Array.from({ length: 6 }).map((_, index) => (
            <Skeleton key={index} className="h-32" />
          ))}
        </div>
        <Skeleton className="h-80" />
      </div>
    );
  }
  if (isError || !data) {
    return <ErrorState message={toApiError(error).message} onRetry={() => void refetch()} />;
  }

  const { kpis } = data;
  const asOf = new Date(`${data.as_of}T00:00:00`);
  const thisMonth = MONTH_NAMES[asOf.getMonth()];
  const lastMonth = MONTH_NAMES[(asOf.getMonth() + 11) % 12];
  const netCashFlow = Number(kpis.money_in_fy) - Number(kpis.money_out_fy);
  const hasOverdue = Number(kpis.receivable_overdue) > 0;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Dashboard"
        description={`${data.financial_year.label} · ${formatDate(data.financial_year.start)} to ${formatDate(data.as_of)}`}
      />

      <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3" aria-label="Key figures">
        <StatTile
          label="Total Sales"
          value={moneyWhole(kpis.sales_fy)}
          icon={TrendingUp}
          detail={`${kpis.invoice_count_fy} invoices this financial year`}
          to="/reports/sales"
        />
        <StatTile
          label={`Sales in ${thisMonth}`}
          value={moneyWhole(kpis.sales_this_month)}
          icon={CalendarDays}
          detail={`${lastMonth}: ${moneyWhole(kpis.sales_last_month)}`}
          to="/reports/sales"
        />
        <StatTile
          label="Total Purchases"
          value={moneyWhole(kpis.purchases_fy)}
          icon={ShoppingCart}
          detail={`${thisMonth}: ${moneyWhole(kpis.purchases_this_month)} · ${lastMonth}: ${moneyWhole(kpis.purchases_last_month)}`}
          to="/reports/purchases"
        />
        <StatTile
          label="To Receive"
          value={moneyWhole(kpis.receivable)}
          icon={HandCoins}
          tone={hasOverdue ? "warning" : "default"}
          detail={hasOverdue ? `${moneyWhole(kpis.receivable_overdue)} overdue` : "Nothing overdue"}
          to="/reports/sale-aging"
        />
        <StatTile
          label="To Pay"
          value={moneyWhole(kpis.payable)}
          icon={Wallet}
          detail={
            Number(kpis.payable_overdue) > 0
              ? `${moneyWhole(kpis.payable_overdue)} overdue`
              : "Nothing overdue"
          }
          to="/reports/purchase-aging"
        />
        <StatTile
          label="Cash & Bank Balance"
          value={moneyWhole(kpis.cash_bank_balance)}
          icon={Landmark}
          detail={`Net cash flow this year: ${netCashFlow >= 0 ? "+" : "−"}${moneyWhole(Math.abs(netCashFlow))}`}
          to="/reports/bank-cash"
        />
      </section>

      <section className="grid gap-4 xl:grid-cols-3">
        <Card className="xl:col-span-2">
          <CardHeader>
            <CardTitle>Sales vs Purchases</CardTitle>
            <CardDescription>
              Monthly invoice and bill totals, {data.financial_year.label}
            </CardDescription>
          </CardHeader>
          <CardContent>
            <TrendChart
              rows={data.monthly}
              kind="columns"
              title="Monthly sales and purchases"
              series={[
                { key: "sales", label: "Sales", color: "var(--chart-1)" },
                { key: "purchases", label: "Purchases", color: "var(--chart-2)" },
              ]}
            />
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Receivables by Age</CardTitle>
            <CardDescription>
              {moneyWhole(kpis.receivable)} outstanding from customers
            </CardDescription>
          </CardHeader>
          <CardContent>
            {Number(kpis.receivable) > 0 ? (
              <BarList
                items={data.receivable_aging
                  .filter((bucket) => Number(bucket.amount) > 0)
                  .map((bucket) => ({
                    key: bucket.key,
                    label: bucket.label,
                    value: Number(bucket.amount),
                  }))}
              />
            ) : (
              <p className="text-muted-foreground text-sm">Every invoice is fully paid.</p>
            )}
            <Link
              to="/reports/sale-aging"
              className="text-primary mt-4 inline-block text-sm hover:underline"
            >
              Open Sale Aging
            </Link>
          </CardContent>
        </Card>
      </section>

      <section className="grid gap-4 xl:grid-cols-3">
        <Card className="xl:col-span-2">
          <CardHeader>
            <CardTitle>Money In vs Money Out</CardTitle>
            <CardDescription>
              Payments received from customers vs payments to suppliers and expenses
            </CardDescription>
          </CardHeader>
          <CardContent>
            <TrendChart
              rows={data.monthly}
              kind="lines"
              title="Monthly money received and money paid"
              series={[
                { key: "money_in", label: "Money In", color: "var(--chart-1)" },
                { key: "money_out", label: "Money Out", color: "var(--chart-2)" },
              ]}
            />
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Top Customers</CardTitle>
            <CardDescription>By sales this financial year</CardDescription>
          </CardHeader>
          <CardContent>
            {data.top_customers.length ? (
              <BarList
                items={data.top_customers.map((customer) => ({
                  key: String(customer.party_id),
                  label: (
                    <Link to={`/parties/${customer.party_id}`} className="hover:underline">
                      {customer.name}
                    </Link>
                  ),
                  value: Number(customer.sales),
                  hint: `${customer.invoices} invoice${customer.invoices === 1 ? "" : "s"}`,
                }))}
              />
            ) : (
              <p className="text-muted-foreground text-sm">No sales yet this financial year.</p>
            )}
          </CardContent>
        </Card>
      </section>

      <section className="grid gap-4 xl:grid-cols-3">
        <Card className="xl:col-span-2">
          <CardHeader className="flex-row items-center justify-between">
            <div className="space-y-1.5">
              <CardTitle>Recent Transactions</CardTitle>
              <CardDescription>The latest finalized sales, purchases and payments</CardDescription>
            </div>
            <Link to="/reports/all-transactions" className="text-primary text-sm hover:underline">
              View all
            </Link>
          </CardHeader>
          <CardContent>
            {data.recent_transactions.length ? (
              <ul className="divide-y">
                {data.recent_transactions.map((row) => {
                  const route = REPORT_LINK_ROUTES[String(row.transaction_type)]?.(
                    Number(row.transaction_id),
                  );
                  return (
                    <li
                      key={`${row.transaction_type}-${row.transaction_id}`}
                      className="flex items-center justify-between gap-4 py-2.5 text-sm"
                    >
                      <div className="min-w-0">
                        <p className="text-foreground truncate">
                          {route ? (
                            <Link to={route} className="text-primary font-medium hover:underline">
                              {row.transaction_number}
                            </Link>
                          ) : (
                            row.transaction_number
                          )}{" "}
                          <span className="text-muted-foreground">· {row.party_name}</span>
                        </p>
                        <p className="text-muted-foreground text-xs">
                          {row.transaction_type_label} · {formatDate(String(row.date))}
                        </p>
                      </div>
                      <span className="text-foreground shrink-0 font-medium tabular-nums">
                        {money(String(row.amount))}
                      </span>
                    </li>
                  );
                })}
              </ul>
            ) : (
              <p className="text-muted-foreground text-sm">No transactions yet.</p>
            )}
          </CardContent>
        </Card>

        <div className="space-y-4">
          <Card>
            <CardHeader>
              <CardTitle>Cash & Bank</CardTitle>
              <CardDescription>Current balance per account</CardDescription>
            </CardHeader>
            <CardContent className="space-y-2">
              {data.accounts.length ? (
                data.accounts.map((account) => (
                  <Link
                    key={account.id}
                    to={`/banking/accounts/${account.id}`}
                    className="hover:bg-muted flex items-center justify-between gap-3 rounded-md px-2 py-1.5 text-sm"
                  >
                    <span className="inline-flex min-w-0 items-center gap-2">
                      <Badge variant="outline">
                        {account.account_type === "BANK" ? "Bank" : "Cash"}
                      </Badge>
                      <span className="truncate">{account.name}</span>
                    </span>
                    <span className="shrink-0 font-medium tabular-nums">
                      {money(account.balance)}
                    </span>
                  </Link>
                ))
              ) : (
                <p className="text-muted-foreground text-sm">No bank or cash accounts yet.</p>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Stock Alerts</CardTitle>
              <CardDescription>Items at or below their minimum level</CardDescription>
            </CardHeader>
            <CardContent>
              {data.low_stock.length ? (
                <ul className="space-y-2 text-sm">
                  {data.low_stock.map((item) => (
                    <li key={item.id} className="flex items-center justify-between gap-3">
                      <Link
                        to={`/inventory/${item.id}`}
                        className="min-w-0 truncate hover:underline"
                      >
                        {item.name}
                      </Link>
                      <span className="inline-flex shrink-0 items-center gap-2">
                        <span className="text-muted-foreground tabular-nums">
                          {Number(item.current_stock)} {item.unit}
                        </span>
                        <Badge variant={item.status === "OUT_OF_STOCK" ? "destructive" : "warning"}>
                          <AlertTriangle className="size-3" aria-hidden />
                          {item.status === "OUT_OF_STOCK" ? "Out" : "Low"}
                        </Badge>
                      </span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-muted-foreground inline-flex items-center gap-2 text-sm">
                  <PackageCheck className="text-success size-4" aria-hidden />
                  All items are above their minimum stock level.
                </p>
              )}
            </CardContent>
          </Card>
        </div>
      </section>
    </div>
  );
}

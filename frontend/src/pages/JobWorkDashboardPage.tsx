import { useQuery } from "@tanstack/react-query";
import { CheckCircle2, ClipboardList, Factory, PackageCheck, RefreshCw, Truck } from "lucide-react";
import { useMemo, useState } from "react";
import type { ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { PageHeader } from "@/components/common/PageHeader";
import { PeriodFilter } from "@/components/common/PeriodFilter";
import { PartySelect } from "@/features/parties/PartySelect";
import { jobWorkToday } from "@/features/job-work/entry-schema";
import { StatTile } from "@/features/dashboard/StatTile";
import { getJobWorkDashboard, jobWorkDashboardKeys } from "@/services/jobWorkDashboardService";
import { toApiError } from "@/services/apiClient";

const qty = (value: unknown) =>
  Number(value ?? 0).toLocaleString(undefined, { maximumFractionDigits: 3 });

function Section({
  title,
  children,
  action,
}: {
  title: string;
  children: ReactNode;
  action?: ReactNode;
}) {
  return (
    <Card>
      <CardHeader className="flex-row items-center justify-between space-y-0">
        <CardTitle>{title}</CardTitle>
        {action}
      </CardHeader>
      <CardContent>{children}</CardContent>
    </Card>
  );
}
function Empty({ children }: { children: ReactNode }) {
  return <p className="text-muted-foreground py-5 text-center text-sm">{children}</p>;
}
export default function JobWorkDashboardPage() {
  const [dates, setDates] = useState<[string, string]>(() => {
    const today = jobWorkToday();
    return [today, today];
  });
  const [party, setParty] = useState<number | null>(null);
  const params = useMemo(
    () => ({
      ...(dates[0] && dates[1] ? { start_date: dates[0], end_date: dates[1] } : {}),
      ...(party ? { party } : {}),
    }),
    [dates, party],
  );
  const query = useQuery({
    queryKey: jobWorkDashboardKeys.detail(params),
    queryFn: () => getJobWorkDashboard(params),
  });
  const data = query.data;
  const error = query.error ? toApiError(query.error) : null;
  const tile = (label: string, value: number, icon: typeof Factory, to?: string) => (
    <StatTile label={label} value={value.toLocaleString()} icon={icon} to={to} />
  );
  return (
    <div className="space-y-6">
      <PageHeader
        title="Job Work Dashboard"
        description="Current production and dispatch status for your embroidery unit."
      />
      <Card>
        <CardContent className="grid items-end gap-4 p-4 sm:grid-cols-2 lg:grid-cols-[minmax(0,1fr)_minmax(14rem,1fr)_auto]">
          <div>
            <Label>Activity period</Label>
            <div className="mt-1">
              <PeriodFilter
                fromDate={dates[0]}
                toDate={dates[1]}
                allLabel="All Activity"
                onChange={(start, end) => setDates([start, end])}
              />
            </div>
          </div>
          <div>
            <Label>Party</Label>
            <div className="mt-1">
              <PartySelect
                value={party}
                onChange={(value) => setParty(value)}
                placeholder="All parties"
              />
            </div>
          </div>
          <div className="flex items-end sm:col-span-2 sm:justify-end lg:col-span-1">
            <Button
              variant="outline"
              onClick={() => void query.refetch()}
              disabled={query.isFetching}
            >
              <RefreshCw className={query.isFetching ? "animate-spin" : ""} /> Refresh
            </Button>
          </div>
        </CardContent>
      </Card>
      {query.isPending ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {Array.from({ length: 6 }, (_, i) => (
            <Card key={i} className="h-28 animate-pulse" />
          ))}
        </div>
      ) : error ? (
        <Card>
          <CardContent className="text-destructive p-6">
            Could not load Job Work dashboard: {error.message}
          </CardContent>
        </Card>
      ) : (
        data && (
          <>
            <div>
              <h2 className="mb-3 text-lg font-semibold">Current Status</h2>
              <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-6">
                {tile(
                  "Active Job Works",
                  data.current.active_job_works,
                  ClipboardList,
                  "/job-work/entries",
                )}
                {tile(
                  "Pending Assignment",
                  data.current.pending_assignment,
                  ClipboardList,
                  "/job-work/entries",
                )}
                {tile("In Production", data.current.in_production, Factory, "/job-work/entries")}
                {tile(
                  "Ready to Deliver",
                  data.current.ready_to_deliver,
                  PackageCheck,
                  "/job-work/entries?delivery_status=READY_TO_DELIVER",
                )}
                {tile(
                  "Partially Delivered",
                  data.current.partially_delivered,
                  Truck,
                  "/job-work/entries?delivery_status=PARTIALLY_DELIVERED",
                )}
                {tile(
                  "Fully Delivered (period)",
                  data.current.fully_delivered_period,
                  CheckCircle2,
                )}
              </div>
            </div>
            <div className="grid gap-4 xl:grid-cols-2">
              <Section title="Production Quantity · Current Open Work">
                {data.quantities.length ? (
                  <div className="overflow-x-auto">
                    <table className="w-full min-w-[700px] text-sm">
                      <thead>
                        <tr className="text-muted-foreground border-b text-left">
                          <th className="py-2">Unit</th>
                          {[
                            "Received",
                            "Assigned",
                            "Pending assign",
                            "Completed",
                            "In production",
                            "Ready",
                            "Delivered",
                            "Remaining delivery",
                          ].map((x) => (
                            <th key={x} className="px-2 py-2 text-right">
                              {x}
                            </th>
                          ))}
                        </tr>
                      </thead>
                      <tbody>
                        {data.quantities.map((r) => (
                          <tr className="border-b last:border-0" key={String(r.unit_id)}>
                            <td className="py-2">
                              {r.unit} ({r.symbol})
                            </td>
                            {[
                              "received",
                              "assigned",
                              "pending_assignment",
                              "completed",
                              "in_production",
                              "available_ready",
                              "delivered",
                              "remaining_delivery",
                            ].map((k) => (
                              <td key={k} className="px-2 py-2 text-right tabular-nums">
                                {qty(r[k])}
                              </td>
                            ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <Empty>No open Job Work quantities.</Empty>
                )}
              </Section>
              <Section
                title={`Selected Period Activity · ${dates[0] ? `${dates[0]} to ${dates[1]}` : "All dates"}`}
              >
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
                  {[
                    ["Job Works received", data.activity.job_works_received],
                    ["Received quantity", data.activity.received_quantity],
                    ["Production completed", data.activity.production_completed_quantity],
                    ["Delivery records", data.activity.delivery_records],
                    ["Delivered quantity", data.activity.delivered_quantity],
                    ["Fully delivered", data.activity.fully_delivered_job_works],
                  ].map(([k, v]) => (
                    <div key={String(k)} className="bg-muted/50 rounded-md p-3">
                      <p className="text-muted-foreground text-xs">{k}</p>
                      <p className="mt-1 text-lg font-semibold">{qty(v)}</p>
                    </div>
                  ))}
                </div>
              </Section>
            </div>
            <div className="grid gap-4 lg:grid-cols-2">
              <Section title="Machine Overview · Global">
                <div className="grid grid-cols-2 gap-2 text-sm sm:grid-cols-4">
                  {[
                    ["Active", data.machines.active],
                    ["In production", data.machines.in_production],
                    ["Assigned, not started", data.machines.assigned_not_started],
                    ["Available", data.machines.available],
                  ].map(([k, v]) => (
                    <div key={String(k)} className="bg-muted/50 rounded p-3">
                      <p className="text-muted-foreground">{k}</p>
                      <b>{v}</b>
                    </div>
                  ))}
                </div>
                <p className="text-muted-foreground mt-2 text-xs">
                  Resource totals are company-wide; the workload list follows the Party filter.
                </p>
                <Workload rows={data.machines.workload} />
              </Section>
              <Section title="Karigar Overview · Global">
                <div className="grid grid-cols-3 gap-2 text-sm">
                  {[
                    ["Active", data.karigars.active],
                    ["With assignments", data.karigars.with_assignments],
                    ["Without assignments", data.karigars.without_assignments],
                  ].map(([k, v]) => (
                    <div key={String(k)} className="bg-muted/50 rounded p-3">
                      <p className="text-muted-foreground">{k}</p>
                      <b>{v}</b>
                    </div>
                  ))}
                </div>
                <p className="text-muted-foreground mt-2 text-xs">
                  Resource totals are company-wide; workload follows the Party filter and includes
                  each active assignment.
                </p>
                <Workload rows={data.karigars.workload} />
              </Section>
            </div>
          </>
        )
      )}
    </div>
  );
}

function Workload({ rows }: { rows: Array<Record<string, string | number>> }) {
  return rows.length ? (
    <div className="mt-3 divide-y">
      {rows.map((row, index) => (
        <div className="py-2 text-sm" key={String(row.assignment_id ?? row.id ?? index)}>
          {Object.entries(row)
            .filter(([key]) => key !== "assignment_id" && key !== "id")
            .map(([key, value]) => (
              <span key={key} className="mr-3">
                <span className="text-muted-foreground">{key.replace(/_/g, " ")}: </span>
                {value}
              </span>
            ))}
        </div>
      ))}
    </div>
  ) : (
    <Empty>No active assignments.</Empty>
  );
}

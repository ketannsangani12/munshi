import { ArrowUpRight, Clock, Cpu, List, Pause, Plus } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Link } from "react-router";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { useAuth } from "@/features/auth/useAuth";
import { JobWorkMasterList, type JobWorkListConfig } from "@/features/job-work/JobWorkMasterList";
import { MachineJobWorkEntryDialog } from "@/features/job-work/MachineJobWorkEntryDialog";
import { canManageJobWorkProduction } from "@/features/job-work/assignment-rules";
import { jobWorkTimeZone } from "@/features/job-work/entry-schema";
import { entriesRoute } from "@/features/job-work/useJobWorkEntry";
import { formatReportValue } from "@/features/reports/report-format";
import { cn, formatDateTime } from "@/lib/utils";
import { listMachines, machineKeys, updateMachine } from "@/services/machineService";
import type { Machine } from "@/types/machine";

const machinesRoute = "/job-work/machines";

function MachineCard({
  machine,
  actions,
  onAddJobWork,
}: {
  machine: Machine;
  actions: ReactNode;
  onAddJobWork?: (machine: Machine) => void;
}) {
  const current = machine.current_assignment;
  const running = machine.production_status === "RUNNING";
  const pending = machine.pending_assignment_count;

  return (
    <Card className={cn("flex h-full flex-col overflow-hidden", running && "border-success/30")}>
      <CardHeader
        className={cn(
          "flex-row items-start justify-between gap-2 border-b p-4",
          running ? "border-success/15 bg-success/5" : "bg-muted/25",
        )}
      >
        <div className="flex min-w-0 items-start gap-3">
          <span
            className={cn(
              "flex size-10 shrink-0 items-center justify-center rounded-lg",
              running ? "bg-success/12 text-success" : "bg-muted text-muted-foreground",
            )}
          >
            <Cpu aria-hidden="true" className="size-5" />
          </span>
          <div className="min-w-0 space-y-1">
            <CardTitle className="text-lg leading-tight break-words">
              <Link to={`${machinesRoute}/${machine.id}`} className="hover:underline">
                {machine.machine_number}
              </Link>
            </CardTitle>
            {machine.machine_name && (
              <p className="text-muted-foreground text-sm break-words">{machine.machine_name}</p>
            )}
          </div>
        </div>
        {actions}
      </CardHeader>

      <CardContent className="flex flex-1 flex-col gap-4 p-4">
        <div className="flex flex-wrap items-center gap-2">
          <Badge
            variant="outline"
            className={cn(
              "gap-1.5",
              running
                ? "border-success/25 bg-success/10 text-success"
                : "bg-muted text-muted-foreground",
            )}
          >
            <span aria-hidden="true" className="size-1.5 rounded-full bg-current" />
            {running ? "Running" : "Idle"}
          </Badge>
          {!machine.is_active && <Badge variant="secondary">Inactive</Badge>}
        </div>
        {current ? (
          <dl className="[&_dt]:text-muted-foreground grid grid-cols-2 gap-3 text-sm [&_dd]:break-words [&_dt]:mb-0.5 [&_dt]:text-xs">
            <div className="bg-muted/50 col-span-2 rounded-md px-3 py-2.5">
              <dt>Running design</dt>
              <dd className="text-lg leading-tight font-semibold">{current.design_number}</dd>
            </div>
            <div className="border-primary/15 bg-primary/5 min-w-0 rounded-md border px-3 py-2">
              <dt>Challan number</dt>
              <dd className="text-base font-semibold tabular-nums">{current.challan_number}</dd>
            </div>
            <div className="border-primary/15 bg-primary/5 min-w-0 rounded-md border px-3 py-2">
              <dt>Karigar</dt>
              <dd className="text-base font-semibold">{current.karigar_name}</dd>
            </div>
            <div className="border-primary/15 bg-primary/5 min-w-0 rounded-md border px-3 py-2">
              <dt>Party</dt>
              <dd className="text-base font-semibold">{current.party_name}</dd>
            </div>
            <div className="border-primary/15 bg-primary/5 min-w-0 rounded-md border px-3 py-2">
              <dt>Assigned quantity</dt>
              <dd className="text-base font-semibold tabular-nums">
                {formatReportValue("quantity", current.assigned_quantity)} {current.unit_name}
              </dd>
            </div>
            <div className="col-span-2 flex items-start gap-2 border-t pt-3">
              <Clock aria-hidden="true" className="text-muted-foreground mt-0.5 size-4 shrink-0" />
              <div>
                <dt>Started at</dt>
                <dd>
                  <time dateTime={current.started_at}>
                    {formatDateTime(current.started_at, jobWorkTimeZone)}
                  </time>
                </dd>
              </div>
            </div>
          </dl>
        ) : (
          <div className="text-muted-foreground flex flex-1 flex-col items-center justify-center gap-2 rounded-lg border border-dashed px-3 py-6 text-center text-sm">
            <Pause aria-hidden="true" className="size-4" />
            <p>No job currently running.</p>
          </div>
        )}
      </CardContent>

      <CardFooter className="bg-muted/25 min-h-14 flex-wrap justify-between gap-2 border-t px-4 py-2">
        <span className="text-muted-foreground inline-flex items-center gap-1.5 text-sm tabular-nums">
          <List aria-hidden="true" className="size-4" />
          {pending} pending {pending === 1 ? "job" : "jobs"}
        </span>
        {current ? (
          <Button asChild size="sm">
            <Link to={`${entriesRoute}/${current.job_work_entry}#assignments`}>
              View job <ArrowUpRight />
            </Link>
          </Button>
        ) : onAddJobWork && machine.is_active && !running && pending === 0 ? (
          <Button size="sm" aria-haspopup="dialog" onClick={() => onAddJobWork(machine)}>
            <Plus /> Add Job Work
          </Button>
        ) : null}
      </CardFooter>
    </Card>
  );
}

const config: JobWorkListConfig<Machine> = {
  entity: "machine",
  title: "Machines",
  description: "Track what’s running on each embroidery machine.",
  route: machinesRoute,
  searchLabel: "Search by machine number or name",
  emptyDescription: "Add your first machine to start managing embroidery job work.",
  primary: { label: "Machine Number", value: (machine) => machine.machine_number },
  secondary: { label: "Machine Name", value: (machine) => machine.machine_name },
  keys: machineKeys,
  list: listMachines,
  updateStatus: (id, isActive) => updateMachine(id, { is_active: isActive }),
};

export default function MachinesPage() {
  const { user } = useAuth();
  const [selectedMachine, setSelectedMachine] = useState<Machine | null>(null);
  const canAddJobWork = canManageJobWorkProduction(user?.role);

  return (
    <>
      <JobWorkMasterList
        config={{
          ...config,
          renderCard: (machine, actions) => (
            <MachineCard
              machine={machine}
              actions={actions}
              onAddJobWork={canAddJobWork ? setSelectedMachine : undefined}
            />
          ),
        }}
      />
      {selectedMachine && (
        <MachineJobWorkEntryDialog
          machine={selectedMachine}
          onClose={() => setSelectedMachine(null)}
        />
      )}
    </>
  );
}

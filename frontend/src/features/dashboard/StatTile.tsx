import type { LucideIcon } from "lucide-react";
import { ArrowDownRight, ArrowUpRight } from "lucide-react";
import { Link } from "react-router";

import { Card, CardContent } from "@/components/ui/card";
import { cn } from "@/lib/utils";

interface StatTileProps {
  label: string;
  value: string;
  icon: LucideIcon;
  /** Secondary line under the value. */
  detail?: string;
  /** Signed % change vs a named period; ``upIsGood`` decides its colour. */
  delta?: { percent: number | null; versus: string; upIsGood?: boolean };
  /** Optional drill-down target (a report or list). */
  to?: string;
  tone?: "default" | "warning";
}

/** One KPI: label, value, optional delta and detail; links to its report. */
export function StatTile({
  label,
  value,
  icon: Icon,
  detail,
  delta,
  to,
  tone = "default",
}: StatTileProps) {
  const body = (
    <Card className={cn("h-full transition-colors", to && "hover:border-primary")}>
      <CardContent className="flex h-full flex-col gap-2 p-4">
        <div className="flex items-center justify-between gap-2">
          <p className="text-muted-foreground text-sm">{label}</p>
          <span
            className={cn(
              "flex size-8 items-center justify-center rounded-lg",
              tone === "warning" ? "bg-warning/15 text-warning" : "bg-primary/10 text-primary",
            )}
          >
            <Icon className="size-4" />
          </span>
        </div>
        <p className="text-foreground text-2xl font-semibold tracking-tight">{value}</p>
        {delta && <Delta {...delta} />}
        {detail && <p className="text-muted-foreground text-xs">{detail}</p>}
      </CardContent>
    </Card>
  );
  return to ? (
    <Link to={to} className="block h-full">
      {body}
    </Link>
  ) : (
    body
  );
}

function Delta({ percent, versus, upIsGood = true }: NonNullable<StatTileProps["delta"]>) {
  if (percent === null) {
    return <p className="text-muted-foreground text-xs">No figure for {versus} to compare</p>;
  }
  const up = percent >= 0;
  const good = up === upIsGood;
  const Arrow = up ? ArrowUpRight : ArrowDownRight;
  return (
    <p className="flex items-center gap-1 text-xs">
      <span
        className={cn(
          "inline-flex items-center font-medium",
          good ? "text-success" : "text-destructive",
        )}
      >
        <Arrow className="size-3.5" aria-hidden />
        {up ? "+" : "−"}
        {Math.abs(percent).toFixed(1)}%
      </span>
      <span className="text-muted-foreground">vs {versus}</span>
    </p>
  );
}

import type { ReactNode } from "react";

import { money } from "./format";

export interface BarListItem {
  key: string;
  label: ReactNode;
  value: number;
  /** Secondary text shown under the label (e.g. "3 invoices"). */
  hint?: string;
}

/**
 * Ranked horizontal bars, one series, single hue — magnitude only, so the
 * value sits as text at the bar's end and the bar is just the visual length.
 */
export function BarList({
  items,
  color = "var(--chart-1)",
}: {
  items: BarListItem[];
  color?: string;
}) {
  const max = Math.max(0, ...items.map((item) => item.value));
  return (
    <ul className="space-y-3">
      {items.map((item) => (
        <li key={item.key} className="space-y-1">
          <div className="flex items-baseline justify-between gap-3 text-sm">
            <span className="text-foreground min-w-0 truncate">{item.label}</span>
            <span className="text-foreground shrink-0 font-medium tabular-nums">
              {money(item.value)}
            </span>
          </div>
          <div className="bg-muted h-2 rounded-full" aria-hidden>
            {item.value > 0 && (
              <div
                className="h-2 rounded-full"
                style={{
                  width: `${Math.max(2, (item.value / (max || 1)) * 100)}%`,
                  background: color,
                }}
              />
            )}
          </div>
          {item.hint && <p className="text-muted-foreground text-xs">{item.hint}</p>}
        </li>
      ))}
    </ul>
  );
}

import { useLayoutEffect, useRef, useState } from "react";

import { money, moneyCompact, niceScale } from "./format";

export interface TrendSeries<Row> {
  key: keyof Row & string;
  label: string;
  /** A CSS colour token, e.g. "var(--chart-1)". */
  color: string;
}

interface TrendChartProps<Row extends { label: string }> {
  rows: Row[];
  series: TrendSeries<Row>[];
  kind: "columns" | "lines";
  /** Describes the chart for screen readers. */
  title: string;
  height?: number;
}

const MARGIN = { top: 12, right: 12, bottom: 28, left: 56 };
const BAR_MAX = 24;
const BAR_GAP = 2;
const RADIUS = 4;
const TOOLTIP_WIDTH = 216;

function useWidth<T extends HTMLElement>() {
  const ref = useRef<T>(null);
  const [width, setWidth] = useState(0);
  useLayoutEffect(() => {
    const element = ref.current;
    if (!element) return;
    const observer = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width));
    observer.observe(element);
    return () => observer.disconnect();
  }, []);
  return [ref, width] as const;
}

/** A column with a 4px rounded data-end and a square base on the baseline. */
function columnPath(x: number, y: number, width: number, height: number): string {
  if (height <= 0) return "";
  const r = Math.min(RADIUS, width / 2, height);
  return [
    `M${x},${y + height}`,
    `V${y + r}`,
    `Q${x},${y} ${x + r},${y}`,
    `H${x + width - r}`,
    `Q${x + width},${y} ${x + width},${y + r}`,
    `V${y + height}`,
    "Z",
  ].join(" ");
}

/**
 * Month-by-month comparison of up to two series — grouped columns or
 * lines on one shared ₹ axis (never two axes). Hover shows the month's
 * exact values; a data table is always available beneath.
 */
export function TrendChart<Row extends { label: string }>({
  rows,
  series,
  kind,
  title,
  height = 260,
}: TrendChartProps<Row>) {
  const [ref, width] = useWidth<HTMLDivElement>();
  const [active, setActive] = useState<number | null>(null);
  const [showTable, setShowTable] = useState(false);

  const value = (row: Row, key: string) => Number(row[key as keyof Row] ?? 0);
  const dataMax = Math.max(0, ...rows.flatMap((row) => series.map((s) => value(row, s.key))));
  const scale = niceScale(dataMax);
  const plotWidth = Math.max(0, width - MARGIN.left - MARGIN.right);
  const plotHeight = height - MARGIN.top - MARGIN.bottom;
  const band = rows.length ? plotWidth / rows.length : 0;
  const y = (v: number) => MARGIN.top + plotHeight - (v / scale.max) * plotHeight;
  const bandCenter = (index: number) => MARGIN.left + band * index + band / 2;
  const ticks = Array.from(
    { length: Math.round(scale.max / scale.step) + 1 },
    (_, i) => i * scale.step,
  );
  const barWidth = Math.min(
    BAR_MAX,
    Math.max(4, (band * 0.6 - BAR_GAP * (series.length - 1)) / series.length),
  );
  const groupWidth = barWidth * series.length + BAR_GAP * (series.length - 1);

  const onMove = (event: React.MouseEvent<SVGRectElement>) => {
    const box = event.currentTarget.getBoundingClientRect();
    const index = Math.floor((event.clientX - box.left) / band);
    setActive(index >= 0 && index < rows.length ? index : null);
  };

  const activeRow = active !== null ? rows[active] : null;
  const tooltipLeft =
    active !== null
      ? bandCenter(active) + band / 2 + 8 + TOOLTIP_WIDTH <= width
        ? bandCenter(active) + band / 2 + 8 // beside the hovered month, never on top of its marks
        : Math.max(0, bandCenter(active) - band / 2 - 8 - TOOLTIP_WIDTH)
      : 0;

  return (
    <div className="space-y-3">
      <div className="text-muted-foreground flex flex-wrap items-center gap-x-4 gap-y-1 text-xs">
        {series.map((s) => (
          <span key={s.key} className="inline-flex items-center gap-1.5">
            <span
              aria-hidden
              className={kind === "lines" ? "h-0.5 w-3.5 rounded-full" : "size-2.5 rounded-sm"}
              style={{ background: s.color }}
            />
            {s.label}
          </span>
        ))}
        <button
          type="button"
          onClick={() => setShowTable((open) => !open)}
          className="text-primary ml-auto text-xs font-medium hover:underline"
        >
          {showTable ? "Show chart" : "View as table"}
        </button>
      </div>

      {showTable ? (
        <div className="overflow-x-auto rounded-md border">
          <table className="w-full text-sm">
            <thead className="bg-muted/50 text-muted-foreground text-xs">
              <tr>
                <th className="px-3 py-2 text-left font-medium">Month</th>
                {series.map((s) => (
                  <th key={s.key} className="px-3 py-2 text-right font-medium">
                    {s.label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.label} className="border-t">
                  <td className="px-3 py-1.5">{row.label}</td>
                  {series.map((s) => (
                    <td key={s.key} className="px-3 py-1.5 text-right tabular-nums">
                      {money(value(row, s.key))}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div ref={ref} className="relative" style={{ height }}>
          {width > 0 && (
            <svg width={width} height={height} role="img" aria-label={title}>
              {/* Recessive hairline grid and clean ₹ ticks */}
              {ticks.map((tick) => (
                <g key={tick}>
                  <line
                    x1={MARGIN.left}
                    x2={width - MARGIN.right}
                    y1={y(tick)}
                    y2={y(tick)}
                    stroke={tick === 0 ? "var(--chart-axis)" : "var(--chart-grid)"}
                    strokeWidth={1}
                    shapeRendering="crispEdges"
                  />
                  <text
                    x={MARGIN.left - 8}
                    y={y(tick)}
                    textAnchor="end"
                    dominantBaseline="middle"
                    className="fill-muted-foreground text-[11px] tabular-nums"
                  >
                    {moneyCompact(tick)}
                  </text>
                </g>
              ))}

              {active !== null && (
                <rect
                  x={MARGIN.left + band * active}
                  y={MARGIN.top}
                  width={band}
                  height={plotHeight}
                  className="fill-muted/60"
                />
              )}

              {rows.map((row, index) =>
                // Narrow bands drop the year ("Apr 26" -> "Apr"); very narrow
                // ones label every other month. Labels never overlap.
                band < 26 && index % 2 === 1 ? null : (
                  <text
                    key={row.label}
                    x={bandCenter(index)}
                    y={height - 8}
                    textAnchor="middle"
                    className="fill-muted-foreground text-[11px]"
                  >
                    {band < 52 ? row.label.split(" ")[0] : row.label}
                  </text>
                ),
              )}

              {kind === "columns"
                ? rows.map((row, index) =>
                    series.map((s, seriesIndex) => {
                      const v = value(row, s.key);
                      const x =
                        bandCenter(index) - groupWidth / 2 + seriesIndex * (barWidth + BAR_GAP);
                      return (
                        <path
                          key={`${row.label}-${s.key}`}
                          d={columnPath(x, y(v), barWidth, y(0) - y(v))}
                          fill={s.color}
                        />
                      );
                    }),
                  )
                : series.map((s) => {
                    const points = rows.map((row, index) => [
                      bandCenter(index),
                      y(value(row, s.key)),
                    ]);
                    return (
                      <g key={s.key}>
                        <polyline
                          points={points.map((p) => p.join(",")).join(" ")}
                          fill="none"
                          stroke={s.color}
                          strokeWidth={2}
                          strokeLinejoin="round"
                          strokeLinecap="round"
                        />
                        {points.map(([cx, cy], index) =>
                          index === active || index === points.length - 1 ? (
                            <circle
                              key={index}
                              cx={cx}
                              cy={cy}
                              r={4}
                              fill={s.color}
                              stroke="var(--card)"
                              strokeWidth={2}
                            />
                          ) : null,
                        )}
                      </g>
                    );
                  })}

              {/* One hit area for the whole plot: hover anywhere in a month's band. */}
              <rect
                x={MARGIN.left}
                y={MARGIN.top}
                width={plotWidth}
                height={plotHeight}
                fill="transparent"
                onMouseMove={onMove}
                onMouseLeave={() => setActive(null)}
              />
            </svg>
          )}

          {activeRow && (
            <div
              role="status"
              className="bg-popover pointer-events-none absolute top-2 z-10 rounded-md border px-3 py-2 text-xs whitespace-nowrap shadow-md"
              style={{ left: tooltipLeft, width: TOOLTIP_WIDTH }}
            >
              <p className="text-foreground mb-1 font-semibold">{activeRow.label}</p>
              {series.map((s) => (
                <div key={s.key} className="flex items-center justify-between gap-3">
                  <span className="text-muted-foreground inline-flex items-center gap-1.5">
                    <span
                      aria-hidden
                      className="size-2 rounded-sm"
                      style={{ background: s.color }}
                    />
                    {s.label}
                  </span>
                  <span className="text-foreground font-medium tabular-nums">
                    {money(value(activeRow, s.key))}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

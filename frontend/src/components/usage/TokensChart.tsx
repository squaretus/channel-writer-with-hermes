import { useMemo } from "react";
import { Area, AreaChart, CartesianGrid, XAxis, YAxis } from "recharts";

import { formatBucket, NUM_COMPACT } from "@/lib/format";
import type { LlmUsageResponse } from "@/lib/types";
import {
  type ChartConfig,
  ChartContainer,
  ChartLegend,
  ChartLegendContent,
  ChartTooltip,
  ChartTooltipContent,
} from "@/components/ui/chart";

/** «Токены по времени»: stacked area с градиентом (shadcn Charts / Recharts) — плавная кривая с
 * заливкой в прозрачность читается на 2-7 точках, где бары выглядели пусто (стиль Monthly Earnings
 * из Modernize; решение владельца 09.07.2026). */
export function TokensChart({
  data,
  colorOf,
  reducedMotion,
}: {
  data: LlmUsageResponse;
  colorOf: (label: string) => string;
  reducedMotion: boolean;
}) {
  const { rows, keys, config } = useMemo(() => {
    const buckets = [...new Set(data.timeline.map((p) => p.ts))].sort();
    const labels = [...new Set(data.timeline.map((p) => p.label))];
    // Ключи серий — санитизированные (label провайдера идёт в имя CSS-переменной --color-<key>).
    const keyOf = new Map(labels.map((label, i) => [label, `p${i}`]));
    const byKey = new Map(data.timeline.map((p) => [`${p.label}|${p.ts}`, p.total_tokens]));
    return {
      rows: buckets.map((ts) => ({
        ts,
        ...Object.fromEntries(
          labels.map((label) => [keyOf.get(label), byKey.get(`${label}|${ts}`) ?? 0]),
        ),
      })),
      keys: labels.map((label) => keyOf.get(label)!),
      config: Object.fromEntries(
        labels.map((label) => [keyOf.get(label), { label, color: colorOf(label) }]),
      ) satisfies ChartConfig,
    };
  }, [data, colorOf]);

  return (
    <div className="rounded-xl border border-border-subtle bg-bg-secondary p-4 lg:col-span-2">
      <div className="flex items-baseline justify-between gap-2">
        <h2 className="font-display text-sm font-semibold text-text-primary">Токены по времени</h2>
        <span className="text-xs text-text-tertiary">
          {data.bucket === "hour" ? "по часам" : "по дням"}
        </span>
      </div>
      <div className="mt-3 h-72">
        {rows.length === 0 ? (
          <p className="grid h-full place-items-center text-xs text-text-tertiary">
            Нет точек за период
          </p>
        ) : (
          <ChartContainer config={config} className="h-full w-full">
            <AreaChart data={rows} margin={{ top: 4, right: 8, left: 0, bottom: 0 }}>
              <defs>
                {keys.map((k) => (
                  <linearGradient key={k} id={`fill-${k}`} x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor={`var(--color-${k})`} stopOpacity={0.45} />
                    <stop offset="95%" stopColor={`var(--color-${k})`} stopOpacity={0.03} />
                  </linearGradient>
                ))}
              </defs>
              <CartesianGrid vertical={false} strokeDasharray="4" stroke="#232b3b" />
              <XAxis
                dataKey="ts"
                tickFormatter={(ts: string) => formatBucket(ts, data.bucket)}
                tickLine={false}
                axisLine={false}
                tickMargin={8}
                tick={{ fontSize: 11 }}
              />
              <YAxis
                tickFormatter={(v: number) => NUM_COMPACT.format(Math.round(v))}
                tickLine={false}
                axisLine={false}
                width={64}
                tick={{ fontSize: 11 }}
              />
              <ChartTooltip
                content={
                  <ChartTooltipContent
                    labelFormatter={(_, payload) =>
                      formatBucket(String(payload?.[0]?.payload?.ts ?? ""), data.bucket)
                    }
                  />
                }
              />
              <ChartLegend verticalAlign="top" content={<ChartLegendContent />} />
              {keys.map((k) => (
                <Area
                  key={k}
                  dataKey={k}
                  type="monotone"
                  stackId="a"
                  stroke={`var(--color-${k})`}
                  strokeWidth={2}
                  fill={`url(#fill-${k})`}
                  // Единственный бакет: линию из одной точки не нарисовать — показываем точки явно.
                  dot={rows.length === 1 ? { r: 4, strokeWidth: 0, fill: `var(--color-${k})` } : false}
                  isAnimationActive={!reducedMotion}
                />
              ))}
            </AreaChart>
          </ChartContainer>
        )}
      </div>
    </div>
  );
}

"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AlertCircle, ChartColumn, FileText, RefreshCw } from "lucide-react";

import { api } from "@/lib/api";
import { DISPLAY_TZ } from "@/lib/format";
import { periodParam } from "@/lib/period";
import { toast } from "@/lib/toast";
import { cn } from "@/lib/utils";
import type { LlmUsageResponse, UsageRecentItem, UsageSummaryItem } from "@/lib/types";
import { useDialogRoute } from "@/lib/use-dialog-route";
import { Area, AreaChart, CartesianGrid, XAxis, YAxis } from "recharts";

import { NotFoundDialog } from "@/components/NotFoundDialog";
import { PageHeader } from "@/components/PageHeader";
import { TimeRangePicker } from "@/components/TimeRangePicker";
import { UsageDetailDialog } from "@/components/usage/UsageDetailDialog";
import { Button } from "@/components/ui/button";
import {
  type ChartConfig,
  ChartContainer,
  ChartLegend,
  ChartLegendContent,
  ChartTooltip,
  ChartTooltipContent,
} from "@/components/ui/chart";
import { Pagination } from "@/components/ui/Pagination";
import { Switch } from "@/components/ui/Switch";

const NUM = new Intl.NumberFormat("ru-RU");
const NUM_COMPACT = new Intl.NumberFormat("ru-RU", { notation: "compact", maximumFractionDigits: 1 });

/** Палитра серий (фиксированный порядок соответствия провайдер→цвет держит страница). */
const SERIES_COLORS = ["#3aa8f5", "#37d39a", "#f2b750", "#8b93f8", "#f2726f"];

function fmtBucket(iso: string, bucket: "hour" | "day"): string {
  const d = new Date(iso);
  return bucket === "hour"
    ? d.toLocaleString("ru-RU", { timeZone: DISPLAY_TZ, day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" })
    : d.toLocaleString("ru-RU", { timeZone: DISPLAY_TZ, day: "2-digit", month: "short" });
}

function fmtTime(iso: string): string {
  return new Date(iso).toLocaleString("ru-RU", {
    timeZone: DISPLAY_TZ, day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit",
  });
}

const SOURCE_LABEL: Record<string, string> = { proxy: "агент", test: "тест", probe: "проба" };

export default function UsagePage() {
  const [range, setRange] = useState<string | [string, string]>("6h");
  const [withService, setWithService] = useState(false); // + тест/проба (служебный трафик)
  const [data, setData] = useState<LlmUsageResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [reducedMotion, setReducedMotion] = useState(false);
  // Пагинация «Последних запросов» — клиентская (паттерн ленты): срез уже загруженных строк.
  const [page, setPage] = useState(0);
  const [pageSize, setPageSize] = useState(10);
  const seqRef = useRef(0); // гонкозащита: поздний старый ответ не перетирает свежий

  // деталка ↔ URL /usage/{id}: строка запроса открывается диалогом, фетчится по id.
  const route = useDialogRoute("/usage");
  const knownIds = useMemo(() => new Set((data?.recent ?? []).map((r) => r.id)), [data]);
  // «Не найдено» — только если список загружен и id в текущей выборке периода отсутствует;
  // если строка в выборке есть, диалог сам догрузит деталь (она может быть на другой странице).
  const notFound = Boolean(route.param) && data !== null && !knownIds.has(route.param!);

  useEffect(() => {
    setReducedMotion(window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  }, []);

  const load = useCallback(async () => {
    const seq = ++seqRef.current;
    setLoading(true);
    try {
      const res = await api.getLlmUsage(
        periodParam(range),
        withService ? ["proxy", "test", "probe"] : ["proxy"],
      );
      if (seq === seqRef.current) {
        setData(res);
        setPage(0); // смена периода/фильтра — с первой страницы
      }
    } catch (e) {
      if (seq === seqRef.current) toast.error(`Не удалось загрузить статистику: ${e}`);
    } finally {
      if (seq === seqRef.current) setLoading(false);
    }
  }, [range, withService]);

  useEffect(() => {
    load();
  }, [load]);

  // Сводка для отображения — смерджена по label: пересозданный провайдер (другой provider_id,
  // тот же label) иначе выглядит дублем карточки/строки доли. Таймлайн и так группирует по label.
  const summary = useMemo(() => {
    const by = new Map<string, UsageSummaryItem>();
    for (const s of data?.summary ?? []) {
      const acc = by.get(s.provider_label);
      if (!acc) {
        by.set(s.provider_label, { ...s });
      } else {
        acc.requests += s.requests;
        acc.errors += s.errors;
        acc.prompt_tokens += s.prompt_tokens;
        acc.completion_tokens += s.completion_tokens;
        acc.total_tokens += s.total_tokens;
      }
    }
    return [...by.values()].sort((a, b) => b.total_tokens - a.total_tokens);
  }, [data]);

  // Стабильное соответствие провайдер → цвет: по порядку сводки (отсортирована по токенам).
  const labels = useMemo(() => summary.map((s) => s.provider_label), [summary]);
  const colorOf = useCallback(
    (label: string) => SERIES_COLORS[Math.max(0, labels.indexOf(label)) % SERIES_COLORS.length],
    [labels],
  );

  const empty = !loading && data !== null && data.summary.length === 0;

  return (
    <div className="space-y-5">
      <PageHeader
        title="Использование"
        info="Сколько токенов и запросов ушло в каждого LLM-провайдера — учёт ведёт наш прокси (весь трафик агента идёт через него). «Служебные» добавляет кнопку «Тест» и quota-пробы. Клик по строке в «Последних запросах» открывает деталку: тела запроса и ответа сохраняются у ошибок. Статистика копится с момента включения учёта; биллинг-истина — кабинеты провайдеров."
      >
        <label className="flex cursor-pointer select-none items-center gap-2 text-sm text-text-secondary">
          служебные
          <Switch isSelected={withService} onChange={setWithService} aria-label="Показывать служебный трафик (тест/пробы)" />
        </label>
        <TimeRangePicker value={range} onChange={setRange} />
        <Button variant="outline" size="icon" onClick={load} aria-label="Обновить" title="Обновить">
          <RefreshCw size={15} className={loading ? "animate-spin" : ""} />
        </Button>
      </PageHeader>

      {loading && !data ? (
        <UsageSkeleton />
      ) : empty ? (
        <div className="flex flex-col items-center gap-2 rounded-xl border border-dashed border-border-subtle py-20 text-center">
          <ChartColumn size={24} className="text-text-tertiary" />
          <p className="text-sm text-text-secondary">За период данных нет</p>
          <p className="max-w-sm text-xs text-text-tertiary">
            Статистика копится с момента включения учёта: каждый запрос агента через прокси,
            тесты и quota-пробы. Расширьте период или дождитесь следующего прогона пайплайна.
          </p>
        </div>
      ) : data ? (
        <>
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            {summary.map((s) => (
              <StatCard key={s.provider_label} s={s} color={colorOf(s.provider_label)} />
            ))}
          </div>

          <div className="grid gap-3 lg:grid-cols-3">
            <TokensChart data={data} colorOf={colorOf} reducedMotion={reducedMotion} />
            <ShareTable summary={summary} colorOf={colorOf} />
          </div>

          <RecentTable
            rows={data.recent}
            withService={withService}
            page={page}
            pageSize={pageSize}
            onPageChange={setPage}
            onPageSizeChange={(s) => {
              setPageSize(s);
              setPage(0);
            }}
            onOpen={route.open}
          />
        </>
      ) : null}

      <UsageDetailDialog id={notFound ? null : route.param} onClose={route.close} />
      <NotFoundDialog open={notFound} onClose={route.close} text="Запроса с таким id нет в текущем периоде." />
    </div>
  );
}

/* ── Stat-карточка провайдера (Modernize-стиль на токенах проекта) ── */
function StatCard({ s, color }: { s: UsageSummaryItem; color: string }) {
  return (
    <div className="rounded-xl border border-border-subtle bg-bg-secondary p-4">
      <div className="flex items-center gap-2">
        <span className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: color }} />
        <span className="truncate text-sm font-medium text-text-primary">{s.provider_label}</span>
      </div>
      <div className="mt-2 font-display text-2xl font-semibold tabular-nums tracking-tight">
        {NUM.format(s.total_tokens)}
        <span className="ml-1.5 text-xs font-normal text-text-tertiary">токенов</span>
      </div>
      <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-0.5 text-xs text-text-tertiary">
        <span className="tabular-nums">↑ {NUM.format(s.prompt_tokens)}</span>
        <span className="tabular-nums">↓ {NUM.format(s.completion_tokens)}</span>
        <span className="tabular-nums">{NUM.format(s.requests)} запр.</span>
        {s.errors > 0 && (
          <span className="inline-flex items-center gap-1 text-danger">
            <AlertCircle size={11} />
            {NUM.format(s.errors)} ошиб.
          </span>
        )}
      </div>
    </div>
  );
}

/* ── «Токены по времени»: stacked area с градиентом (shadcn Charts / Recharts) — плавная кривая
 * с заливкой в прозрачность читается на 2-7 точках, где бары выглядели пусто (стиль Monthly
 * Earnings из Modernize; решение владельца 09.07.2026) ── */
function TokensChart({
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
                tickFormatter={(ts: string) => fmtBucket(ts, data.bucket)}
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
                      fmtBucket(String(payload?.[0]?.payload?.ts ?? ""), data.bucket)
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

/* ── «Доля за период»: простой табличный формат провайдер → токены (решение владельца 09.07.2026:
 * донат и бары дублировали таймлайн; проценты — текстом, не только цветом) ── */
function ShareTable({
  summary,
  colorOf,
}: {
  summary: UsageSummaryItem[];
  colorOf: (label: string) => string;
}) {
  const parts = summary.filter((s) => s.total_tokens > 0); // summary уже отсортирован по токенам
  const total = parts.reduce((a, s) => a + s.total_tokens, 0);
  return (
    <div className="rounded-xl border border-border-subtle bg-bg-secondary p-4">
      <div className="flex items-baseline justify-between gap-2">
        <h2 className="font-display text-sm font-semibold text-text-primary">Доля за период</h2>
        {total > 0 && (
          <span className="text-xs tabular-nums text-text-tertiary">всего {NUM.format(total)}</span>
        )}
      </div>
      {parts.length === 0 ? (
        <p className="grid h-40 place-items-center text-xs text-text-tertiary">Нет токенов за период</p>
      ) : (
        <ul className="mt-2 divide-y divide-border-subtle/60">
          {parts.map((s) => (
            <li key={s.provider_label} className="flex items-center gap-2.5 py-2.5 text-sm">
              <span
                className="h-2.5 w-2.5 shrink-0 rounded-full"
                style={{ background: colorOf(s.provider_label) }}
              />
              <span className="min-w-0 flex-1 truncate text-text-secondary">{s.provider_label}</span>
              <span className="tabular-nums text-text-primary">{NUM.format(s.total_tokens)}</span>
              <span className="w-11 text-right text-xs tabular-nums text-text-tertiary">
                {total > 0 ? Math.round((s.total_tokens / total) * 100) : 0}%
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

/* ── Таблица последних запросов (табличный фолбэк данных чартов); пагинация клиентская —
 * срез уже загруженных строк (bэк отдаёт recent_limit=200). Клик по строке → деталка (тела). ── */
function RecentTable({
  rows,
  withService,
  page,
  pageSize,
  onPageChange,
  onPageSizeChange,
  onOpen,
}: {
  rows: UsageRecentItem[];
  withService: boolean;
  page: number;
  pageSize: number;
  onPageChange: (p: number) => void;
  onPageSizeChange: (s: number) => void;
  onOpen: (id: string) => void;
}) {
  const pageRows = rows.slice(page * pageSize, (page + 1) * pageSize);
  return (
    <div className="overflow-hidden rounded-xl border border-border-subtle bg-bg-secondary">
      <div className="flex items-baseline justify-between px-4 pt-3.5">
        <h2 className="font-display text-sm font-semibold text-text-primary">Последние запросы</h2>
        <span className="text-xs text-text-tertiary">клик — детали · до 200 за период</span>
      </div>
      <div className="mt-2 overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="border-b border-border-subtle bg-bg-tertiary/30 text-text-tertiary">
            <tr className="text-[11px] uppercase tracking-wider">
              <th className="py-2 pl-4 pr-3 text-left font-medium">Когда</th>
              <th className="px-3 py-2 text-left font-medium">Провайдер</th>
              <th className="px-3 py-2 text-left font-medium">Модель</th>
              {withService && <th className="px-3 py-2 text-left font-medium">Тип</th>}
              <th className="px-3 py-2 text-right font-medium">↑ вход</th>
              <th className="px-3 py-2 text-right font-medium">↓ выход</th>
              <th className="px-3 py-2 text-right font-medium">Время</th>
              <th className="px-4 py-2 text-right font-medium">Статус</th>
            </tr>
          </thead>
          <tbody>
            {pageRows.map((r) => {
              const failed = r.status_code !== 200 || Boolean(r.error_detail);
              return (
                <tr
                  key={r.id}
                  onClick={() => onOpen(r.id)}
                  className={cn(
                    "cursor-pointer border-t border-border-subtle/60 transition-colors hover:bg-bg-tertiary/40",
                    failed && "bg-danger/5",
                  )}
                >
                  <td className="whitespace-nowrap py-2 pl-4 pr-3 align-top font-mono text-xs text-text-tertiary">
                    {fmtTime(r.created_at)}
                  </td>
                  <td className="px-3 py-2 align-top whitespace-nowrap text-text-primary">
                    <span className="inline-flex items-center gap-1.5">
                      {r.provider_label}
                      {r.has_bodies && (
                        <FileText size={12} className="text-text-tertiary" aria-label="есть тела запроса/ответа" />
                      )}
                    </span>
                  </td>
                  <td className="max-w-72 px-3 py-2 align-top">
                    <div className="truncate font-mono text-xs text-text-secondary">{r.model}</div>
                    {r.error_detail && (
                      /* текст ошибки — прямо в строке (механизм видимости ошибок Hermes) */
                      <div className="mt-1 max-w-72 text-xs leading-snug break-words text-danger">
                        {r.error_detail}
                      </div>
                    )}
                  </td>
                  {withService && (
                    <td className="px-3 py-2 align-top text-xs text-text-tertiary">
                      {SOURCE_LABEL[r.source] ?? r.source}
                    </td>
                  )}
                  <td className="px-3 py-2 text-right align-top tabular-nums text-text-secondary">
                    {r.prompt_tokens === null ? "—" : NUM.format(r.prompt_tokens)}
                  </td>
                  <td className="px-3 py-2 text-right align-top tabular-nums text-text-secondary">
                    {r.completion_tokens === null ? "—" : NUM.format(r.completion_tokens)}
                  </td>
                  <td className="px-3 py-2 text-right align-top tabular-nums text-xs text-text-tertiary">
                    {r.latency_ms === null ? "—" : `${NUM.format(r.latency_ms)} мс`}
                  </td>
                  <td className="px-4 py-2 text-right align-top">
                    <span
                      className={
                        failed ? "text-xs font-medium text-danger" : "text-xs text-[color:var(--color-st-posted)]"
                      }
                    >
                      {r.status_code === 0 ? "сеть" : r.status_code}
                      {r.status_code === 200 && r.error_detail ? " ⚠" : ""}
                    </span>
                  </td>
                </tr>
              );
            })}
            {rows.length === 0 && (
              <tr>
                <td colSpan={withService ? 8 : 7} className="px-4 py-10 text-center text-xs text-text-tertiary">
                  За период запросов не было
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      {/* по правилу проекта пагинатор показывается, когда строк больше минимальной страницы */}
      {rows.length > 10 && (
        <div className="border-t border-border-subtle px-4 py-3">
          <Pagination
            page={page}
            pageSize={pageSize}
            total={rows.length}
            onPageChange={onPageChange}
            onPageSizeChange={onPageSizeChange}
            pageSizeOptions={[10, 25, 50]}
            label="Запросов на странице"
          />
        </div>
      )}
    </div>
  );
}

/* ── Skeleton первой загрузки: размеры совпадают с контентом (без CLS) ── */
function UsageSkeleton() {
  return (
    <div className="space-y-5" aria-hidden>
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {[0, 1, 2, 3].map((i) => (
          <div key={i} className="h-[104px] animate-pulse rounded-xl border border-border-subtle bg-bg-secondary" />
        ))}
      </div>
      <div className="grid gap-3 lg:grid-cols-3">
        <div className="h-[340px] animate-pulse rounded-xl border border-border-subtle bg-bg-secondary lg:col-span-2" />
        <div className="h-[340px] animate-pulse rounded-xl border border-border-subtle bg-bg-secondary" />
      </div>
      <div className="h-64 animate-pulse rounded-xl border border-border-subtle bg-bg-secondary" />
    </div>
  );
}

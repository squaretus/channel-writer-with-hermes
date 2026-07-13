"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ChartColumn, RefreshCw } from "lucide-react";

import { api } from "@/lib/api";
import { periodParam } from "@/lib/period";
import { toast } from "@/lib/toast";
import type { LlmUsageResponse } from "@/lib/types";
import { useDialogRoute } from "@/lib/use-dialog-route";

import { NotFoundDialog } from "@/components/NotFoundDialog";
import { PageHeader } from "@/components/PageHeader";
import { TimeRangePicker } from "@/components/TimeRangePicker";
import { UsageDetailDialog } from "@/components/usage/UsageDetailDialog";
import { RecentTable } from "@/components/usage/RecentTable";
import { ShareTable } from "@/components/usage/ShareTable";
import { StatCard } from "@/components/usage/StatCard";
import { TokensChart } from "@/components/usage/TokensChart";
import { UsageSkeleton } from "@/components/usage/UsageSkeleton";
import { useUsageSummary } from "@/components/usage/useUsageSummary";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/Switch";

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

  const { summary, colorOf } = useUsageSummary(data);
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

"use client";

import { useCallback, useEffect, useState } from "react";
import { CalendarClock, ChevronRight, RefreshCw } from "lucide-react";

import { api } from "@/lib/api";
import { toast } from "@/lib/toast";
import type { CronJob } from "@/lib/types";
import { useDialogRoute } from "@/lib/use-dialog-route";
import { CronDetailDialog, fmtAbs, isPaused } from "@/components/cron/CronDetailDialog";
import { NotFoundDialog } from "@/components/NotFoundDialog";
import { PageHeader } from "@/components/PageHeader";
import { Button } from "@/components/ui/button";

export default function CronPage() {
  const [jobs, setJobs] = useState<CronJob[]>([]);
  const [unavailable, setUnavailable] = useState(false);
  const [loading, setLoading] = useState(true);

  // деталка ↔ URL /cron/{name}: задача деривируется из списка (без ремоунта)
  const route = useDialogRoute("/cron");
  const selected = route.param ? (jobs.find((j) => j.name === route.param) ?? null) : null;
  const notFound = Boolean(route.param) && !loading && jobs.length > 0 && !selected;

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.listCronJobs();
      setJobs(res.jobs);
      setUnavailable(res.unavailable);
    } catch (e) {
      toast.error(`Не удалось загрузить расписание: ${e}`);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <div className="space-y-5">
      <PageHeader
        title="Расписание"
        info={
          <div className="space-y-1.5">
            <p>
              Cron-задачи агента: когда он сам запускается, что делает (промпт) и куда шлёт отчёт.
              Читается напрямую из конфига Hermes. Клик по задаче — детали и промпт целиком.
            </p>
            <p>
              Это только просмотр. Управлять расписанием — <b>перепиской с ботом в Telegram</b>:
              «поставь задачу каждые 6 часов…», «поменяй расписание пайплайна», «убери ретро»,
              «поставь на паузу». Агент правит своё расписание сам нативным инструментом.
            </p>
          </div>
        }
      >
        <Button variant="outline" size="icon" onClick={load} aria-label="Обновить" title="Обновить">
          <RefreshCw size={15} className={loading ? "animate-spin" : ""} />
        </Button>
      </PageHeader>

      {loading && jobs.length === 0 ? (
        <div className="h-40 animate-pulse rounded-xl border border-border-subtle bg-bg-secondary" />
      ) : unavailable ? (
        <div className="flex flex-col items-center gap-2 rounded-xl border border-dashed border-border-subtle py-20 text-center">
          <CalendarClock size={26} className="text-text-tertiary" />
          <p className="text-sm text-text-secondary">Расписание пока недоступно</p>
          <p className="max-w-sm text-xs text-text-tertiary">
            Hermes ещё не завёл cron-задачи, либо конфиг недоступен. Появится после первого запуска
            агента или когда попросите бота поставить задачу.
          </p>
        </div>
      ) : jobs.length === 0 ? (
        <div className="rounded-xl border border-dashed border-border-subtle py-16 text-center text-sm text-text-secondary">
          Нет задач по расписанию
        </div>
      ) : (
        <div className="overflow-hidden rounded-xl border border-border-subtle bg-bg-secondary">
          {/* заголовок списка */}
          <div className="grid grid-cols-[1fr_auto] gap-3 border-b border-border-subtle bg-bg-tertiary/30 px-4 py-2 text-[11px] uppercase tracking-wider text-text-tertiary sm:grid-cols-[minmax(0,1fr)_10rem_11rem_auto]">
            <span>Задача</span>
            <span className="hidden sm:block">Расписание</span>
            <span className="hidden text-right sm:block">Следующий прогон</span>
            <span />
          </div>
          <ul className="divide-y divide-border-subtle/60">
            {jobs.map((j) => (
              <CronRow key={j.id ?? j.name} job={j} onClick={() => route.open(j.name)} />
            ))}
          </ul>
        </div>
      )}

      <CronDetailDialog job={notFound ? null : selected} onClose={route.close} />
      <NotFoundDialog open={notFound} onClose={route.close} text="Задачи с таким именем нет." />
    </div>
  );
}

/* ── Строка списка ── */
function CronRow({ job, onClick }: { job: CronJob; onClick: () => void }) {
  const paused = isPaused(job);
  return (
    <li>
      <button
        onClick={onClick}
        className="grid w-full grid-cols-[1fr_auto] items-center gap-3 px-4 py-3 text-left transition-colors hover:bg-bg-tertiary/40 sm:grid-cols-[minmax(0,1fr)_10rem_11rem_auto]"
      >
        <span className="flex min-w-0 items-center gap-2">
          <span className="truncate font-mono text-sm text-text-primary">{job.name}</span>
          {paused && (
            <span className="shrink-0 rounded-md bg-st-archived/15 px-1.5 py-0.5 text-[11px] font-medium text-st-archived">
              пауза
            </span>
          )}
          {/* мобильная свёртка: расписание под именем */}
          <span className="truncate text-xs text-text-tertiary sm:hidden">· {job.friendly}</span>
        </span>
        <span className="hidden text-sm text-text-secondary sm:block">{job.friendly}</span>
        <span className="hidden text-right text-sm tabular-nums sm:block">
          {paused ? (
            <span className="text-text-tertiary">на паузе</span>
          ) : (
            <span className="text-text-secondary">{fmtAbs(job.next_run_at)}</span>
          )}
        </span>
        <ChevronRight size={16} className="justify-self-end text-text-tertiary" />
      </button>
    </li>
  );
}

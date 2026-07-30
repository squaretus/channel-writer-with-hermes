"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { CalendarClock, RefreshCw } from "lucide-react";

import { fmtAbs, isPaused } from "@/components/cron/CronDetailDialog";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { toast } from "@/lib/toast";
import { cn } from "@/lib/utils";
import type { CronJob, HermesInstance } from "@/lib/types";

/**
 * Расписание конкретного агента. Read-only: расписанием владеет сам агент через нативный cronjob —
 * владелец меняет его перепиской в Telegram, а не отсюда.
 *
 * До этой вкладки расписание personal вообще нигде не показывалось: экран /cron жёстко читает
 * editorial.
 */
export function AgentCronTab({ agentKey }: { agentKey: HermesInstance }) {
  const [jobs, setJobs] = useState<CronJob[]>([]);
  const [unavailable, setUnavailable] = useState(false);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.listCronJobs(agentKey);
      setJobs(res.jobs);
      setUnavailable(res.unavailable);
    } catch (e) {
      toast.error(`Не удалось загрузить расписание: ${e}`);
    } finally {
      setLoading(false);
    }
  }, [agentKey]);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="max-w-2xl text-xs text-text-secondary">
          Когда агент запускается сам и что делает. Читается напрямую из конфига Hermes —{" "}
          <b>здесь только просмотр</b>. Управлять расписанием нужно перепиской с ботом: «поставь
          задачу каждые 6 часов», «поставь на паузу».
        </p>
        <Button variant="outline" size="icon" onClick={load} aria-label="Обновить" title="Обновить">
          <RefreshCw size={15} className={loading ? "animate-spin" : ""} />
        </Button>
      </div>

      {unavailable || (!loading && jobs.length === 0) ? (
        <div className="flex flex-col items-center gap-2 rounded-xl border border-dashed border-border-subtle py-16 text-center">
          <CalendarClock size={24} className="text-text-tertiary" />
          <p className="text-sm text-text-secondary">Расписание пока пустое</p>
          <p className="max-w-sm text-xs text-text-tertiary">
            Задачи появятся после первого запуска агента или когда ты попросишь его завести
            расписание в переписке.
          </p>
        </div>
      ) : (
        <ul className="divide-y divide-border-subtle/60 overflow-hidden rounded-xl border border-border-subtle bg-bg-secondary/40">
          {jobs.map((job) => (
            <li key={job.name} className="flex flex-wrap items-center gap-3 px-4 py-3">
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-2">
                  <span className="truncate font-mono text-sm text-text-primary">{job.name}</span>
                  {isPaused(job) && (
                    <span className="rounded-sm bg-muted px-1.5 py-0.5 text-[11px] text-text-secondary">
                      на паузе
                    </span>
                  )}
                </div>
                <p className="mt-0.5 truncate text-xs text-text-secondary">{job.friendly}</p>
              </div>
              <span
                className={cn(
                  "shrink-0 text-xs tabular-nums",
                  isPaused(job) ? "text-text-tertiary" : "text-text-secondary",
                )}
              >
                {fmtAbs(job.next_run_at)}
              </span>
            </li>
          ))}
        </ul>
      )}

      {agentKey === "editorial" && (
        <Link href="/cron" className="text-xs text-accent hover:underline">
          Полный экран расписания редактора с промптами и прогонами →
        </Link>
      )}
    </div>
  );
}

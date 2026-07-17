"use client";

import { useCallback, useEffect, useState } from "react";
import { ExternalLink, RefreshCw } from "lucide-react";

import { PageHeader } from "@/components/PageHeader";
import { RunDetailDialog } from "@/components/runs/RunDetailDialog";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { toast } from "@/lib/toast";
import type { EditorialRun, EditorialRunDetail } from "@/lib/types";
import { useDialogRoute } from "@/lib/use-dialog-route";

const STATUS_LABELS: Record<string, string> = {
  published: "Опубликован",
  skipped: "Пропущен",
  blocked: "Заблокирован",
  abandoned: "Прерван",
  selecting: "Выбор темы",
  researching: "Исследование",
  publish_attempted: "Попытка публикации",
};

function statusLabel(run: EditorialRun): string {
  return STATUS_LABELS[run.status] ?? run.status;
}

export default function EditorialRunsPage() {
  const [runs, setRuns] = useState<EditorialRun[]>([]);
  const [detail, setDetail] = useState<EditorialRunDetail | null>(null);
  const [loading, setLoading] = useState(false);
  const route = useDialogRoute("/runs");

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setRuns(await api.listEditorialRuns());
    } catch (error) {
      toast.error(`Не удалось загрузить прогоны: ${error}`);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  useEffect(() => {
    if (!route.param) {
      setDetail(null);
      return;
    }
    let cancelled = false;
    api.getEditorialRun(route.param)
      .then((value) => { if (!cancelled) setDetail(value); })
      .catch((error) => { if (!cancelled) toast.error(`Не удалось открыть прогон: ${error}`); });
    return () => { cancelled = true; };
  }, [route.param]);

  return (
    <div className="space-y-5">
      <PageHeader title="Прогоны редактора" info="Каждый часовой slot: что редактор видел, почему выбрал тему, чем подтвердил и чем закончился проход.">
        <Button variant="outline" size="icon" onClick={load} aria-label="Обновить">
          <RefreshCw size={15} className={loading ? "animate-spin" : ""} />
        </Button>
      </PageHeader>

      {!runs.length && !loading ? (
        <div className="rounded-xl border border-dashed border-border-subtle py-16 text-center text-sm text-text-secondary">
          Редакционных прогонов пока нет
        </div>
      ) : (
        <div className="space-y-2 [content-visibility:auto]">
          {runs.map((run) => (
            <button key={run.id} onClick={() => route.open(run.id)} className="block w-full rounded-xl border border-border-subtle bg-bg-secondary/40 px-4 py-3 text-left transition-colors hover:border-input">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <div className="text-sm font-medium text-text-primary">{new Date(run.slot_started_at).toLocaleString("ru-RU")}</div>
                  <div className="mt-1 text-xs text-text-tertiary">{run.origin} · кандидатов {run.candidate_count} · попыток {run.publish_attempts}</div>
                </div>
                <span className="rounded-md bg-bg-tertiary px-2 py-1 text-xs text-text-secondary">{statusLabel(run)}</span>
              </div>
              <p className="mt-2 line-clamp-2 text-sm text-text-secondary">{run.decision || run.outcome || "Проход ещё не завершён"}</p>
              {run.post_url ? <span className="mt-2 inline-flex items-center gap-1 text-xs text-accent">Пост в канале <ExternalLink size={11} /></span> : null}
            </button>
          ))}
        </div>
      )}

      <RunDetailDialog run={detail} onClose={route.close} />
    </div>
  );
}

"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { X } from "lucide-react";

import type { IndexingRun } from "@/lib/types";
import { CodeBlock } from "@/components/ui/CodeBlock";
import { Pill, type PillTone } from "@/components/ui/Pill";

const STATUS: Record<string, { t: string; tone: PillTone }> = {
  ok: { t: "успех", tone: "success" },
  skipped: { t: "пропущено", tone: "muted" },
  error: { t: "ошибка", tone: "danger" },
};

function fmt(iso: string | null): string {
  return iso ? new Date(iso).toLocaleString("ru") : "—";
}

function duration(run: IndexingRun): string {
  if (!run.finished_at) return "—";
  const ms = new Date(run.finished_at).getTime() - new Date(run.started_at).getTime();
  return ms < 1000 ? `${ms} мс` : `${(ms / 1000).toFixed(1)} с`;
}

/** Деталка одного прогона индексатора: полный error (не обрезанный) + метрики. Данные — из списка
 *  (доп. запрос не нужен), поэтому просто принимаем объект run. */
export function RunDetailDialog({ run, onClose }: { run: IndexingRun | null; onClose: () => void }) {
  const st = run ? STATUS[run.status] ?? { t: run.status, tone: "muted" as PillTone } : null;
  return (
    <Dialog.Root open={Boolean(run)} onOpenChange={(o) => !o && onClose()}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm" />
        <Dialog.Content className="fixed left-1/2 top-1/2 z-50 flex max-h-[85vh] w-[min(600px,calc(100vw-2rem))] -translate-x-1/2 -translate-y-1/2 flex-col overflow-hidden rounded-2xl border border-border-subtle bg-bg-secondary shadow-2xl shadow-black/50 outline-none">
          <div className="flex items-start justify-between gap-3 border-b border-border-subtle px-5 py-4">
            <div className="min-w-0">
              <Dialog.Title className="text-[15px] font-semibold text-text-primary">Прогон индексации</Dialog.Title>
              {run && (
                <div className="mt-1 flex items-center gap-2 text-[11px] text-text-tertiary">
                  {st && <Pill tone={st.tone}>{st.t}</Pill>}
                  <span>{fmt(run.started_at)}</span>
                </div>
              )}
            </div>
            <Dialog.Close
              aria-label="Закрыть"
              className="shrink-0 cursor-pointer rounded-md p-1.5 text-text-tertiary transition-colors hover:bg-bg-tertiary hover:text-text-primary"
            >
              <X size={16} />
            </Dialog.Close>
          </div>

          {run && (
            <div className="space-y-4 overflow-y-auto px-5 py-4">
              <dl className="divide-y divide-border-subtle/60 rounded-lg border border-border-subtle">
                <Row label="Начат" value={fmt(run.started_at)} />
                <Row label="Завершён" value={fmt(run.finished_at)} />
                <Row label="Длительность" value={duration(run)} />
                <Row label="Бэклог на старте" value={String(run.backlog_before)} />
                <Row label="Новостей проиндексировано" value={String(run.messages_indexed)} />
                <Row label="Постов проиндексировано" value={String(run.posted_reindexed)} />
                <Row label="Точек залито в Qdrant" value={String(run.chunks)} />
                <Row label="Модель" value={run.model || "—"} mono />
                <Row label="Коллекция" value={run.collection || "—"} mono />
              </dl>

              {run.error && (
                <div>
                  <div className="mb-1.5 text-xs font-medium uppercase tracking-wide text-text-tertiary">
                    {run.status === "skipped" ? "Причина пропуска" : "Ошибка"}
                  </div>
                  {run.error.length > 160 ? (
                    <CodeBlock code={run.error} showLabel="Показать полностью" hideLabel="Свернуть" defaultOpen resetKey={run.id} />
                  ) : (
                    <div className="rounded-lg bg-danger/10 px-3 py-2.5 text-sm leading-relaxed text-danger">
                      {run.error}
                    </div>
                  )}
                </div>
              )}
            </div>
          )}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

// Строка «метка — значение» одна под другой (по просьбе владельца: сетка была нечитаемой).
function Row({ label, value, mono }: { label: string; value: string; mono?: boolean }) {
  return (
    <div className="flex items-center justify-between gap-4 px-3 py-2">
      <dt className="shrink-0 text-xs text-text-tertiary">{label}</dt>
      <dd
        className={mono ? "min-w-0 truncate text-right font-mono text-xs text-text-primary" : "text-right text-sm tabular-nums text-text-primary"}
        title={mono ? value : undefined}
      >
        {value}
      </dd>
    </div>
  );
}

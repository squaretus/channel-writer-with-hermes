"use client";

import { useState } from "react";
import Link from "next/link";
import * as Dialog from "@radix-ui/react-dialog";
import { Check, CheckCircle2, ChevronRight, Clock, Copy, History, Send, XCircle } from "lucide-react";

import { api } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { toast } from "@/lib/toast";
import { cn } from "@/lib/utils";
import type { CronJob, CronJobRun } from "@/lib/types";
import { Modal } from "@/components/ui/Modal";

export const fmtAbs = (iso: string | null): string => (iso ? formatDateTime(iso) : "—");

// «через 47 мин» / «через 2 ч 10 мин» / «скоро» для next_run_at.
export function fmtUntil(iso: string | null): string | null {
  if (!iso) return null;
  const ms = new Date(iso).getTime() - Date.now();
  if (ms <= 0) return "скоро";
  const mins = Math.round(ms / 60000);
  if (mins < 60) return `через ${mins} мин`;
  const h = Math.floor(mins / 60);
  const m = mins % 60;
  if (h < 24) return m ? `через ${h} ч ${m} мин` : `через ${h} ч`;
  const d = Math.floor(h / 24);
  return `через ${d} сут ${h % 24} ч`;
}

export const isPaused = (j: CronJob) => !j.enabled || j.state === "paused";

const DELIVER_LABEL: Record<string, string> = {
  telegram: "Telegram (личка)", local: "локально", origin: "в источник", discord: "Discord",
};

/** Деталка cron-задачи: карточка с полностью раскрытым промптом. */
export function CronDetailDialog({ job, onClose }: { job: CronJob | null; onClose: () => void }) {
  const paused = job ? isPaused(job) : false;
  const until = job ? fmtUntil(job.next_run_at) : null;
  return (
    <Modal
      open={Boolean(job)}
      onClose={onClose}
      width={680}
      title={
        job && (
          <div className="min-w-0">
            <Dialog.Title className="truncate font-mono text-[15px] font-semibold text-text-primary">
              {job.name}
            </Dialog.Title>
            <div className="mt-1 flex flex-wrap items-center gap-2 text-xs">
              <span
                className={cn(
                  "rounded-md px-1.5 py-0.5 text-[11px] font-medium",
                  paused
                    ? "bg-st-archived/15 text-st-archived"
                    : "bg-[color:var(--color-st-posted)]/15 text-[color:var(--color-st-posted)]",
                )}
              >
                {paused ? "на паузе" : "активна"}
              </span>
              <span className="inline-flex items-center gap-1 text-text-secondary">
                <Clock size={12} className="text-text-tertiary" />
                {job.friendly}
              </span>
              {!paused && until && <span className="text-accent">▶ {until}</span>}
            </div>
          </div>
        )
      }
    >
      {job && (
        <div className="space-y-1.5 overflow-y-auto px-5 py-4">
          <NodeBlock label="Триггер" value={job.schedule.display || job.friendly} />
          <NodeArrow />
          <div>
            <div className="mb-1 text-[11px] uppercase tracking-wide text-text-tertiary">Промпт</div>
            <PromptBlock text={job.prompt} />
          </div>
          <NodeArrow />
          <NodeBlock
            label="Доставка"
            value={job.deliver ? (DELIVER_LABEL[job.deliver] ?? job.deliver) : "нет"}
            icon={<Send size={12} className="text-text-tertiary" />}
          />

          <div className="!mt-4 border-t border-border-subtle pt-3">
            <LastRun job={job} />
            <RunHistory name={job.name} />
          </div>
        </div>
      )}
    </Modal>
  );
}

/* Промпт целиком — <pre> во всю высоту текста (без сворачивания), с кнопкой копирования. */
function PromptBlock({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);
  if (!text) return <div className="text-sm text-text-tertiary">— пусто —</div>;
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      /* клипборд недоступен (http) — молча пропускаем */
    }
  };
  return (
    <div className="relative">
      <button
        onClick={copy}
        aria-label="Скопировать промпт"
        title="Скопировать промпт"
        className="absolute right-2 top-2 rounded-md border border-border-subtle bg-bg-secondary/90 p-1.5 text-text-tertiary transition-colors hover:text-text-primary"
      >
        {copied ? <Check size={13} className="text-st-posted" /> : <Copy size={13} />}
      </button>
      <pre className="overflow-x-auto whitespace-pre-wrap break-words rounded-lg border border-border-subtle bg-bg px-3 py-2.5 pr-10 font-mono text-xs leading-relaxed text-text-secondary">
        {text}
      </pre>
    </div>
  );
}

function NodeBlock({ label, value, icon }: { label: string; value: string; icon?: React.ReactNode }) {
  return (
    <div className="rounded-lg border border-border-subtle bg-bg px-3 py-2">
      <div className="flex items-center gap-1.5 text-[11px] uppercase tracking-wide text-text-tertiary">
        {icon}
        {label}
      </div>
      <div className="mt-0.5 break-words text-sm text-text-primary">{value}</div>
    </div>
  );
}

function NodeArrow() {
  return <div className="pl-3 text-text-tertiary">↓</div>;
}

function LastRun({ job }: { job: CronJob }) {
  if (!job.last_run_at && !job.last_status) {
    return <div className="text-xs text-text-tertiary">Ещё не запускалась</div>;
  }
  const ok = job.last_status === "success";
  return (
    <div className="space-y-1">
      <div className="flex items-center gap-1.5 text-xs">
        {ok ? (
          <CheckCircle2 size={13} className="text-[color:var(--color-st-posted)]" />
        ) : (
          <XCircle size={13} className="text-danger" />
        )}
        <span className="text-text-secondary">Последний прогон:</span>
        <span className="tabular-nums text-text-primary">{fmtAbs(job.last_run_at)}</span>
      </div>
      {job.last_error && (
        <div className="rounded-md bg-danger/10 px-2 py-1.5 text-xs leading-snug break-words text-danger">
          {job.last_error}
        </div>
      )}
    </div>
  );
}

function RunHistory({ name }: { name: string }) {
  const [open, setOpen] = useState(false);
  const [runs, setRuns] = useState<CronJobRun[] | null>(null);
  const [loading, setLoading] = useState(false);

  const toggle = async () => {
    const next = !open;
    setOpen(next);
    if (next && runs === null) {
      setLoading(true);
      try {
        const res = await api.getCronJobRuns(name);
        setRuns(res.runs);
      } catch (e) {
        toast.error(`Не удалось загрузить историю: ${e}`);
        setRuns([]);
      } finally {
        setLoading(false);
      }
    }
  };

  return (
    <div className="mt-2">
      <button
        onClick={toggle}
        className="inline-flex items-center gap-1.5 text-xs text-text-secondary transition-colors hover:text-text-primary"
      >
        <History size={13} className="text-text-tertiary" />
        История прогонов
        <ChevronRight size={13} className={cn("transition-transform", open && "rotate-90")} />
      </button>
      {open && (
        <div className="mt-1.5">
          {loading ? (
            <div className="h-8 animate-pulse rounded-md bg-bg-tertiary/40" />
          ) : runs && runs.length > 0 ? (
            <ul className="divide-y divide-border-subtle/60 rounded-lg border border-border-subtle">
              {runs.map((r) => (
                <li key={r.session_id}>
                  <Link
                    href={`/chat/${r.session_id}`}
                    className="flex items-center justify-between gap-2 px-3 py-1.5 text-xs transition-colors hover:bg-bg-tertiary/40"
                  >
                    <span className="truncate text-text-secondary">{r.title}</span>
                    <span className="shrink-0 tabular-nums text-text-tertiary">{fmtAbs(r.started_at)}</span>
                  </Link>
                </li>
              ))}
            </ul>
          ) : (
            <div className="px-1 py-1.5 text-xs text-text-tertiary">Прогонов пока не было</div>
          )}
        </div>
      )}
    </div>
  );
}

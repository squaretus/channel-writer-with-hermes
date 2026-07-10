"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import * as Dialog from "@radix-ui/react-dialog";
import {
  CalendarClock,
  CheckCircle2,
  ChevronRight,
  Clock,
  Check,
  Copy,
  History,
  RefreshCw,
  Send,
  X,
  XCircle,
} from "lucide-react";

import { api } from "@/lib/api";
import { DISPLAY_TZ } from "@/lib/format";
import { toast } from "@/lib/toast";
import { cn } from "@/lib/utils";
import type { CronJob, CronJobRun } from "@/lib/types";
import { useDialogRoute } from "@/lib/use-dialog-route";
import { NotFoundDialog } from "@/components/NotFoundDialog";
import { PageHeader } from "@/components/PageHeader";
import { Button } from "@/components/ui/button";

function fmtAbs(iso: string | null): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleString("ru-RU", {
    timeZone: DISPLAY_TZ, day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit",
  });
}

// «через 47 мин» / «через 2 ч 10 мин» / «скоро» для next_run_at.
function fmtUntil(iso: string | null): string | null {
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

const DELIVER_LABEL: Record<string, string> = {
  telegram: "Telegram (личка)", local: "локально", origin: "в источник", discord: "Discord",
};

const isPaused = (j: CronJob) => !j.enabled || j.state === "paused";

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
  const until = fmtUntil(job.next_run_at);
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

/* ── Деталка: карточка с полностью раскрытым промптом ── */
function CronDetailDialog({ job, onClose }: { job: CronJob | null; onClose: () => void }) {
  const open = Boolean(job);
  const paused = job ? isPaused(job) : false;
  const until = job ? fmtUntil(job.next_run_at) : null;
  return (
    <Dialog.Root open={open} onOpenChange={(o) => !o && onClose()}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm" />
        <Dialog.Content className="fixed left-1/2 top-1/2 z-50 flex max-h-[85vh] w-[min(680px,calc(100vw-2rem))] -translate-x-1/2 -translate-y-1/2 flex-col overflow-hidden rounded-2xl border border-border-subtle bg-bg-secondary shadow-2xl shadow-black/50 outline-none">
          {job && (
            <>
              <div className="flex items-start justify-between gap-3 border-b border-border-subtle px-5 py-4">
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
                <Dialog.Close
                  aria-label="Закрыть"
                  className="shrink-0 cursor-pointer rounded-md p-1.5 text-text-tertiary transition-colors hover:bg-bg-tertiary hover:text-text-primary"
                >
                  <X size={16} />
                </Dialog.Close>
              </div>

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
            </>
          )}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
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

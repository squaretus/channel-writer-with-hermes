"use client";

import { useCallback, useEffect, useState } from "react";
import { AlertTriangle, Boxes, ChevronRight, Database, Layers, Play, RefreshCw, Ruler, Tags } from "lucide-react";

import { api } from "@/lib/api";
import { confirmAction } from "@/lib/confirm";
import { toast } from "@/lib/toast";
import type { IndexingOverview, IndexingRun } from "@/lib/types";
import { PageHeader } from "@/components/PageHeader";
import { Button } from "@/components/ui/button";
import { Pagination } from "@/components/ui/Pagination";
import { Pill, type PillTone } from "@/components/ui/Pill";
import { RunDetailDialog } from "@/components/indexing/RunDetailDialog";

const STATUS: Record<string, { t: string; tone: PillTone }> = {
  ok: { t: "успех", tone: "success" },
  skipped: { t: "пропущено", tone: "muted" },
  error: { t: "ошибка", tone: "danger" },
};

function fmtTime(iso: string): string {
  return new Date(iso).toLocaleString("ru", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
}

function duration(run: IndexingRun): string {
  if (!run.finished_at) return "—";
  const ms = new Date(run.finished_at).getTime() - new Date(run.started_at).getTime();
  return ms < 1000 ? `${ms} мс` : `${(ms / 1000).toFixed(1)} с`;
}

function Stat({ icon, label, value, hint }: { icon: React.ReactNode; label: string; value: string; hint?: string }) {
  return (
    <div className="rounded-xl border border-border-subtle bg-bg-secondary px-4 py-3">
      <div className="flex items-center gap-1.5 text-xs text-text-tertiary">
        {icon}
        {label}
      </div>
      <div className="mt-1 truncate font-mono text-sm text-text-primary" title={value}>{value}</div>
      {hint && <div className="mt-0.5 truncate text-[11px] text-text-tertiary">{hint}</div>}
    </div>
  );
}

export default function IndexingPage() {
  const [data, setData] = useState<IndexingOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [backfilling, setBackfilling] = useState(false);
  const [selected, setSelected] = useState<IndexingRun | null>(null);
  const [page, setPage] = useState(0);
  const [pageSize, setPageSize] = useState(25);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setData(await api.getIndexing());
    } catch (e) {
      toast.error(`Не удалось загрузить индексацию: ${e}`);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const runNow = async () => {
    setRunning(true);
    try {
      const r = await api.runIndexing();
      r.queued ? toast.success(r.detail) : toast.info(r.detail);
      // прогон уходит в очередь воркеру — подтянем историю чуть позже
      setTimeout(load, 2000);
    } catch (e) {
      toast.error(`${e}`);
    } finally {
      setRunning(false);
    }
  };

  const backfill = async () => {
    const ok = await confirmAction({
      title: "Заголовки постов",
      message: "Проставить заголовки старым постам (из источника-новости / summary / текста) для дедупа? Затем их подхватит индексатор.",
      confirmLabel: "Проставить",
    });
    if (!ok) return;
    setBackfilling(true);
    try {
      const r = await api.backfillPostTitles();
      toast.success(`Заголовки проставлены постам: ${r.updated}`);
      setTimeout(load, 1500);
    } catch (e) {
      toast.error(`${e}`);
    } finally {
      setBackfilling(false);
    }
  };

  const s = data?.status;
  const qdrant = s?.qdrant_ok ? "online" : "offline";
  // размерность вектора зашита в хвост имени коллекции (news__provider__model__DIMS)
  const dimsRaw = s?.collection?.split("__").pop();
  const dims = dimsRaw && /^\d+$/.test(dimsRaw) ? dimsRaw : null;
  const runs = data?.runs ?? [];
  const pageRuns = runs.slice(page * pageSize, page * pageSize + pageSize);

  return (
    <div className="space-y-5">
      <PageHeader
        title="Индексация"
        info={
          <div className="space-y-1.5">
            <p>
              Фоновый воркер векторизует в <b>Qdrant</b> <b>заголовки</b> новостей и постов (title-only)
              для семантического поиска и <b>дедупа</b> — чтобы агент не предлагал одну тему повторно.
              Модель выбирается на «Провайдерах».
            </p>
            <p>
              Нет embedding-провайдера или Qdrant недоступен — прогон «пропущено», поиск работает по
              ilike. Смена модели → переиндексация под новую коллекцию/размерность.
            </p>
            <p className="text-text-tertiary">
              «Заголовки постов» — разовый бэкфилл заголовков старым постам (до фичи), чтобы история
              попала в дедуп.
            </p>
          </div>
        }
      >
        <Button variant="outline" onClick={backfill} disabled={backfilling} className="gap-1.5" title="Проставить заголовки старым постам для дедупа">
          <Tags size={15} className={backfilling ? "animate-pulse" : ""} />
          {backfilling ? "…" : "Заголовки постов"}
        </Button>
        <Button onClick={runNow} disabled={running} className="gap-1.5">
          <Play size={15} className={running ? "animate-pulse" : ""} />
          {running ? "Запуск…" : "Запустить сейчас"}
        </Button>
        <Button variant="outline" size="icon" onClick={load} aria-label="Обновить" title="Обновить">
          <RefreshCw size={15} className={loading ? "animate-spin" : ""} />
        </Button>
      </PageHeader>

      {loading && data == null ? (
        <div className="h-40 animate-pulse rounded-xl border border-border-subtle bg-bg-secondary" />
      ) : (
        <>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Stat
              icon={<Boxes size={13} />}
              label="Embedding-модель"
              value={s?.embedding_model || "не настроена"}
              hint={s?.embedding_provider || "добавьте провайдер на «Провайдерах»"}
            />
            <Stat icon={<Database size={13} />} label="Qdrant" value={qdrant} />
            <Stat
              icon={<Layers size={13} />}
              label="Бэклог"
              value={`${s?.backlog ?? 0}`}
              hint="новостей ждёт (пере)индексации"
            />
            <Stat
              icon={<Ruler size={13} />}
              label="Размерность"
              value={dims ? `${dims}` : "—"}
              hint="вектор Qdrant · косинус"
            />
          </div>

          {/* Полное имя коллекции — во всю ширину, читается целиком (в карточке обрезалось). */}
          {s?.collection && (
            <div className="flex flex-wrap items-center gap-x-2 gap-y-1 rounded-xl border border-border-subtle bg-bg-secondary px-4 py-2.5 text-xs">
              <span className="flex items-center gap-1.5 text-text-tertiary">
                <Boxes size={13} />
                Коллекция Qdrant
              </span>
              <span className="min-w-0 break-all font-mono text-text-secondary">{s.collection}</span>
            </div>
          )}

          <div className="overflow-hidden rounded-xl border border-border-subtle bg-bg-secondary">
            <div className="border-b border-border-subtle px-4 py-2.5 text-sm font-medium text-text-primary">
              История прогонов
            </div>
            {data && data.runs.length > 0 ? (
              <>
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-border-subtle text-left text-xs text-text-tertiary">
                      <th className="px-4 py-2 font-normal">Время</th>
                      <th className="px-4 py-2 font-normal">Статус</th>
                      <th className="px-4 py-2 font-normal">Длит.</th>
                      <th className="px-4 py-2 font-normal">Проиндекс.</th>
                      <th className="px-4 py-2 font-normal">Точек</th>
                      <th className="px-4 py-2 font-normal">Модель</th>
                      <th className="w-8 px-4 py-2" />
                    </tr>
                  </thead>
                  <tbody>
                    {pageRuns.map((r) => {
                      const st = STATUS[r.status] ?? { t: r.status, tone: "muted" as PillTone };
                      return (
                        <tr
                          key={r.id}
                          onClick={() => setSelected(r)}
                          className="group cursor-pointer border-b border-border-subtle/50 transition-colors last:border-0 hover:bg-bg-tertiary/40"
                        >
                          <td className="whitespace-nowrap px-4 py-2 font-mono text-xs text-text-secondary">
                            {fmtTime(r.started_at)}
                          </td>
                          <td className="px-4 py-2">
                            <span className="inline-flex items-center gap-1">
                              <Pill tone={st.tone}>{st.t}</Pill>
                              {r.error && r.status === "error" && (
                                <AlertTriangle size={12} className="text-danger" aria-label="есть ошибка" />
                              )}
                            </span>
                          </td>
                          <td className="whitespace-nowrap px-4 py-2 text-xs text-text-secondary">{duration(r)}</td>
                          <td className="whitespace-nowrap px-4 py-2 text-xs text-text-secondary">
                            {r.messages_indexed} нов. · {r.posted_reindexed} пост.
                          </td>
                          <td className="px-4 py-2 text-xs text-text-secondary">{r.chunks}</td>
                          <td className="max-w-[160px] truncate px-4 py-2 font-mono text-xs text-text-tertiary" title={r.model || ""}>
                            {r.model || "—"}
                          </td>
                          <td className="px-4 py-2 text-right">
                            <ChevronRight size={14} className="text-text-tertiary transition-transform group-hover:translate-x-0.5" />
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
              {runs.length > 10 && (
                <div className="border-t border-border-subtle px-4 py-2.5">
                  <Pagination
                    page={page}
                    pageSize={pageSize}
                    total={runs.length}
                    onPageChange={setPage}
                    onPageSizeChange={(sz) => { setPageSize(sz); setPage(0); }}
                  />
                </div>
              )}
              </>
            ) : (
              <div className="px-4 py-10 text-center text-sm text-text-tertiary">
                Прогонов ещё не было — индексатор запускается раз в минуту, когда есть что индексировать.
              </div>
            )}
          </div>
        </>
      )}

      <RunDetailDialog run={selected} onClose={() => setSelected(null)} />
    </div>
  );
}

"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { ImageIcon, Inbox, RefreshCw, Trash2 } from "lucide-react";

import { api } from "@/lib/api";
import { DISPLAY_TZ } from "@/lib/format";
import { maxId, periodParam } from "@/lib/period";
import { toast } from "@/lib/toast";
import { cn } from "@/lib/utils";
import type { ChannelOption, Message } from "@/lib/types";
import { useDialogRoute } from "@/lib/use-dialog-route";
import { useMessageStream } from "@/lib/use-message-stream";
import { MessageDialog } from "@/components/MessageDialog";
import { NotFoundDialog } from "@/components/NotFoundDialog";
import { PageHeader } from "@/components/PageHeader";
import { messageStatusColor } from "@/components/StatusPill";
import { StatusFilter } from "@/components/StatusFilter";
import { StatusSelect } from "@/components/StatusSelect";
import { TimeRangePicker } from "@/components/TimeRangePicker";
import { Button } from "@/components/ui/button";
import { MultiSearchSelect } from "@/components/ui/MultiSearchSelect";
import { Pagination } from "@/components/ui/Pagination";
import { Switch } from "@/components/ui/Switch";

function fmtDate(iso: string): string {
  return new Date(iso).toLocaleString("ru-RU", {
    timeZone: DISPLAY_TZ,
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export default function FeedPage() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [channelOpts, setChannelOpts] = useState<ChannelOption[]>([]);
  const [range, setRange] = useState<string | [string, string]>("24h");
  const [statuses, setStatuses] = useState<string[]>([]);
  const [channels, setChannels] = useState<string[]>([]);
  const [live, setLive] = useState(false);
  const [afterId, setAfterId] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [page, setPage] = useState(0);
  const [pageSize, setPageSize] = useState(10);
  // прямой заход /feed/{id} на новость вне периода: id, по которому ретрай без периода уже сделан
  const [missChecked, setMissChecked] = useState<string | null>(null);

  // деталка ↔ URL /feed/{id}: объект деривируется из списка (модалка видит оптимистичные правки)
  const route = useDialogRoute("/feed");
  const selected = route.param ? (messages.find((m) => m.id === route.param) ?? null) : null;

  useEffect(() => setLive(localStorage.getItem("tgchan.live") === "1"), []);
  useEffect(() => localStorage.setItem("tgchan.live", live ? "1" : "0"), [live]);
  useEffect(() => setPage(0), [statuses, channels, range]); // сброс страницы при смене фильтра/периода

  // Фильтры статус/канал — СЕРВЕРНЫЕ (смена фильтра = перезагрузка выборки, а не срез
  // клиентского окна в 200 строк); опции каналов — из всей таблицы тем же заходом.
  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [rows, opts] = await Promise.all([
        api.listMessages({ period: periodParam(range), statuses, channels, limit: 200 }),
        api.listChannels(),
      ]);
      setMessages(rows);
      setChannelOpts(opts);
      setAfterId(maxId(rows.map((r) => r.id)));
    } catch (e) {
      toast.error(`Не удалось загрузить ленту: ${e}`);
    } finally {
      setLoading(false);
    }
  }, [range, statuses, channels]);

  useEffect(() => {
    load();
  }, [load]);

  // Прямой заход на /feed/{id}: новость может не попасть в выборку периода — один ретрай без периода.
  useEffect(() => {
    const id = route.param;
    if (!id || loading || missChecked === id) return;
    if (messages.some((m) => m.id === id)) return;
    let cancelled = false;
    api
      .listMessages({ period: null, limit: 200 })
      .then((rows) => {
        if (cancelled) return;
        const hit = rows.find((r) => r.id === id);
        if (hit) setMessages((prev) => (prev.some((x) => x.id === hit.id) ? prev : [...prev, hit]));
      })
      .catch(() => undefined)
      .finally(() => !cancelled && setMissChecked(id));
    return () => {
      cancelled = true;
    };
  }, [route.param, loading, messages, missChecked]);

  const notFound = Boolean(route.param) && !loading && !selected && missChecked === route.param;

  // Live-вставка уважает активные серверные фильтры (лёгкий предикат: SSE не фильтруется на бэке).
  const onStream = useCallback(
    (m: Message) => {
      if (statuses.length > 0 && !statuses.includes(m.status)) return;
      if (channels.length > 0 && !channels.includes(m.channel_key)) return;
      setMessages((prev) => (prev.some((x) => x.id === m.id) ? prev : [m, ...prev]));
    },
    [statuses, channels],
  );
  const { connected } = useMessageStream(live, afterId, onStream);

  const removeMessage = useCallback(
    async (id: string) => {
      if (route.param === id) route.close(); // сначала URL, потом список — не оставляем /feed/{id} без объекта
      setMessages((prev) => prev.filter((m) => m.id !== id)); // оптимистично
      try {
        await api.deleteMessage(id);
      } catch (e) {
        toast.error(`Не удалось удалить новость: ${e}`);
        load(); // откат — перезагрузка
      }
    },
    [load, route],
  );

  // Inline-смена статуса: оптимистично → PATCH → реконсиляция ответом → откат при ошибке
  // (сервер проверяет переход по MANUAL_TRANSITIONS → 422 упадёт в тост).
  const changeStatus = useCallback(
    async (id: string, status: string) => {
      let prev: Message[] = [];
      setMessages((cur) => {
        prev = cur;
        return cur.map((m) => (m.id === id ? { ...m, status } : m));
      });
      try {
        const updated = await api.updateMessage(id, { status });
        // Активный фильтр по статусу: строка с новым статусом больше не подходит — убираем.
        if (statuses.length > 0 && !statuses.includes(updated.status)) {
          if (route.param === id) route.close();
          setMessages((cur) => cur.filter((m) => m.id !== id));
        } else {
          setMessages((cur) => cur.map((m) => (m.id === id ? updated : m)));
        }
      } catch (e) {
        toast.error(`Статус не сменился: ${e}`);
        setMessages(prev);
      }
    },
    [statuses, route],
  );

  // Опции фильтра по источнику — с сервера (вся таблица, а не окно выборки).
  const channelOptions = useMemo(
    () =>
      channelOpts
        .map((c) => ({ value: c.key, label: c.title }))
        .sort((a, b) => a.label.localeCompare(b.label, "ru")),
    [channelOpts],
  );

  // Фильтрует сервер; visible — просто загруженная выборка (плюс live-вставки по предикату).
  const visible = messages;
  // Клиентская пагинация поверх отфильтрованного списка.
  const pageCount = Math.max(1, Math.ceil(visible.length / pageSize));
  const safePage = Math.min(page, pageCount - 1);
  const pageRows = visible.slice(safePage * pageSize, safePage * pageSize + pageSize);

  return (
    <div className="space-y-5">
      <PageHeader
        title="Лайв-лента"
        info="Единая лента новостей: Telegram-каналы (live с личного аккаунта) и RSS-источники. Клик по строке — полный текст; статус меняется прямо в карточке."
      >
        <LiveToggle live={live} connected={connected} onChange={setLive} />
        <Button variant="outline" size="icon" onClick={load} aria-label="Обновить" title="Обновить">
          <RefreshCw size={15} className={loading ? "animate-spin" : ""} />
        </Button>
      </PageHeader>

      {/* toolbar: фильтры и диапазон — справа */}
      <div className="flex flex-wrap items-center justify-end gap-3">
        <div className="flex items-center gap-2">
          <MultiSearchSelect
            values={channels}
            onChange={setChannels}
            options={channelOptions}
            label="Источники"
            placeholder="Все источники"
            searchPlaceholder="Поиск источника…"
          />
          <StatusFilter value={statuses} onChange={setStatuses} />
        </div>
        <TimeRangePicker value={range} onChange={setRange} />
      </div>

      <div className="overflow-hidden rounded-xl border border-border-subtle bg-bg-secondary">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="border-b border-border-subtle bg-bg-tertiary/30 text-text-tertiary">
              <tr className="text-[11px] uppercase tracking-wider">
                <th className="py-2.5 pl-4 pr-3 text-left font-medium">Канал</th>
                <th className="px-3 py-2.5 text-left font-medium">Статус</th>
                <th className="px-3 py-2.5 text-left font-medium">Новость</th>
                <th className="px-4 py-2.5 text-right font-medium">Получено</th>
                <th className="w-px px-3 py-2.5" />
              </tr>
            </thead>
            <tbody>
              {pageRows.map((m) => (
                <tr
                  key={m.id}
                  onClick={() => route.open(m.id)}
                  className="group cursor-pointer border-t border-border-subtle align-top transition-colors hover:bg-bg-tertiary/40"
                >
                  <td
                    className="py-3 pl-4 pr-3 whitespace-nowrap"
                    style={{ boxShadow: `inset 3px 0 0 ${messageStatusColor(m.status)}` }}
                  >
                    <div className="font-medium text-text-primary">{m.channel_title}</div>
                    <div className="mt-0.5 font-mono text-[11px] text-text-tertiary">{m.channel_key}</div>
                  </td>
                  <td className="px-3 py-3">
                    <StatusSelect status={m.status} onChange={(s) => changeStatus(m.id, s)} />
                  </td>
                  <td className="max-w-xl px-3 py-3">
                    <div className="flex items-start gap-2">
                      <div className="min-w-0">
                        <div className="font-medium text-text-primary">{m.title}</div>
                        <p className="mt-1 line-clamp-2 text-xs text-text-secondary">{m.text}</p>
                      </div>
                      {m.media.length > 0 && (
                        <ImageIcon size={14} className="mt-0.5 shrink-0 text-text-tertiary" />
                      )}
                    </div>
                  </td>
                  <td className="px-4 py-3 text-right whitespace-nowrap font-mono text-xs text-text-tertiary">
                    {fmtDate(m.received_at)}
                  </td>
                  <td className="px-3 py-3 text-right align-top">
                    <button
                      onClick={(e) => {
                        e.stopPropagation();
                        removeMessage(m.id);
                      }}
                      aria-label="Удалить"
                      title="Удалить"
                      className="cursor-pointer rounded-md p-1.5 text-text-tertiary opacity-0 transition-all hover:bg-danger/10 hover:text-danger group-hover:opacity-100"
                    >
                      <Trash2 size={14} />
                    </button>
                  </td>
                </tr>
              ))}
              {!loading && visible.length === 0 && (
                <tr>
                  <td colSpan={5} className="px-4 py-16">
                    <div className="flex flex-col items-center gap-2 text-center">
                      <Inbox size={24} className="text-text-tertiary" />
                      <p className="text-sm text-text-secondary">За период новостей нет</p>
                      <p className="text-xs text-text-tertiary">
                        Включите Live или расширьте диапазон — свежие посты каналов появятся здесь
                      </p>
                    </div>
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
        {visible.length > 10 && (
          <div className="border-t border-border-subtle px-4 py-2.5">
            <Pagination
              page={safePage}
              pageSize={pageSize}
              total={visible.length}
              onPageChange={setPage}
              onPageSizeChange={(s) => {
                setPageSize(s);
                setPage(0);
              }}
              label="Новостей на странице"
            />
          </div>
        )}
      </div>

      <MessageDialog
        message={selected}
        onClose={route.close}
        onDelete={removeMessage}
        onChangeStatus={changeStatus}
      />
      <NotFoundDialog
        open={notFound}
        onClose={route.close}
        text="Новости с таким id нет в выборке — возможно, она удалена."
      />
    </div>
  );
}

function LiveToggle({
  live,
  connected,
  onChange,
}: {
  live: boolean;
  connected: boolean;
  onChange: (v: boolean) => void;
}) {
  return (
    <div className="inline-flex items-center gap-2.5">
      <span
        className={cn(
          "h-2 w-2 rounded-full transition-colors",
          live && connected && "tc-live-dot bg-accent",
          live && !connected && "bg-[color:var(--color-st-pending)]",
          !live && "bg-text-tertiary/50",
        )}
      />
      <span className={cn("select-none text-sm", live ? "text-text-primary" : "text-text-secondary")}>
        Live
      </span>
      <Switch isSelected={live} onChange={onChange} aria-label="Live-режим" />
    </div>
  );
}

"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Bot, ChevronUp, MessagesSquare, RefreshCw, User, Wrench } from "lucide-react";

import { api } from "@/lib/api";
import { DISPLAY_TZ } from "@/lib/format";
import { toast } from "@/lib/toast";
import { cn } from "@/lib/utils";
import type { ChatMessage, ChatSession } from "@/lib/types";
import { useDialogRoute } from "@/lib/use-dialog-route";
import { PageHeader } from "@/components/PageHeader";
import { Button } from "@/components/ui/button";
import { CodeBlock } from "@/components/ui/CodeBlock";
import { Switch } from "@/components/ui/Switch";

const LONG = 600; // символов: длиннее — сворачиваем бабл (cron-преамбулы огромны)

function fmtTime(iso: string): string {
  return new Date(iso).toLocaleTimeString("ru-RU", {
    timeZone: DISPLAY_TZ, hour: "2-digit", minute: "2-digit",
  });
}

function fmtDay(iso: string): string {
  return new Date(iso).toLocaleDateString("ru-RU", {
    timeZone: DISPLAY_TZ, day: "2-digit", month: "long", year: "numeric",
  });
}

function dayKey(iso: string): string {
  return new Date(iso).toLocaleDateString("ru-RU", { timeZone: DISPLAY_TZ });
}

function sessionTitle(s: ChatSession): string {
  if (s.source === "telegram") return s.display_name || s.title || "TG-диалог";
  if (s.source === "cron") return s.title || "cron-прогон";
  return s.title || s.display_name || s.source;
}

export default function ChatPage() {
  const [sessions, setSessions] = useState<ChatSession[]>([]);
  const [unavailable, setUnavailable] = useState(false);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [hasMore, setHasMore] = useState(false);
  const [loadingSessions, setLoadingSessions] = useState(true);
  const [loadingMsgs, setLoadingMsgs] = useState(false);
  const [service, setService] = useState(false); // тула-вызовы + reasoning
  const scrollRef = useRef<HTMLDivElement>(null);

  // выбранная сессия ↔ URL /chat/{sid} (shallow, без ремоунта)
  const route = useDialogRoute("/chat");
  // дефолт: первая telegram-сессия, иначе первая в списке (самая свежая)
  const defaultSid = useMemo(() => {
    if (!sessions.length) return null;
    return (sessions.find((s) => s.source === "telegram") ?? sessions[0]).id;
  }, [sessions]);
  const activeSid = route.param ?? defaultSid;
  const active = useMemo(() => sessions.find((s) => s.id === activeSid) ?? null, [sessions, activeSid]);

  const loadSessions = useCallback(async () => {
    setLoadingSessions(true);
    try {
      const res = await api.listChatSessions();
      setSessions(res.sessions);
      setUnavailable(res.unavailable);
    } catch (e) {
      toast.error(`Не удалось загрузить сессии: ${e}`);
    } finally {
      setLoadingSessions(false);
    }
  }, []);

  useEffect(() => {
    loadSessions();
  }, [loadSessions]);

  // Загрузка хвоста выбранной сессии + автоскролл вниз.
  const loadMessages = useCallback(async (sid: string) => {
    setLoadingMsgs(true);
    try {
      const res = await api.getChatMessages(sid);
      setMessages(res.messages);
      setHasMore(res.has_more);
      requestAnimationFrame(() => {
        const el = scrollRef.current;
        if (el) el.scrollTop = el.scrollHeight;
      });
    } catch (e) {
      toast.error(`Не удалось загрузить переписку: ${e}`);
      setMessages([]);
      setHasMore(false);
    } finally {
      setLoadingMsgs(false);
    }
  }, []);

  useEffect(() => {
    if (activeSid) loadMessages(activeSid);
  }, [activeSid, loadMessages]);

  // «Показать раньше»: подгрузка более старых, курсор — id первого сообщения.
  const loadEarlier = useCallback(async () => {
    if (!activeSid || !messages.length) return;
    const el = scrollRef.current;
    const prevHeight = el?.scrollHeight ?? 0;
    try {
      const res = await api.getChatMessages(activeSid, messages[0].id);
      setMessages((cur) => [...res.messages, ...cur]);
      setHasMore(res.has_more);
      requestAnimationFrame(() => {
        // сохраняем позицию: не прыгаем к началу после вставки сверху
        if (el) el.scrollTop = el.scrollHeight - prevHeight;
      });
    } catch (e) {
      toast.error(`Не удалось подгрузить историю: ${e}`);
    }
  }, [activeSid, messages]);

  const refresh = useCallback(() => {
    loadSessions();
    if (activeSid) loadMessages(activeSid);
  }, [loadSessions, loadMessages, activeSid]);

  return (
    <div className="flex h-[calc(100dvh-3rem)] flex-col">
      <PageHeader
        title="Админ-чат"
        info="Переписка владельца с Hermes-ботом и cron-прогоны агента — читается напрямую из state.db Hermes (для дебага «когда бот делает ерунду»). Тумблер «служебные» показывает вызовы MCP-тулов и размышления модели. Данные — на момент открытия; «Обновить» перечитывает файл."
      >
        <label className="flex cursor-pointer select-none items-center gap-2 text-sm text-text-secondary">
          служебные
          <Switch isSelected={service} onChange={setService} aria-label="Показывать вызовы тулов и reasoning" />
        </label>
        <Button variant="outline" size="icon" onClick={refresh} aria-label="Обновить" title="Обновить">
          <RefreshCw size={15} className={loadingSessions || loadingMsgs ? "animate-spin" : ""} />
        </Button>
      </PageHeader>

      {unavailable ? (
        <div className="mt-4 flex flex-1 flex-col items-center justify-center gap-2 rounded-xl border border-dashed border-border-subtle text-center">
          <MessagesSquare size={26} className="text-text-tertiary" />
          <p className="text-sm text-text-secondary">Переписки пока нет</p>
          <p className="max-w-sm text-xs text-text-tertiary">
            Hermes ещё не вёл диалог, либо файл состояния недоступен. Появится после первого
            сообщения боту или прогона пайплайна.
          </p>
        </div>
      ) : (
        <div className="mt-4 flex min-h-0 flex-1 gap-3">
          {/* Левая панель — список сессий */}
          <aside className="hidden w-64 shrink-0 flex-col overflow-hidden rounded-xl border border-border-subtle bg-bg-secondary md:flex">
            <div className="border-b border-border-subtle px-3 py-2.5 text-xs font-medium uppercase tracking-wide text-text-tertiary">
              Сессии
            </div>
            <div className="min-h-0 flex-1 overflow-y-auto p-1.5">
              {loadingSessions && sessions.length === 0 ? (
                <div className="space-y-1.5 p-1.5">
                  {[0, 1, 2].map((i) => (
                    <div key={i} className="h-12 animate-pulse rounded-lg bg-bg-tertiary/40" />
                  ))}
                </div>
              ) : (
                sessions.map((s) => (
                  <SessionRow
                    key={s.id}
                    s={s}
                    active={s.id === activeSid}
                    onClick={() => route.open(s.id)}
                  />
                ))
              )}
            </div>
          </aside>

          {/* Правая панель — баблы */}
          <section className="flex min-w-0 flex-1 flex-col overflow-hidden rounded-xl border border-border-subtle bg-bg-secondary">
            {active && (
              <div className="flex items-center gap-2 border-b border-border-subtle px-4 py-2.5">
                <SourceBadge source={active.source} />
                <span className="truncate text-sm font-medium text-text-primary">{sessionTitle(active)}</span>
                <span className="ml-auto shrink-0 text-xs text-text-tertiary">
                  {active.message_count} сообщ.
                </span>
              </div>
            )}
            <div ref={scrollRef} className="min-h-0 flex-1 space-y-1 overflow-y-auto px-4 py-4">
              {loadingMsgs && messages.length === 0 ? (
                <div className="space-y-3">
                  {[0, 1, 2].map((i) => (
                    <div key={i} className={cn("flex", i % 2 ? "justify-end" : "justify-start")}>
                      <div className="h-12 w-56 animate-pulse rounded-2xl bg-bg-tertiary/40" />
                    </div>
                  ))}
                </div>
              ) : messages.length === 0 ? (
                <p className="grid h-full place-items-center text-sm text-text-tertiary">
                  В этой сессии нет сообщений
                </p>
              ) : (
                <>
                  {hasMore && (
                    <div className="flex justify-center pb-2">
                      <Button variant="outline" size="sm" onClick={loadEarlier} className="gap-1.5">
                        <ChevronUp size={14} />
                        Показать раньше
                      </Button>
                    </div>
                  )}
                  <Thread messages={messages} service={service} />
                </>
              )}
            </div>
          </section>
        </div>
      )}
    </div>
  );
}

function SessionRow({ s, active, onClick }: { s: ChatSession; active: boolean; onClick: () => void }) {
  return (
    <button
      onClick={onClick}
      className={cn(
        "flex w-full items-start gap-2 rounded-lg px-2.5 py-2 text-left transition-colors",
        active ? "bg-bg-tertiary" : "hover:bg-bg-tertiary/50",
      )}
    >
      <SourceBadge source={s.source} />
      <div className="min-w-0 flex-1">
        <div className="truncate text-sm text-text-primary">{sessionTitle(s)}</div>
        <div className="mt-0.5 flex items-center gap-1.5 text-[11px] text-text-tertiary">
          <span className="tabular-nums">{new Date(s.started_at).toLocaleString("ru-RU", {
            timeZone: DISPLAY_TZ, day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit",
          })}</span>
          <span>·</span>
          <span className="tabular-nums">{s.message_count}</span>
        </div>
      </div>
    </button>
  );
}

function SourceBadge({ source }: { source: string }) {
  const cron = source === "cron";
  return (
    <span
      className={cn(
        "grid h-6 w-6 shrink-0 place-items-center rounded-md",
        cron ? "bg-st-archived/15 text-st-archived" : "bg-accent/15 text-accent",
      )}
      title={cron ? "cron-прогон" : "Telegram"}
    >
      {cron ? <Wrench size={13} /> : <MessagesSquare size={13} />}
    </span>
  );
}

/* Лента сообщений с разделителями дней. Служебные (tool-вызовы/результаты, reasoning) — по тумблеру. */
function Thread({ messages, service }: { messages: ChatMessage[]; service: boolean }) {
  let lastDay = "";
  return (
    <>
      {messages.map((m) => {
        const day = dayKey(m.timestamp);
        const sep = day !== lastDay ? ((lastDay = day), m.timestamp) : null;
        return (
          <div key={m.id}>
            {sep && (
              <div className="my-3 flex items-center justify-center">
                <span className="rounded-full bg-bg-tertiary px-2.5 py-0.5 text-[11px] text-text-tertiary">
                  {fmtDay(sep)}
                </span>
              </div>
            )}
            <MessageItem m={m} service={service} />
          </div>
        );
      })}
    </>
  );
}

function MessageItem({ m, service }: { m: ChatMessage; service: boolean }) {
  if (m.role === "tool") {
    if (!service) return null;
    return (
      <ServiceInsert
        icon={<Wrench size={12} />}
        title={m.tool_name || "результат тула"}
        body={m.content}
        resetKey={String(m.id)}
      />
    );
  }

  if (m.role === "user") {
    return <Bubble side="owner" text={m.content} time={fmtTime(m.timestamp)} id={m.id} />;
  }

  // assistant: сам ответ + (по тумблеру) его tool-вызовы и reasoning
  return (
    <div className="space-y-1">
      {m.content && <Bubble side="hermes" text={m.content} time={fmtTime(m.timestamp)} id={m.id} />}
      {service &&
        m.tool_calls.map((tc, i) => (
          <ServiceInsert
            key={i}
            icon={<Wrench size={12} />}
            title={`вызов: ${tc.name}`}
            body={tc.arguments}
            resetKey={`${m.id}-${i}`}
          />
        ))}
      {service && m.reasoning && (
        <ServiceInsert icon={<Bot size={12} />} title="reasoning" body={m.reasoning} resetKey={`r-${m.id}`} />
      )}
    </div>
  );
}

function Bubble({ side, text, time, id }: { side: "owner" | "hermes"; text: string; time: string; id: number }) {
  const [expanded, setExpanded] = useState(false);
  const owner = side === "owner";
  const long = text.length > LONG;
  const shown = long && !expanded ? text.slice(0, LONG) + "…" : text;
  return (
    <div className={cn("flex", owner ? "justify-end" : "justify-start")}>
      <div className={cn("flex max-w-[78%] items-end gap-1.5", owner && "flex-row-reverse")}>
        <span
          className={cn(
            "grid h-6 w-6 shrink-0 place-items-center rounded-full",
            owner ? "bg-accent/15 text-accent" : "bg-bg-tertiary text-text-secondary",
          )}
        >
          {owner ? <User size={13} /> : <Bot size={13} />}
        </span>
        <div
          className={cn(
            "rounded-2xl px-3.5 py-2 text-sm leading-relaxed whitespace-pre-wrap break-words",
            owner
              ? "bg-accent text-on-accent"
              : "border border-border-subtle bg-bg-tertiary text-text-primary",
          )}
        >
          {shown}
          {long && (
            <button
              onClick={() => setExpanded((v) => !v)}
              className={cn(
                "ml-1 text-xs underline underline-offset-2 opacity-80 hover:opacity-100",
                owner ? "text-on-accent" : "text-accent",
              )}
            >
              {expanded ? "свернуть" : "показать полностью"}
            </button>
          )}
          <span
            className={cn(
              "mt-0.5 block text-[11px] tabular-nums",
              owner ? "text-on-accent/70" : "text-text-tertiary",
            )}
          >
            {time}
          </span>
        </div>
      </div>
    </div>
  );
}

/* Служебная центр-вставка (tool-вызов/результат/reasoning) — компактная, тело в CodeBlock. */
function ServiceInsert({
  icon,
  title,
  body,
  resetKey,
}: {
  icon: React.ReactNode;
  title: string;
  body: string;
  resetKey: string;
}) {
  return (
    <div className="mx-auto max-w-[88%] py-1">
      <div className="rounded-lg border border-border-subtle/70 bg-bg px-3 py-2">
        <div className="flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-wide text-text-tertiary">
          <span className="text-text-tertiary">{icon}</span>
          <span className="truncate font-mono normal-case">{title}</span>
        </div>
        {body && (
          <div className="mt-1.5">
            <CodeBlock code={body} showLabel="показать" hideLabel="скрыть" resetKey={resetKey} maxHeightClass="max-h-56" />
          </div>
        )}
      </div>
    </div>
  );
}

"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ChevronUp, MessagesSquare, RefreshCw, Wrench } from "lucide-react";

import { api } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { toast } from "@/lib/toast";
import { cn } from "@/lib/utils";
import type { ChatMessage, ChatSession, HermesInstance } from "@/lib/types";
import { useDialogRoute } from "@/lib/use-dialog-route";
import { Thread } from "@/components/chat/Thread";
import { PageHeader } from "@/components/PageHeader";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/Switch";
import { PillTabsList, PillTabsTrigger, Tabs } from "@/components/ui/tabs";

function sessionTitle(s: ChatSession): string {
  if (s.source === "telegram") return s.display_name || s.title || "TG-диалог";
  if (s.source === "cron") return s.title || "cron-прогон";
  return s.title || s.display_name || s.source;
}

export default function ChatPage() {
  const [instance, setInstance] = useState<HermesInstance>("personal");
  const [sessions, setSessions] = useState<ChatSession[]>([]);
  const [unavailable, setUnavailable] = useState(false);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [hasMore, setHasMore] = useState(false);
  const [loadingSessions, setLoadingSessions] = useState(true);
  const [loadingMsgs, setLoadingMsgs] = useState(false);
  const [service, setService] = useState(false); 
  const scrollRef = useRef<HTMLDivElement>(null);

  const route = useDialogRoute("/chat");

  const defaultSid = useMemo(() => {
    if (!sessions.length) return null;
    return (sessions.find((s) => s.source === "telegram") ?? sessions[0]).id;
  }, [sessions]);
  const activeSid = route.param ?? defaultSid;
  const active = useMemo(() => sessions.find((s) => s.id === activeSid) ?? null, [sessions, activeSid]);

  const loadSessions = useCallback(async () => {
    setLoadingSessions(true);
    try {
      const res = await api.listChatSessions(instance);
      setSessions(res.sessions);
      setUnavailable(res.unavailable);
    } catch (e) {
      toast.error(`Не удалось загрузить сессии: ${e}`);
    } finally {
      setLoadingSessions(false);
    }
  }, [instance]);

  useEffect(() => {
    loadSessions();
  }, [loadSessions]);

  const loadMessages = useCallback(async (sid: string) => {
    setLoadingMsgs(true);
    try {
      const res = await api.getChatMessages(instance, sid);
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
  }, [instance]);

  useEffect(() => {
    if (activeSid) loadMessages(activeSid);
  }, [activeSid, loadMessages]);

  const loadEarlier = useCallback(async () => {
    if (!activeSid || !messages.length) return;
    const el = scrollRef.current;
    const prevHeight = el?.scrollHeight ?? 0;
    try {
      const res = await api.getChatMessages(instance, activeSid, messages[0].id);
      setMessages((cur) => [...res.messages, ...cur]);
      setHasMore(res.has_more);
      requestAnimationFrame(() => {

        if (el) el.scrollTop = el.scrollHeight - prevHeight;
      });
    } catch (e) {
      toast.error(`Не удалось подгрузить историю: ${e}`);
    }
  }, [activeSid, instance, messages]);

  const selectInstance = (value: string) => {
    setInstance(value as HermesInstance);
    setSessions([]);
    setMessages([]);
    setUnavailable(false);
    route.close();
  };

  const refresh = useCallback(() => {
    loadSessions();
    if (activeSid) loadMessages(activeSid);
  }, [loadSessions, loadMessages, activeSid]);

  return (
    <div className="flex h-[calc(100dvh-3rem)] flex-col">
      <PageHeader
        title="Чаты с агентами"
        info="Переписка читается из отдельного state.db выбранного агента. Личный Hermes и редактор канала не делят сессии или память. Тумблер «служебные» показывает вызовы MCP-тулов и reasoning."
      >
        <Tabs value={instance} onValueChange={selectInstance}>
          <PillTabsList>
            <PillTabsTrigger value="personal">Личный Hermes</PillTabsTrigger>
            <PillTabsTrigger value="editorial">Редактор канала</PillTabsTrigger>
          </PillTabsList>
        </Tabs>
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
          <span className="tabular-nums">{formatDateTime(s.started_at)}</span>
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

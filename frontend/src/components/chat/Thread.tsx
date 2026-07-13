"use client";

import { useState } from "react";
import { Bot, User, Wrench } from "lucide-react";

import { DISPLAY_TZ, formatDay, formatTime } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { ChatMessage } from "@/lib/types";
import { CodeBlock } from "@/components/ui/CodeBlock";

const LONG = 600; // символов: длиннее — сворачиваем бабл (cron-преамбулы огромны)

// Ключ группировки по дню (только для разделителей — не отображается).
function dayKey(iso: string): string {
  return new Date(iso).toLocaleDateString("ru-RU", { timeZone: DISPLAY_TZ });
}

/* Лента сообщений с разделителями дней. Служебные (tool-вызовы/результаты, reasoning) — по тумблеру. */
export function Thread({ messages, service }: { messages: ChatMessage[]; service: boolean }) {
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
                  {formatDay(sep)}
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
    return <Bubble side="owner" text={m.content} time={formatTime(m.timestamp)} id={m.id} />;
  }

  // assistant: сам ответ + (по тумблеру) его tool-вызовы и reasoning
  return (
    <div className="space-y-1">
      {m.content && <Bubble side="hermes" text={m.content} time={formatTime(m.timestamp)} id={m.id} />}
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

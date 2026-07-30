"use client";

import { useCallback, useEffect, useMemo, useState } from "react";

import { api } from "@/lib/api";
import { confirmAction } from "@/lib/confirm";
import { toast } from "@/lib/toast";
import { cn } from "@/lib/utils";
import type { AgentMode, AgentTool } from "@/lib/types";
import { usedAgo, usedExact } from "@/lib/usedAgo";
import { Button } from "@/components/ui/button";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";

interface Props {
  agentKey: string;
  modes: AgentMode[];
}

/**
 * Инструменты агента по режимам работы.
 *
 * Выключить можно только то, что уже разрешено кодом: сервер отдаёт 422 на попытку тронуть тул вне
 * потолка режима, и этот экран не пытается такую попытку скрыть — тост показывает серверный текст
 * как есть.
 */
export function AgentToolsTab({ agentKey, modes }: Props) {
  const [mode, setMode] = useState(modes[0]?.profile ?? "");
  const [tools, setTools] = useState<AgentTool[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState<string | null>(null);
  const [showQuiet, setShowQuiet] = useState(false);

  const load = useCallback(async () => {
    if (!mode) return;
    setLoading(true);
    try {
      setTools(await api.getAgentTools(agentKey, mode));
    } catch (e) {
      toast.error(`Не удалось загрузить инструменты: ${e}`);
    } finally {
      setLoading(false);
    }
  }, [agentKey, mode]);

  useEffect(() => {
    load();
  }, [load]);

  const toggle = async (tool: AgentTool) => {
    if (tool.enabled) {
      const ok = await confirmAction({
        title: `Выключить ${tool.name}?`,
        message:
          "Агент перестанет получать этот инструмент. Вызвать его нельзя будет сразу, " +
          "а из списка он уйдёт со следующей сессии агента — Hermes кэширует список инструментов.",
        confirmLabel: "Выключить",
        variant: "destructive",
      });
      if (!ok) return;
    }
    setBusy(tool.name);
    try {
      await api.setAgentTool(agentKey, mode, tool.name, {
        enabled: !tool.enabled,
        reason: "",
      });
      toast.success(tool.enabled ? `${tool.name} выключен` : `${tool.name} включён`);
      await load();
    } catch (e) {
      toast.error(`${e}`);
    } finally {
      setBusy(null);
    }
  };

  // Сворачиваем ТОЛЬКО выключенное. «Ни разу не вызывался» — не повод прятать: владелец приходит
  // сюда именно посмотреть, чем агент вообще располагает, и на свежей установке не вызывалось ещё
  // ничего.
  const { enabled, disabled } = useMemo(() => {
    const enabledList: AgentTool[] = [];
    const disabledList: AgentTool[] = [];
    for (const t of tools) (t.enabled ? enabledList : disabledList).push(t);
    return { enabled: enabledList, disabled: disabledList };
  }, [tools]);

  const groups = useMemo(() => {
    const visible = showQuiet ? tools : enabled;
    const by = new Map<string, AgentTool[]>();
    for (const t of visible) by.set(t.category, [...(by.get(t.category) ?? []), t]);
    return [...by.entries()];
  }, [tools, enabled, showQuiet]);

  return (
    <div className="flex flex-col gap-4">
      {modes.length > 1 && (
        <div className="flex flex-col gap-1.5">
          <span className="text-[11px] font-semibold uppercase tracking-[0.12em] text-text-secondary">
            Режим работы
          </span>
          <Tabs value={mode} onValueChange={setMode}>
            <TabsList>
              {modes.map((m) => (
                <TabsTrigger key={m.profile} value={m.profile}>
                  {m.label}
                </TabsTrigger>
              ))}
            </TabsList>
          </Tabs>
        </div>
      )}

      {loading && <p className="text-sm text-text-secondary">Загружаю инструменты…</p>}

      {!loading && tools.length === 0 && (
        <p className="text-sm text-text-secondary">
          У этого режима нет инструментов. Их набор задаётся в коде и проходит ревью.
        </p>
      )}

      {groups.map(([category, items]) => (
        <section key={category} className="flex flex-col gap-1">
          <h3 className="px-1 text-[11px] font-semibold uppercase tracking-[0.12em] text-text-secondary">
            {category}
          </h3>
          <ul className="divide-y divide-border-subtle rounded-md border border-border-subtle">
            {items.map((t) => (
              <li key={t.name} className="flex items-start gap-3 p-3">
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <code
                      className={cn(
                        "text-sm",
                        !t.enabled && "text-text-secondary line-through",
                      )}
                    >
                      {t.name}
                    </code>
                    {!t.enabled && (
                      <span className="rounded-sm bg-muted px-1.5 py-0.5 text-[11px] text-text-secondary">
                        выключен
                      </span>
                    )}
                  </div>
                  <p className="mt-0.5 line-clamp-2 text-xs text-text-secondary">
                    {t.description}
                  </p>
                  {!t.enabled && t.reason && (
                    <p className="mt-1 text-xs text-text-secondary">Причина: {t.reason}</p>
                  )}
                </div>
                <span
                  className="shrink-0 pt-0.5 text-xs tabular-nums text-text-secondary"
                  title={t.last_used_at ? usedExact(t.last_used_at) : "ни разу не вызывался"}
                >
                  {t.last_used_at ? usedAgo(t.last_used_at) : "—"}
                </span>
                <Button
                  variant={t.enabled ? "outline" : "default"}
                  size="sm"
                  disabled={busy === t.name}
                  onClick={() => toggle(t)}
                >
                  {t.enabled ? "Выключить" : "Включить"}
                </Button>
              </li>
            ))}
          </ul>
        </section>
      ))}

      {disabled.length > 0 && (
        <Button
          variant="ghost"
          size="sm"
          className="self-start"
          onClick={() => setShowQuiet((v) => !v)}
        >
          {showQuiet ? "Скрыть выключенные" : `Выключенные (${disabled.length})`}
        </Button>
      )}
    </div>
  );
}

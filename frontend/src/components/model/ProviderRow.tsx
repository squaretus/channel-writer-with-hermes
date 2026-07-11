"use client";

import { AlertTriangle, ArrowDown, ArrowUp, ChevronRight } from "lucide-react";

import type { LlmProvider } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Pill } from "@/components/ui/Pill";
import { Switch } from "@/components/ui/Switch";
import { type Role, StatusChip, statusSummary } from "./status";

/** Компактная строка провайдера: «какая цепочка и жива ли» одним взглядом.
 * Всё редактирование — в деталке (клик по строке → /model/{id}); здесь только операции
 * списка (порядок в цепочке) и частый тумблер enabled. */
export function ProviderRow({
  p,
  role,
  onToggle,
  onUp,
  onDown,
  onOpen,
  reorderable = true,
}: {
  p: LlmProvider;
  role: Role | null;
  onToggle: (v: boolean) => void;
  onUp: () => void;
  onDown: () => void;
  onOpen: () => void;
  reorderable?: boolean; // чат — цепочка (стрелки), эмбеддинг — без порядка
}) {
  const summary = statusSummary(p);
  const noModel = !p.model;
  return (
    <div
      onClick={onOpen}
      className="group flex cursor-pointer items-center gap-3 rounded-xl border border-border-subtle bg-bg-secondary px-4 py-3 transition-colors hover:border-input"
    >
      <div className="flex min-w-0 flex-1 flex-wrap items-center gap-x-3 gap-y-1">
        <div className="flex min-w-0 items-center gap-2">
          <span className="truncate font-medium text-text-primary">{p.label}</span>
          {role && <Pill tone={role.tone}>{role.text}</Pill>}
          {noModel && (
            <Pill tone="warning" className="cursor-help" title="Выберите модель, чтобы включить провайдер">
              <AlertTriangle size={11} />
              нет модели
            </Pill>
          )}
          <StatusChip p={p} />
        </div>
        <div className="flex min-w-0 items-center gap-2 text-xs">
          <span className="truncate font-mono text-text-secondary">{p.model || "—"}</span>
          {summary && <span className="hidden truncate text-text-tertiary sm:inline">· {summary}</span>}
        </div>
      </div>

      <div className="flex shrink-0 items-center gap-1" onClick={(e) => e.stopPropagation()}>
        {reorderable && (
          <>
            <Button variant="ghost" size="icon" onClick={onUp} title="Выше в цепочке" aria-label="Выше в цепочке">
              <ArrowUp size={14} />
            </Button>
            <Button variant="ghost" size="icon" onClick={onDown} title="Ниже в цепочке" aria-label="Ниже в цепочке">
              <ArrowDown size={14} />
            </Button>
          </>
        )}
        <Switch
          isSelected={p.enabled}
          onChange={onToggle}
          isDisabled={noModel}
          aria-label="Включить провайдер"
        />
      </div>
      <ChevronRight
        size={16}
        className="shrink-0 text-text-tertiary transition-transform group-hover:translate-x-0.5"
      />
    </div>
  );
}

"use client";

import { ArrowDown, ArrowUp, ChevronRight } from "lucide-react";

import type { LlmProvider } from "@/lib/types";
import { Button } from "@/components/ui/button";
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
}: {
  p: LlmProvider;
  role: Role;
  onToggle: (v: boolean) => void;
  onUp: () => void;
  onDown: () => void;
  onOpen: () => void;
}) {
  const summary = statusSummary(p);
  return (
    <div
      onClick={onOpen}
      className="group flex cursor-pointer items-center gap-3 rounded-xl border border-border-subtle bg-bg-secondary px-4 py-3 transition-colors hover:border-input"
    >
      <div className="flex min-w-0 flex-1 flex-wrap items-center gap-x-3 gap-y-1">
        <div className="flex min-w-0 items-center gap-2">
          <span className="truncate font-medium text-text-primary">{p.label}</span>
          <span className={`shrink-0 rounded-md px-1.5 py-0.5 text-[11px] font-medium ${role.cls}`}>
            {role.text}
          </span>
          <StatusChip p={p} />
        </div>
        <div className="flex min-w-0 items-center gap-2 text-xs">
          <span className="truncate font-mono text-text-secondary">{p.model}</span>
          {summary && <span className="hidden truncate text-text-tertiary sm:inline">· {summary}</span>}
        </div>
      </div>

      <div className="flex shrink-0 items-center gap-1" onClick={(e) => e.stopPropagation()}>
        <Button variant="ghost" size="icon" onClick={onUp} title="Выше в цепочке" aria-label="Выше в цепочке">
          <ArrowUp size={14} />
        </Button>
        <Button variant="ghost" size="icon" onClick={onDown} title="Ниже в цепочке" aria-label="Ниже в цепочке">
          <ArrowDown size={14} />
        </Button>
        <Switch isSelected={p.enabled} onChange={onToggle} aria-label="Включить провайдер" />
      </div>
      <ChevronRight
        size={16}
        className="shrink-0 text-text-tertiary transition-transform group-hover:translate-x-0.5"
      />
    </div>
  );
}

"use client";

import { ChevronDown } from "lucide-react";

import { messageStatusColor, messageStatusLabel } from "@/components/StatusPill";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";

// Пункты меню ручных переходов. ИСТОЧНИК ИСТИНЫ — MANUAL_TRANSITIONS на сервере
// (backend/app/services/messages.py): PATCH проверяет переход и отдаёт 422 на запрещённый;
// здесь только зеркало для отрисовки меню. В posted вручную нельзя — его ставит система.
const TRANSITIONS: Record<string, string[]> = {
  pending: ["rejected", "archived"],
  rejected: ["pending", "archived"],
  archived: ["pending", "rejected"],
  posted: ["pending"],
};

/** Inline-смена статуса новости: пилюля-триггер → dropdown целевых статусов, PATCH без кнопок
 * сохранения (оптимистику делает страница). stopPropagation — чтобы клик не открывал строку. */
export function StatusSelect({
  status,
  onChange,
  align = "start",
}: {
  status: string;
  onChange: (next: string) => void;
  align?: "start" | "end";
}) {
  const color = messageStatusColor(status);
  const targets = TRANSITIONS[status] ?? [];

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <button
          onClick={(e) => e.stopPropagation()}
          aria-label="Сменить статус"
          title="Сменить статус"
          className="group/st inline-flex cursor-pointer items-center gap-1.5 rounded-full border px-2 py-0.5 text-[11px] font-medium whitespace-nowrap outline-none transition-shadow focus-visible:ring-2 focus-visible:ring-ring/50"
          style={{
            color,
            borderColor: `color-mix(in srgb, ${color} 35%, transparent)`,
            background: `color-mix(in srgb, ${color} 12%, transparent)`,
          }}
        >
          <span className="h-1.5 w-1.5 rounded-full" style={{ background: color }} />
          {messageStatusLabel(status)}
          <ChevronDown
            size={11}
            className="opacity-40 transition-opacity group-hover/st:opacity-90"
          />
        </button>
      </DropdownMenuTrigger>
      {/* портал в React-дереве строки: гасим клики, чтобы не открывалась модалка строки */}
      <DropdownMenuContent align={align} className="min-w-44" onClick={(e) => e.stopPropagation()}>
        <DropdownMenuLabel>Сменить статус</DropdownMenuLabel>
        {targets.map((t) => (
          <DropdownMenuItem key={t} onSelect={() => onChange(t)}>
            <span className="flex items-center gap-2">
              <span
                className="h-2 w-2 shrink-0 rounded-full"
                style={{ backgroundColor: messageStatusColor(t) }}
              />
              {messageStatusLabel(t)}
            </span>
          </DropdownMenuItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

"use client";

import { useEffect, useMemo, useState } from "react";
import * as Popover from "@radix-ui/react-popover";
import { DayPicker } from "react-day-picker";
import { ru } from "date-fns/locale";
import { endOfDay, format, isValid, startOfDay, subDays, subHours, subMinutes } from "date-fns";
import { ChevronDown, Clock } from "lucide-react";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

/**
 * Date-range picker (портирован из blik-server, тема — под наш проект).
 * Значение: preset-строка (`'1h'`…) или ISO-tuple `[startISO, endISO]`.
 * Presets / calendar / recent в поповере. Коммит — «Применить».
 */

interface Props {
  value: string | [string, string];
  onChange: (next: string | [string, string]) => void;
  className?: string;
}

type PresetKey = "1h" | "3h" | "6h" | "12h" | "24h" | "day" | "7d" | "30d";

interface Preset {
  key: PresetKey;
  label: string;
  range: () => [Date, Date];
}

const PRESETS: Preset[] = [
  { key: "1h", label: "1 час", range: () => [subHours(new Date(), 1), new Date()] },
  { key: "3h", label: "3 часа", range: () => [subHours(new Date(), 3), new Date()] },
  { key: "6h", label: "6 часов", range: () => [subHours(new Date(), 6), new Date()] },
  { key: "12h", label: "12 часов", range: () => [subHours(new Date(), 12), new Date()] },
  { key: "24h", label: "24 часа", range: () => [subHours(new Date(), 24), new Date()] },
  { key: "day", label: "Сегодня", range: () => [startOfDay(new Date()), endOfDay(new Date())] },
  { key: "7d", label: "7 дней", range: () => [subDays(new Date(), 7), new Date()] },
  { key: "30d", label: "30 дней", range: () => [subDays(new Date(), 30), new Date()] },
];

const RECENT_KEY = "tgchan.recent_ranges";

type StoredItem =
  | { kind: "preset"; preset: PresetKey }
  | { kind: "range"; from: string; to: string };

function readRecent(): StoredItem[] {
  if (typeof window === "undefined") return [];
  try {
    const parsed = JSON.parse(window.localStorage.getItem(RECENT_KEY) ?? "[]");
    if (!Array.isArray(parsed)) return [];
    return parsed.filter((i): i is StoredItem => {
      if (!i || typeof i !== "object") return false;
      if (i.kind === "preset") return typeof i.preset === "string";
      if (i.kind === "range") return isValid(new Date(i.from)) && isValid(new Date(i.to));
      return false;
    });
  } catch {
    return [];
  }
}

function pushRecent(item: StoredItem): void {
  if (typeof window === "undefined") return;
  const key = JSON.stringify(item);
  const list = readRecent().filter((x) => JSON.stringify(x) !== key);
  list.unshift(item);
  try {
    window.localStorage.setItem(RECENT_KEY, JSON.stringify(list.slice(0, 4)));
  } catch {
    /* ignore quota */
  }
}

function fmt(d: Date, f: string): string {
  return isValid(d) ? format(d, f, { locale: ru }) : "";
}

function valueToPreset(v: string | [string, string]): PresetKey | null {
  if (typeof v !== "string") return null;
  return PRESETS.some((p) => p.key === v) ? (v as PresetKey) : null;
}

function valueToDates(v: string | [string, string]): [Date, Date] {
  if (typeof v === "string") {
    const p = PRESETS.find((x) => x.key === v);
    return p ? p.range() : [subHours(new Date(), 24), new Date()];
  }
  const a = new Date(v[0]);
  const b = new Date(v[1]);
  return isValid(a) && isValid(b) ? [a, b] : [subHours(new Date(), 24), new Date()];
}

function describeTrigger(v: string | [string, string]): string {
  if (typeof v === "string") return PRESETS.find((p) => p.key === v)?.label ?? v;
  const a = new Date(v[0]);
  const b = new Date(v[1]);
  if (!isValid(a) || !isValid(b)) return "Диапазон";
  return `${fmt(a, "d MMM HH:mm")} → ${fmt(b, "d MMM HH:mm")}`;
}

function describeRecent(item: StoredItem): string {
  if (item.kind === "preset") return PRESETS.find((p) => p.key === item.preset)?.label ?? item.preset;
  return `${fmt(new Date(item.from), "d MMM HH:mm")} → ${fmt(new Date(item.to), "d MMM HH:mm")}`;
}

export function TimeRangePicker({ value, onChange, className }: Props) {
  const [open, setOpen] = useState(false);
  const initial = useMemo(() => valueToDates(value), [value]);
  const [draftPreset, setDraftPreset] = useState<PresetKey | null>(valueToPreset(value));
  const [draftStart, setDraftStart] = useState<Date>(initial[0]);
  const [draftEnd, setDraftEnd] = useState<Date>(initial[1]);
  const [month, setMonth] = useState<Date>(initial[1]);
  const [recent, setRecent] = useState<StoredItem[]>([]);

  useEffect(() => {
    if (!open) return;
    const [s, e] = valueToDates(value);
    setDraftStart(s);
    setDraftEnd(e);
    setMonth(e);
    setDraftPreset(valueToPreset(value));
    setRecent(readRecent());
  }, [open, value]);

  const pickPreset = (p: Preset) => {
    const [s, e] = p.range();
    setDraftStart(s);
    setDraftEnd(e);
    setDraftPreset(p.key);
    setMonth(e);
  };

  const updateStart = (d: Date) => {
    if (!isValid(d)) return;
    setDraftStart(d);
    setDraftPreset(null);
  };
  const updateEnd = (d: Date) => {
    if (!isValid(d)) return;
    setDraftEnd(d);
    setDraftPreset(null);
  };

  const apply = () => {
    if (draftPreset) {
      onChange(draftPreset);
      pushRecent({ kind: "preset", preset: draftPreset });
    } else {
      if (!isValid(draftStart) || !isValid(draftEnd) || draftEnd <= draftStart) return;
      const tuple: [string, string] = [draftStart.toISOString(), draftEnd.toISOString()];
      onChange(tuple);
      pushRecent({ kind: "range", from: tuple[0], to: tuple[1] });
    }
    setOpen(false);
  };

  const applyRecent = (item: StoredItem) => {
    onChange(item.kind === "preset" ? item.preset : [item.from, item.to]);
    setOpen(false);
  };

  return (
    <Popover.Root open={open} onOpenChange={setOpen}>
      <Popover.Trigger asChild>
        <Button variant="secondary" className={cn("gap-2 font-normal", className)}>
          <Clock size={14} className="text-text-tertiary" />
          <span className="text-text-primary">{describeTrigger(value)}</span>
          <ChevronDown
            size={14}
            className={cn("text-text-tertiary transition-transform", open && "rotate-180")}
          />
        </Button>
      </Popover.Trigger>

      <Popover.Portal>
        <Popover.Content
          align="end"
          sideOffset={8}
          className={cn(
            "z-50 w-[420px] max-w-[calc(100vw-2rem)] rounded-xl border border-border-subtle",
            "bg-bg-secondary shadow-2xl shadow-black/40 outline-none",
          )}
        >
          <div className="px-4 pt-4">
            <p className="mb-2 text-[10px] font-semibold uppercase tracking-wider text-text-tertiary">
              Быстрые периоды
            </p>
            <div className="grid grid-cols-4 gap-1.5">
              {PRESETS.map((p) => {
                const active = draftPreset === p.key;
                return (
                  <button
                    key={p.key}
                    type="button"
                    onClick={() => pickPreset(p)}
                    className={cn(
                      "rounded-md px-2 py-1.5 text-xs font-medium transition-colors cursor-pointer",
                      "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/40",
                      active
                        ? "bg-accent text-[color:var(--color-on-accent)]"
                        : "bg-bg-tertiary text-text-secondary hover:text-text-primary",
                    )}
                  >
                    {p.label}
                  </button>
                );
              })}
            </div>
          </div>

          <div className="mt-4 border-t border-border-subtle px-4 py-3">
            <p className="mb-2 text-[10px] font-semibold uppercase tracking-wider text-text-tertiary">
              Произвольный диапазон
            </p>
            <DayPicker
              mode="range"
              locale={ru}
              month={month}
              onMonthChange={setMonth}
              selected={
                isValid(draftStart) && isValid(draftEnd) ? { from: draftStart, to: draftEnd } : undefined
              }
              onSelect={(range) => {
                if (!range) return;
                if (range.from) {
                  const n = new Date(draftStart);
                  n.setFullYear(range.from.getFullYear(), range.from.getMonth(), range.from.getDate());
                  updateStart(n);
                }
                if (range.to) {
                  const n = new Date(draftEnd);
                  n.setFullYear(range.to.getFullYear(), range.to.getMonth(), range.to.getDate());
                  updateEnd(n);
                }
              }}
              showOutsideDays={false}
              classNames={{
                root: "text-sm",
                month_caption: "flex items-center justify-between px-1 pb-2",
                caption_label: "text-sm font-medium text-text-primary capitalize",
                nav: "flex items-center gap-1",
                button_previous:
                  "inline-flex h-7 w-7 items-center justify-center rounded-md text-text-tertiary hover:bg-bg-tertiary hover:text-text-primary cursor-pointer",
                button_next:
                  "inline-flex h-7 w-7 items-center justify-center rounded-md text-text-tertiary hover:bg-bg-tertiary hover:text-text-primary cursor-pointer",
                month_grid: "w-full border-collapse",
                weekdays: "grid grid-cols-7",
                weekday: "text-[10px] font-medium uppercase tracking-wider text-text-tertiary py-1 text-center",
                week: "grid grid-cols-7 mt-0.5",
                day: "p-0",
                day_button:
                  "h-8 w-full inline-flex items-center justify-center rounded-md text-xs text-text-secondary transition-colors hover:bg-bg-tertiary hover:text-text-primary cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/40",
                selected: "[&_button]:bg-accent/15 [&_button]:text-text-primary",
                range_start: "[&_button]:bg-accent [&_button]:text-[color:var(--color-on-accent)]",
                range_end: "[&_button]:bg-accent [&_button]:text-[color:var(--color-on-accent)]",
                range_middle: "[&_button]:bg-accent/15 [&_button]:rounded-none [&_button]:text-text-primary",
                today: "[&_button]:ring-1 [&_button]:ring-accent/40",
                outside: "opacity-40",
                disabled: "opacity-30 pointer-events-none",
              }}
              components={{
                Chevron: ({ orientation }) => (
                  <ChevronDown
                    size={14}
                    className={cn(orientation === "left" && "rotate-90", orientation === "right" && "-rotate-90")}
                  />
                ),
              }}
            />

            <div className="mt-3 grid grid-cols-[auto_1fr] items-center gap-x-3 gap-y-2">
              {(["От", "До"] as const).map((label) => {
                const cur = label === "От" ? draftStart : draftEnd;
                const set = label === "От" ? updateStart : updateEnd;
                return (
                  <FieldRow key={label} label={label} value={cur} onDate={set} onTime={set} />
                );
              })}
            </div>
          </div>

          {recent.length > 0 && (
            <div className="border-t border-border-subtle px-4 py-3">
              <p className="mb-2 text-[10px] font-semibold uppercase tracking-wider text-text-tertiary">
                Недавнее
              </p>
              <ul className="space-y-0.5">
                {recent.map((item, i) => (
                  <li key={i}>
                    <button
                      type="button"
                      onClick={() => applyRecent(item)}
                      className="block w-full truncate rounded px-2 py-1 text-left text-xs text-text-secondary transition-colors hover:bg-bg-tertiary hover:text-text-primary cursor-pointer"
                    >
                      {describeRecent(item)}
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}

          <div className="flex items-center justify-end gap-2 border-t border-border-subtle px-4 py-3">
            <Button variant="ghost" size="sm" onClick={() => setOpen(false)}>
              Отмена
            </Button>
            <Button size="sm" onClick={apply}>
              Применить
            </Button>
          </div>
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}

function FieldRow({
  label,
  value,
  onDate,
  onTime,
}: {
  label: string;
  value: Date;
  onDate: (d: Date) => void;
  onTime: (d: Date) => void;
}) {
  const base =
    "rounded-md border border-border-subtle bg-bg-tertiary px-2 py-1 text-xs text-text-primary focus:border-accent/60 focus:outline-none";
  return (
    <>
      <label className="text-xs text-text-tertiary">{label}</label>
      <div className="flex gap-1.5">
        <input
          type="date"
          value={fmt(value, "yyyy-MM-dd")}
          onChange={(e) => {
            if (!e.target.value) return;
            const [y, m, d] = e.target.value.split("-").map(Number);
            const n = isValid(value) ? new Date(value) : new Date();
            n.setFullYear(y, m - 1, d);
            onDate(n);
          }}
          className={cn(base, "flex-1")}
        />
        <input
          type="time"
          value={fmt(value, "HH:mm")}
          onChange={(e) => {
            const [h, m] = e.target.value.split(":").map(Number);
            if (Number.isNaN(h) || Number.isNaN(m)) return;
            const n = isValid(value) ? new Date(value) : new Date();
            n.setHours(h, m, 0, 0);
            onTime(n);
          }}
          className={cn(base, "w-24")}
        />
      </div>
    </>
  );
}

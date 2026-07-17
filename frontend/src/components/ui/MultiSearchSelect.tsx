"use client";

import * as Popover from "@radix-ui/react-popover";
import { Check, ChevronDown, ListFilter, Search } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";

import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";

export interface MultiSearchSelectOption {
  value: string;
  label: string;
  hint?: string; 
}

export function MultiSearchSelect({
  values,
  onChange,
  options,
  label,
  placeholder = "Все",
  searchPlaceholder = "Поиск…",
  empty = "Ничего не найдено",
  className,
  matchTriggerWidth = false,
  disabled = false,
}: {
  values: string[];
  onChange: (v: string[]) => void;
  options: MultiSearchSelectOption[];
  label: string; 
  placeholder?: string;
  searchPlaceholder?: string;
  empty?: string;
  className?: string;
  matchTriggerWidth?: boolean;
  disabled?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [hi, setHi] = useState(0);

  const [ordered, setOrdered] = useState<MultiSearchSelectOption[]>(options);
  const listRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (open) {
      setQuery("");
      setHi(0);
      const sel = options.filter((o) => values.includes(o.value));
      const rest = options.filter((o) => !values.includes(o.value));
      setOrdered([...sel, ...rest]);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- порядок замораживаем только при открытии
  }, [open]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return q
      ? ordered.filter((o) => `${o.label} ${o.hint ?? ""}`.toLowerCase().includes(q))
      : ordered;
  }, [ordered, query]);

  useEffect(() => {
    setHi(0);
  }, [query]);

  useEffect(() => {
    listRef.current?.querySelector<HTMLElement>(`[data-idx="${hi}"]`)?.scrollIntoView({ block: "nearest" });
  }, [hi]);

  function toggle(v: string) {
    if (disabled) return;
    onChange(values.includes(v) ? values.filter((x) => x !== v) : [...values, v]);
  }

  function onKeyDown(e: React.KeyboardEvent) {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setHi((i) => Math.min(i + 1, filtered.length - 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setHi((i) => Math.max(i - 1, 0));
    } else if (e.key === "Enter") {
      e.preventDefault();
      const o = filtered[hi];
      if (o) toggle(o.value);
    }
  }

  return (

    <Popover.Root open={open} onOpenChange={setOpen} modal>
      <Popover.Trigger asChild>
        <Button
          variant="outline"
          size="sm"
          className={cn("gap-1.5", className)}
          disabled={disabled}
        >
          <ListFilter size={14} className="opacity-70" />
          {values.length === 0 ? placeholder : `${label} · ${values.length}`}
          <ChevronDown size={14} className="opacity-60" />
        </Button>
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content
          align="end"
          sideOffset={4}
          className={cn(
            "z-50 overflow-hidden rounded-lg border border-border-subtle bg-bg-secondary shadow-xl shadow-black/40 outline-none",
            matchTriggerWidth ? "w-[var(--radix-popover-trigger-width)]" : "w-72",
          )}
        >
          <div className="flex items-center gap-2 border-b border-border-subtle px-2.5 py-2">
            <Search size={14} className="shrink-0 text-text-tertiary" />
            <input
              autoFocus
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              onKeyDown={onKeyDown}
              placeholder={searchPlaceholder}
              className="w-full bg-transparent text-sm text-text-primary outline-none placeholder:text-text-tertiary"
            />
          </div>
          <div ref={listRef} className="max-h-64 overflow-y-auto p-1">
            {filtered.length === 0 ? (
              <div className="px-2 py-6 text-center text-xs text-text-tertiary">{empty}</div>
            ) : (
              filtered.map((o, i) => {
                const on = values.includes(o.value);
                return (
                  <button
                    key={o.value}
                    type="button"
                    disabled={disabled}
                    data-idx={i}
                    onMouseEnter={() => setHi(i)}
                    onClick={() => toggle(o.value)}
                    className={cn(
                      "flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-sm text-text-primary transition-colors disabled:cursor-wait disabled:opacity-60",
                      i === hi ? "bg-bg-tertiary" : "hover:bg-bg-tertiary/60",
                    )}
                  >
                    <span
                      className={cn(
                        "grid h-4 w-4 shrink-0 place-items-center rounded border transition-colors",
                        on ? "border-accent bg-accent text-on-accent" : "border-input bg-transparent",
                      )}
                    >
                      {on && <Check size={11} strokeWidth={3} />}
                    </span>
                    <span className="truncate">{o.label}</span>
                    {o.hint && (
                      <span className="ml-auto shrink-0 font-mono text-[10px] text-text-tertiary">
                        {o.hint}
                      </span>
                    )}
                  </button>
                );
              })
            )}
          </div>
          {values.length > 0 && (
            <div className="border-t border-border-subtle p-1">
              <button
                type="button"
                disabled={disabled}
                onClick={() => onChange([])}
                className="w-full cursor-pointer rounded-md px-2 py-1.5 text-center text-xs text-text-tertiary transition-colors hover:bg-bg-tertiary/60 hover:text-text-primary disabled:cursor-wait disabled:opacity-60"
              >
                Сбросить
              </button>
            </div>
          )}
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}

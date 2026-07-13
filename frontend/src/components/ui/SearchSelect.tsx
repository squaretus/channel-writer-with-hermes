"use client";

import * as Popover from "@radix-ui/react-popover";
import { Check, ChevronsUpDown, Search } from "lucide-react";
import { Fragment, useEffect, useMemo, useRef, useState } from "react";

import { cn } from "@/lib/utils";

export interface SearchSelectOption {
  value: string;
  label: string;
  group?: string; // подкатегория (напр. «Бесплатно» / «Платно») — заголовок над группой в списке
}

/** Красивый выпадающий список с поиском (Popover + фильтр + клавиши ↑↓/Enter/Esc, check у выбранного).
 * Без внешних зависимостей — только Radix Popover, который уже в проекте. Стиль — токены проекта. */
export function SearchSelect({
  value,
  onChange,
  options,
  placeholder = "Выбрать…",
  searchPlaceholder = "Поиск…",
  empty = "Ничего не найдено",
  className,
  disabled = false,
}: {
  value: string;
  onChange: (v: string) => void;
  options: SearchSelectOption[];
  placeholder?: string;
  searchPlaceholder?: string;
  empty?: string;
  className?: string;
  disabled?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [hi, setHi] = useState(0);
  const listRef = useRef<HTMLDivElement>(null);
  const wasOpen = useRef(false);

  const current = options.find((o) => o.value === value);
  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return q ? options.filter((o) => o.label.toLowerCase().includes(q)) : options;
  }, [options, query]);

  // Заголовки подкатегорий показываем только если реально есть >1 группы среди видимых опций
  // (иначе одинокий «Бесплатно» над списком, где всё бесплатно — лишний шум).
  const hasGroups = useMemo(() => {
    const g = new Set<string>();
    for (const o of filtered) if (o.group) g.add(o.group);
    return g.size > 1;
  }, [filtered]);

  // Сброс поиска/подсветки — ТОЛЬКО на фронте открытия (false→true). Раньше зависели от `options`
  // (новая ссылка на каждый рендер) → тик кулдауна перерисовывал родителя, эффект перезапускался и
  // список прокручивался вниз. Теперь ре-рендеры при открытом списке его не трогают.
  useEffect(() => {
    if (open && !wasOpen.current) {
      setQuery("");
      setHi(Math.max(0, options.findIndex((o) => o.value === value)));
    }
    wasOpen.current = open;
  }, [open, options, value]);

  useEffect(() => {
    setHi(0);
  }, [query]);

  useEffect(() => {
    listRef.current?.querySelector<HTMLElement>(`[data-idx="${hi}"]`)?.scrollIntoView({ block: "nearest" });
  }, [hi]);

  function commit(v: string) {
    onChange(v);
    setOpen(false);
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
      if (o) commit(o.value);
    }
  }

  return (
    // modal: внутри Radix Dialog обычный (portal) popover не скроллится — scroll-lock диалога
    // (react-remove-scroll) глушит wheel вне своего поддерева. Модальный popover ставит СВОЙ
    // scroll-lock с whitelist на свой контент → колесо работает и в диалоге, и вне его.
    <Popover.Root open={open} onOpenChange={(o) => !disabled && setOpen(o)} modal>
      <Popover.Trigger asChild>
        <button
          type="button"
          disabled={disabled}
          className={cn(
            "flex w-full items-center justify-between gap-2 rounded-lg border border-input bg-bg-primary px-2.5 py-1.5 text-sm text-text-primary outline-none transition-colors focus:border-ring data-[state=open]:border-ring disabled:cursor-not-allowed disabled:opacity-50",
            className,
          )}
        >
          <span className={cn("truncate", !current && !value && "text-text-tertiary")}>
            {current ? current.label : value || placeholder}
          </span>
          <ChevronsUpDown size={14} className="shrink-0 text-text-tertiary" />
        </button>
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content
          align="start"
          sideOffset={4}
          className="z-50 w-[var(--radix-popover-trigger-width)] overflow-hidden rounded-lg border border-border-subtle bg-bg-secondary shadow-xl shadow-black/40 outline-none"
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
                // Заголовок группы — перед первой опцией новой подкатегории (опции родитель
                // отдаёт уже сгруппированными: сначала «Бесплатно», затем «Платно»).
                const showHeader = hasGroups && !!o.group && filtered[i - 1]?.group !== o.group;
                return (
                  <Fragment key={o.value}>
                    {showHeader && (
                      <div className="select-none px-2 pb-1 pt-2 text-[10px] font-semibold uppercase tracking-wider text-text-tertiary first:pt-1">
                        {o.group}
                      </div>
                    )}
                    <button
                      type="button"
                      data-idx={i}
                      onMouseEnter={() => setHi(i)}
                      onClick={() => commit(o.value)}
                      className={cn(
                        "flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-sm text-text-primary transition-colors",
                        i === hi ? "bg-bg-tertiary" : "hover:bg-bg-tertiary/60",
                      )}
                    >
                      <span className="truncate">{o.label}</span>
                      {o.value === value && <Check size={14} className="ml-auto shrink-0 text-accent" />}
                    </button>
                  </Fragment>
                );
              })
            )}
          </div>
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}

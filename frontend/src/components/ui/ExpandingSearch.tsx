"use client";

import { Search, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { cn } from "@/lib/utils";

/** Раскрывающийся поиск (expanding search dock): иконка-кнопка разворачивается в инпут.
 * Без framer-motion — CSS-транзишен ширины. Дебаунс onChange — внутри компонента.
 * Escape — очистить и свернуть; blur сворачивает только пустой; при непустом значении — кнопка X. */
export function ExpandingSearch({
  value,
  onChange,
  delay = 300,
  placeholder = "Поиск…",
  className,
}: {
  value: string;
  onChange: (v: string) => void;
  delay?: number;
  placeholder?: string;
  className?: string;
}) {
  const [draft, setDraft] = useState(value);
  const [expanded, setExpanded] = useState(Boolean(value));
  const inputRef = useRef<HTMLInputElement>(null);
  const onChangeRef = useRef(onChange);
  onChangeRef.current = onChange;

  useEffect(() => {
    const t = setTimeout(() => onChangeRef.current(draft.trim()), delay);
    return () => clearTimeout(t);
  }, [draft, delay]);

  useEffect(() => {
    if (expanded) inputRef.current?.focus();
  }, [expanded]);

  function clear(collapse: boolean) {
    setDraft("");
    if (collapse) setExpanded(false);
    else inputRef.current?.focus();
  }

  return (
    <div
      className={cn(
        "flex h-9 items-center overflow-hidden rounded-lg border border-input bg-bg-primary transition-[width] duration-200",
        expanded ? "w-64" : "w-9",
        className,
      )}
    >
      <button
        type="button"
        onClick={() => (expanded ? inputRef.current?.focus() : setExpanded(true))}
        aria-label="Поиск"
        title="Поиск"
        className="grid h-9 w-9 shrink-0 cursor-pointer place-items-center text-text-tertiary transition-colors hover:text-text-primary"
      >
        <Search size={15} />
      </button>
      <input
        ref={inputRef}
        value={draft}
        onChange={(e) => setDraft(e.target.value)}
        onKeyDown={(e) => e.key === "Escape" && clear(true)}
        onBlur={() => !draft.trim() && setExpanded(false)}
        placeholder={placeholder}
        tabIndex={expanded ? 0 : -1}
        className={cn(
          "h-full flex-1 bg-transparent pr-1 text-sm text-text-primary outline-none placeholder:text-text-tertiary",
          !expanded && "pointer-events-none opacity-0",
        )}
      />
      {expanded && draft && (
        <button
          type="button"
          onClick={() => clear(false)}
          aria-label="Очистить"
          className="grid h-9 w-8 shrink-0 cursor-pointer place-items-center text-text-tertiary transition-colors hover:text-text-primary"
        >
          <X size={13} />
        </button>
      )}
    </div>
  );
}

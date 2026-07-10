"use client";

import { Pencil } from "lucide-react";
import { useRef, useState } from "react";

import { cn } from "@/lib/utils";

/** Click-to-edit: текст → инпут по клику, Enter/blur — коммит (если изменилось и валидно),
 * Escape — отмена. Невалидное значение подсвечивается и на blur откатывается. */
export function InlineEdit({
  value,
  onCommit,
  placeholder = "—",
  validate,
  mono = false,
  className,
  ariaLabel,
}: {
  value: string;
  onCommit: (v: string) => void | Promise<void>;
  placeholder?: string;
  validate?: (v: string) => boolean;
  mono?: boolean;
  className?: string;
  ariaLabel?: string;
}) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(value);
  const inputRef = useRef<HTMLInputElement>(null);

  const invalid = editing && validate ? !validate(draft.trim()) : false;

  function start() {
    setDraft(value);
    setEditing(true);
    // autofocus + select после маунта инпута
    requestAnimationFrame(() => {
      inputRef.current?.focus();
      inputRef.current?.select();
    });
  }

  function commit() {
    if (!editing) return;
    setEditing(false);
    const v = draft.trim();
    if (invalid || v === value.trim()) return; // невалидное/неизменённое — откат без записи
    void onCommit(v);
  }

  function cancel() {
    setEditing(false);
    setDraft(value);
  }

  if (editing) {
    return (
      <input
        ref={inputRef}
        value={draft}
        onChange={(e) => setDraft(e.target.value)}
        onBlur={commit}
        onKeyDown={(e) => {
          if (e.key === "Enter") commit();
          else if (e.key === "Escape") cancel();
        }}
        aria-label={ariaLabel}
        className={cn(
          "w-full rounded-md border bg-bg-primary px-1.5 py-0.5 text-text-primary outline-none",
          invalid ? "border-danger focus:border-danger" : "border-input focus:border-ring",
          mono ? "font-mono text-[11px]" : "text-sm",
          className,
        )}
      />
    );
  }

  return (
    <button
      type="button"
      onClick={start}
      aria-label={ariaLabel}
      title="Редактировать"
      className={cn(
        "group/ie flex min-w-0 max-w-full cursor-text items-center gap-1.5 rounded-md text-left transition-colors",
        className,
      )}
    >
      <span
        className={cn(
          "truncate decoration-dashed decoration-text-tertiary/50 underline-offset-4 group-hover/ie:underline",
          mono ? "font-mono text-[11px] text-text-tertiary" : "text-sm font-medium text-text-primary",
          !value && "italic text-text-tertiary",
        )}
      >
        {value || placeholder}
      </span>
      <Pencil
        size={11}
        className="shrink-0 text-text-tertiary opacity-0 transition-opacity group-hover/ie:opacity-70"
      />
    </button>
  );
}

"use client";

import { useEffect, useState } from "react";
import { Check, ChevronDown, Code2, Copy } from "lucide-react";

import { cn } from "@/lib/utils";

/**
 * Свёрнутый по умолчанию блок кода/JSON: тоггл + copy-кнопка + моноширинный <pre>.
 * Текст рендерится ТОЛЬКО текстовым узлом (не dangerouslySetInnerHTML) — XSS-поверхность нулевая.
 * Общий для: исходник тула (ToolDetailDialog), тела запроса/ответа (UsageDetailDialog),
 * аргументы/результаты тулов (Админ-чат).
 *
 * resetKey — при его смене блок сворачивается заново (например смена выбранного объекта).
 * defaultOpen — стартовать раскрытым (для деталок, где тело и есть главный контент).
 */
export function CodeBlock({
  code,
  showLabel = "Показать",
  hideLabel = "Скрыть",
  defaultOpen = false,
  resetKey,
  maxHeightClass = "max-h-[40vh]",
}: {
  code: string;
  showLabel?: string;
  hideLabel?: string;
  defaultOpen?: boolean;
  resetKey?: string;
  maxHeightClass?: string;
}) {
  const [open, setOpen] = useState(defaultOpen);
  const [copied, setCopied] = useState(false);
  useEffect(() => {
    setOpen(defaultOpen);
    setCopied(false);
  }, [resetKey, defaultOpen]);
  if (!code) return null;

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      /* клипборд недоступен (http) — молча пропускаем */
    }
  };

  return (
    <div>
      <button
        onClick={() => setOpen((v) => !v)}
        className="flex w-full items-center gap-2 rounded-lg border border-border-subtle bg-bg px-3 py-2 text-left text-sm text-text-secondary transition-colors hover:border-input hover:text-text-primary"
      >
        <Code2 size={14} className="shrink-0 text-text-tertiary" />
        <span className="flex-1">{open ? hideLabel : showLabel}</span>
        <ChevronDown size={14} className={cn("shrink-0 transition-transform", open && "rotate-180")} />
      </button>
      {open && (
        <div className="relative mt-2">
          <button
            onClick={copy}
            aria-label="Скопировать"
            title="Скопировать"
            className="absolute right-2 top-2 rounded-md border border-border-subtle bg-bg-secondary/90 p-1.5 text-text-tertiary transition-colors hover:text-text-primary"
          >
            {copied ? <Check size={13} className="text-st-posted" /> : <Copy size={13} />}
          </button>
          <pre
            className={cn(
              "overflow-auto rounded-lg border border-border-subtle bg-bg px-3 py-2.5 font-mono text-xs leading-relaxed text-text-secondary whitespace-pre-wrap break-words",
              maxHeightClass,
            )}
          >
            {code}
          </pre>
        </div>
      )}
    </div>
  );
}

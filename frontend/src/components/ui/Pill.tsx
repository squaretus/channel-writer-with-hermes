import { cn } from "@/lib/utils";

/** Единый бейдж-«пилюля» для строк провайдера (роль/приоритет, статус/доступность, «нет модели») и
 * прочих компактных меток. ОДНА точка правды по размеру/форме/типографике — на всех вкладках пилюли
 * одинаковы, различается только тон (семантика). Меняешь вид здесь — меняется везде. */
export type PillTone = "accent" | "neutral" | "muted" | "success" | "warning" | "danger";

const TONES: Record<PillTone, string> = {
  accent: "bg-accent/15 text-accent", // бренд-азур: основной в цепочке
  neutral: "bg-bg-tertiary text-text-secondary", // фолбэк
  muted: "bg-bg-tertiary text-text-tertiary", // выключен / нет ключа / не проверен
  success: "bg-emerald-500/15 text-emerald-400", // доступен
  warning: "bg-amber-500/15 text-amber-400", // лимит / нет модели
  danger: "bg-danger/15 text-danger", // ошибка
};

export function Pill({
  tone = "neutral",
  className,
  title,
  children,
}: {
  tone?: PillTone;
  className?: string;
  title?: string;
  children: React.ReactNode;
}) {
  return (
    <span
      title={title}
      className={cn(
        "inline-flex shrink-0 items-center gap-1 rounded-md px-1.5 py-0.5 text-[11px] font-medium leading-none",
        TONES[tone],
        className,
      )}
    >
      {children}
    </span>
  );
}

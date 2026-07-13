import { cn } from "@/lib/utils";

export type PillTone = "accent" | "neutral" | "muted" | "success" | "warning" | "danger";

const TONES: Record<PillTone, string> = {
  accent: "bg-accent/15 text-accent", 
  neutral: "bg-bg-tertiary text-text-secondary", 
  muted: "bg-bg-tertiary text-text-tertiary", 
  success: "bg-emerald-500/15 text-emerald-400", 
  warning: "bg-amber-500/15 text-amber-400", 
  danger: "bg-danger/15 text-danger", 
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

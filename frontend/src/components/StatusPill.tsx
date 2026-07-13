const MSG: Record<string, { label: string; color: string; title?: string }> = {
  pending: { label: "ожидает", color: "var(--color-st-pending)" },
  posted: {
    label: "использовано",
    color: "var(--color-st-posted)",
    title: "Использовано в публикации",
  },
  rejected: { label: "отклонено", color: "var(--color-st-rejected)" },
  archived: { label: "архив", color: "var(--color-st-archived)", title: "Архив (кандидат на ретро)" },
};

const ACC: Record<string, { label: string; color: string }> = {
  online: { label: "онлайн", color: "var(--color-st-posted)" },
  offline: { label: "офлайн", color: "var(--color-st-rejected)" },
  error: { label: "ошибка", color: "var(--color-danger)" },
};

// Общая разметка color-driven пилюли статуса (граница/фон/точка по одному CSS-цвету). Переиспользуют
// и статичные бейджи (MessageStatus/AccountStatus), и интерактивный триггер StatusSelect — чтобы вид
// был из одного места, а не копировался.
export const STATUS_PILL_CLASS =
  "inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-[11px] font-medium whitespace-nowrap";

export function statusPillStyle(color: string): React.CSSProperties {
  return {
    color,
    borderColor: `color-mix(in srgb, ${color} 35%, transparent)`,
    background: `color-mix(in srgb, ${color} 12%, transparent)`,
  };
}

export function StatusDot({ color }: { color: string }) {
  return <span className="h-1.5 w-1.5 rounded-full" style={{ background: color }} />;
}

function Pill({ color, label, title }: { color: string; label: string; title?: string }) {
  return (
    <span title={title} className={STATUS_PILL_CLASS} style={statusPillStyle(color)}>
      <StatusDot color={color} />
      {label}
    </span>
  );
}

export function MessageStatus({ status }: { status: string }) {
  const s = MSG[status] ?? { label: status, color: "var(--color-st-rejected)" };
  return <Pill {...s} />;
}

export function AccountStatus({ status }: { status: string }) {
  const s = ACC[status] ?? { label: status, color: "var(--color-st-rejected)" };
  return <Pill {...s} />;
}

export function messageStatusColor(status: string): string {
  return MSG[status]?.color ?? "var(--color-st-rejected)";
}

export function messageStatusLabel(status: string): string {
  return MSG[status]?.label ?? status;
}

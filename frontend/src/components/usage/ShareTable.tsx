import { NUM } from "@/lib/format";
import type { UsageSummaryItem } from "@/lib/types";

/** «Доля за период»: простой табличный формат провайдер → токены (решение владельца 09.07.2026:
 * донат и бары дублировали таймлайн; проценты — текстом, не только цветом). */
export function ShareTable({
  summary,
  colorOf,
}: {
  summary: UsageSummaryItem[];
  colorOf: (label: string) => string;
}) {
  const parts = summary.filter((s) => s.total_tokens > 0); // summary уже отсортирован по токенам
  const total = parts.reduce((a, s) => a + s.total_tokens, 0);
  return (
    <div className="rounded-xl border border-border-subtle bg-bg-secondary p-4">
      <div className="flex items-baseline justify-between gap-2">
        <h2 className="font-display text-sm font-semibold text-text-primary">Доля за период</h2>
        {total > 0 && (
          <span className="text-xs tabular-nums text-text-tertiary">всего {NUM.format(total)}</span>
        )}
      </div>
      {parts.length === 0 ? (
        <p className="grid h-40 place-items-center text-xs text-text-tertiary">Нет токенов за период</p>
      ) : (
        <ul className="mt-2 divide-y divide-border-subtle/60">
          {parts.map((s) => (
            <li key={s.provider_label} className="flex items-center gap-2.5 py-2.5 text-sm">
              <span
                className="h-2.5 w-2.5 shrink-0 rounded-full"
                style={{ background: colorOf(s.provider_label) }}
              />
              <span className="min-w-0 flex-1 truncate text-text-secondary">{s.provider_label}</span>
              <span className="tabular-nums text-text-primary">{NUM.format(s.total_tokens)}</span>
              <span className="w-11 text-right text-xs tabular-nums text-text-tertiary">
                {total > 0 ? Math.round((s.total_tokens / total) * 100) : 0}%
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

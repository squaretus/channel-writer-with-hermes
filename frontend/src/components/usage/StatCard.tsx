import { AlertCircle } from "lucide-react";

import { NUM } from "@/lib/format";
import type { UsageSummaryItem } from "@/lib/types";

/** Stat-карточка провайдера (Modernize-стиль на токенах проекта). */
export function StatCard({ s, color }: { s: UsageSummaryItem; color: string }) {
  return (
    <div className="rounded-xl border border-border-subtle bg-bg-secondary p-4">
      <div className="flex items-center gap-2">
        <span className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: color }} />
        <span className="truncate text-sm font-medium text-text-primary">{s.provider_label}</span>
      </div>
      <div className="mt-2 font-display text-2xl font-semibold tabular-nums tracking-tight">
        {NUM.format(s.total_tokens)}
        <span className="ml-1.5 text-xs font-normal text-text-tertiary">токенов</span>
      </div>
      <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-0.5 text-xs text-text-tertiary">
        <span className="tabular-nums">↑ {NUM.format(s.prompt_tokens)}</span>
        <span className="tabular-nums">↓ {NUM.format(s.completion_tokens)}</span>
        <span className="tabular-nums">{NUM.format(s.requests)} запр.</span>
        {s.errors > 0 && (
          <span className="inline-flex items-center gap-1 text-danger">
            <AlertCircle size={11} />
            {NUM.format(s.errors)} ошиб.
          </span>
        )}
      </div>
    </div>
  );
}

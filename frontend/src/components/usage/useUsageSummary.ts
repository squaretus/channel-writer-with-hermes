import { useCallback, useMemo } from "react";

import type { LlmUsageResponse, UsageSummaryItem } from "@/lib/types";

const SERIES_COLORS = ["#3aa8f5", "#37d39a", "#f2b750", "#8b93f8", "#f2726f"];

export function useUsageSummary(data: LlmUsageResponse | null) {
  const summary = useMemo(() => {
    const by = new Map<string, UsageSummaryItem>();
    for (const s of data?.summary ?? []) {
      const acc = by.get(s.provider_label);
      if (!acc) {
        by.set(s.provider_label, { ...s });
      } else {
        acc.requests += s.requests;
        acc.errors += s.errors;
        acc.prompt_tokens += s.prompt_tokens;
        acc.completion_tokens += s.completion_tokens;
        acc.total_tokens += s.total_tokens;
      }
    }
    return [...by.values()].sort((a, b) => b.total_tokens - a.total_tokens);
  }, [data]);

  const labels = useMemo(() => summary.map((s) => s.provider_label), [summary]);
  const colorOf = useCallback(
    (label: string) => SERIES_COLORS[Math.max(0, labels.indexOf(label)) % SERIES_COLORS.length],
    [labels],
  );

  return { summary, labels, colorOf };
}

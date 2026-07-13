import { formatDuration } from "@/lib/format";
import type { IndexingRun } from "@/lib/types";
import { type PillTone } from "@/components/ui/Pill";

export const STATUS: Record<string, { t: string; tone: PillTone }> = {
  ok: { t: "успех", tone: "success" },
  skipped: { t: "пропущено", tone: "muted" },
  error: { t: "ошибка", tone: "danger" },
};

export function runStatus(status: string): { t: string; tone: PillTone } {
  return STATUS[status] ?? { t: status, tone: "muted" };
}

export function runDuration(run: IndexingRun): string {
  if (!run.finished_at) return "—";
  return formatDuration(new Date(run.finished_at).getTime() - new Date(run.started_at).getTime());
}

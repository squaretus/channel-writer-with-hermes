"use client";

import { useEffect, useState } from "react";

import { formatTime } from "@/lib/format";
import type { LlmProvider } from "@/lib/types";
import { Pill, type PillTone } from "@/components/ui/Pill";

// Роль в цепочке фолбэка (приоритет) — единый бейдж через Pill, тон = семантика.
export type Role = { text: string; tone: PillTone };

export function isCooling(p: LlmProvider): boolean {
  return !!p.cooldown_until && new Date(p.cooldown_until).getTime() > Date.now();
}

export function StatusChip({ p }: { p: LlmProvider }) {
  const cooling = isCooling(p);
  const kind = p.status === "error" ? "error" : cooling || p.status === "limited" ? "limited" : p.status;
  const map: Record<string, { t: string; tone: PillTone }> = {
    ok: { t: "доступен", tone: "success" },
    limited: { t: "лимит", tone: "warning" },
    error: { t: "ошибка", tone: "danger" },
    unknown: { t: "не проверен", tone: "muted" },
  };
  const s = map[kind] ?? map.unknown;
  return <Pill tone={s.tone}>{s.t}</Pill>;
}

/** Тик раз в секунду, пока идёт кулдаун — чтобы счётчик «сброс через ~N с» жил между поллингами. */
export function useCooldownTick(p: LlmProvider | null) {
  const cooling = Boolean(p && isCooling(p));
  const [, setTick] = useState(0);
  useEffect(() => {
    if (!cooling) return;
    const t = setInterval(() => setTick((x) => x + 1), 1000);
    return () => clearInterval(t);
  }, [cooling]);
}

export function cooldownSeconds(p: LlmProvider): number {
  return Math.max(0, Math.round((new Date(p.cooldown_until!).getTime() - Date.now()) / 1000));
}

/** Однострочная свёртка состояния для компактной строки списка. */
export function statusSummary(p: LlmProvider): string {
  if (isCooling(p)) return `сброс через ~${cooldownSeconds(p)}с`;
  if (p.status === "error" && p.status_detail) return p.status_detail;
  if (p.limit_requests != null && p.remaining_requests != null) {
    return `запросы ${p.limit_requests - p.remaining_requests}/${p.limit_requests}`;
  }
  if (p.checked_at) return `проверен ${formatTime(p.checked_at)}`;
  return "";
}

"use client";

import { useEffect, useState } from "react";

import type { LlmProvider } from "@/lib/types";

export type Role = { text: string; cls: string };

export function isCooling(p: LlmProvider): boolean {
  return !!p.cooldown_until && new Date(p.cooldown_until).getTime() > Date.now();
}

export function StatusChip({ p }: { p: LlmProvider }) {
  const cooling = isCooling(p);
  const kind = p.status === "error" ? "error" : cooling || p.status === "limited" ? "limited" : p.status;
  const map: Record<string, { t: string; c: string }> = {
    ok: { t: "доступен", c: "bg-emerald-500/15 text-emerald-400" },
    limited: { t: "лимит", c: "bg-amber-500/15 text-amber-400" },
    error: { t: "ошибка", c: "bg-danger/15 text-danger" },
    unknown: { t: "не проверен", c: "bg-bg-tertiary text-text-tertiary" },
  };
  const s = map[kind] ?? map.unknown;
  return <span className={`shrink-0 rounded-md px-1.5 py-0.5 text-[11px] font-medium ${s.c}`}>{s.t}</span>;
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
  if (p.checked_at) return `проверен ${new Date(p.checked_at).toLocaleTimeString("ru")}`;
  return "";
}

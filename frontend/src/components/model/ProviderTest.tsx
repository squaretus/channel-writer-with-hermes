"use client";

import { useState } from "react";
import { Loader2, MessageCircleQuestion, Timer } from "lucide-react";

import { api } from "@/lib/api";
import type { ProviderTestResult } from "@/lib/types";
import { Button } from "@/components/ui/button";

/** Живой тест провайдера: захардкоженный минимальный вопрос → ответ модели + latency.
 * Результат живёт до следующего запуска; смена провайдера сбрасывает (key на Body деталки). */
export function ProviderTest({ providerId, hasKey }: { providerId: string; hasKey: boolean }) {
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<ProviderTestResult | null>(null);

  async function run() {
    setRunning(true);
    try {
      setResult(await api.testProvider(providerId));
    } catch (e) {
      setResult({ ok: false, error: String(e) });
    } finally {
      setRunning(false);
    }
  }

  return (
    <div className="space-y-2">
      <div className="flex items-center gap-2">
        <Button variant="outline" size="sm" onClick={run} disabled={running || !hasKey} className="gap-1.5">
          {running ? <Loader2 size={13} className="animate-spin" /> : <MessageCircleQuestion size={13} />}
          Задать тестовый вопрос
        </Button>
        {result?.ok && result.latency_ms != null && (
          <span className="inline-flex items-center gap-1 rounded-md bg-bg-tertiary px-1.5 py-0.5 font-mono text-[11px] tabular-nums text-text-secondary">
            <Timer size={11} />
            {result.latency_ms} мс
          </span>
        )}
      </div>
      {!hasKey && <p className="text-[11px] text-text-tertiary">Нужен ключ — тест шлёт реальный запрос.</p>}
      {result &&
        (result.ok ? (
          <blockquote className="rounded-lg border border-border-subtle bg-bg px-3 py-2.5 text-sm leading-relaxed text-text-primary">
            {result.content?.trim() || <span className="italic text-text-tertiary">— пустой ответ —</span>}
          </blockquote>
        ) : (
          <div className="rounded-lg border border-danger/40 bg-danger/10 px-3 py-2 text-xs text-danger">
            {result.error || "тест не удался"}
          </div>
        ))}
    </div>
  );
}

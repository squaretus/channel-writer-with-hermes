"use client";

import { useState } from "react";
import { Binary, Loader2, ShieldCheck, Timer } from "lucide-react";

import { api } from "@/lib/api";
import { toast } from "@/lib/toast";
import type { ProviderTestResult } from "@/lib/types";
import { Button } from "@/components/ui/button";

/** Единая проверка провайдера: живой запрос НАПРЯМУЮ провайдеру + обновление лимитов одной кнопкой.
 * chat → тестовый вопрос и ответ модели; embedding → эмбеддинг строки и его вектор (размерность +
 * первые компоненты). onTested → родитель перечитывает провайдера (в блоке выше обновятся квота/статус). */
export function ProviderTest({
  providerId,
  hasKey,
  onTested,
}: {
  providerId: string;
  hasKey: boolean;
  onTested?: () => void;
}) {
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<ProviderTestResult | null>(null);

  async function run() {
    setRunning(true);
    try {
      const r = await api.testProvider(providerId);
      setResult(r);
      // Ошибки — единой системой тостов (правый нижний угол), НЕ инлайн-баннером.
      if (!r.ok) toast.error(r.error || "Проверка не удалась");
    } catch (e) {
      setResult(null);
      toast.error(`Проверка не удалась: ${e}`);
    } finally {
      setRunning(false);
      onTested?.(); // подтянуть свежий quota-статус (тест его тоже пишет)
    }
  }

  // Инлайн показываем ТОЛЬКО успешный результат (ответ модели / вектор); ошибки уходят в тост.
  const ok = result?.ok;
  const isEmbedding = result?.kind === "embedding";

  return (
    <div className="space-y-2">
      <div className="flex items-center gap-2">
        <Button variant="outline" size="sm" onClick={run} disabled={running || !hasKey} className="gap-1.5">
          {running ? <Loader2 size={13} className="animate-spin" /> : <ShieldCheck size={13} />}
          Проверить
        </Button>
        {result?.ok && result.latency_ms != null && (
          <span className="inline-flex items-center gap-1 rounded-md bg-bg-tertiary px-1.5 py-0.5 font-mono text-[11px] tabular-nums text-text-secondary">
            <Timer size={11} />
            {result.latency_ms} мс
          </span>
        )}
      </div>
      {!hasKey && <p className="text-[11px] text-text-tertiary">Нужен ключ — проверка шлёт реальный запрос.</p>}
      {ok &&
        (isEmbedding ? (
          <div className="space-y-1.5 rounded-lg border border-border-subtle bg-bg px-3 py-2.5">
            <div className="flex items-center gap-1.5 text-sm text-text-primary">
              <Binary size={14} className="text-accent" />
              <span className="font-medium">{result!.embedding_dims}</span> измерений
            </div>
            {result!.embedding_preview && result!.embedding_preview.length > 0 && (
              <code className="block truncate font-mono text-[11px] text-text-secondary">
                [{result!.embedding_preview.join(", ")}, …]
              </code>
            )}
          </div>
        ) : (
          <blockquote className="rounded-lg border border-border-subtle bg-bg px-3 py-2.5 text-sm leading-relaxed text-text-primary">
            {result!.content?.trim() || <span className="italic text-text-tertiary">— пустой ответ —</span>}
          </blockquote>
        ))}
    </div>
  );
}

"use client";

import { useState } from "react";
import { ShieldCheck } from "lucide-react";

import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { toast } from "@/lib/toast";
import type { LlmProvider, LlmRouteMembership } from "@/lib/types";

export function ModelRoutesPanel({
  providers,
  memberships,
  onChanged,
}: {
  providers: LlmProvider[];
  memberships: LlmRouteMembership[];
  onChanged: () => Promise<void>;
}) {
  const [revision, setRevision] = useState("");
  const [busy, setBusy] = useState("");
  const chat = providers.filter((provider) => provider.category === "chat");

  const mutate = async (key: string, action: () => Promise<unknown>) => {
    setBusy(key);
    try {
      await action();
      await onChanged();
    } catch (error) {
      toast.error(`Не удалось изменить route: ${error}`);
    } finally {
      setBusy("");
    }
  };

  return (
    <section className="space-y-3 rounded-xl border border-border-subtle bg-bg-secondary/40 p-4">
      <div className="flex items-start gap-3">
        <ShieldCheck size={18} className="mt-0.5 shrink-0 text-accent" />
        <div>
          <h2 className="font-display text-sm font-semibold text-text-primary">Маршруты агентов</h2>
          <p className="mt-1 text-xs leading-relaxed text-text-tertiary">
            Один провайдер можно включить в оба маршрута. Personal использует general fallback, а редактор
            видит его через editorial route только после успешной eval-сертификации; без неё slot блокируется.
          </p>
        </div>
      </div>

      <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
        <input
          value={revision}
          onChange={(event) => setRevision(event.target.value)}
          placeholder="Eval revision из JSON-отчёта"
          className="h-9 min-w-0 flex-1 rounded-md border border-input bg-bg px-3 font-mono text-xs text-text-primary outline-none focus:border-accent"
        />
        <span className="text-[11px] text-text-tertiary">Нужен только для certify editorial</span>
      </div>

      <div className="divide-y divide-border-subtle/60 overflow-hidden rounded-lg border border-border-subtle bg-bg">
        {chat.map((provider) => {
          const general = memberships.find((item) => item.provider_id === provider.id && item.route === "general");
          const editorial = memberships.find((item) => item.provider_id === provider.id && item.route === "editorial");
          return (
            <div key={provider.id} className="grid gap-3 px-3 py-3 lg:grid-cols-[minmax(0,1fr)_150px_300px] lg:items-center">
              <div className="min-w-0">
                <div className="truncate text-sm text-text-primary">{provider.label}</div>
                <div className="truncate font-mono text-[11px] text-text-tertiary">{provider.model}</div>
              </div>
              <Button
                variant={general ? "secondary" : "outline"}
                size="sm"
                disabled={Boolean(busy)}
                onClick={() => mutate(`g:${provider.id}`, () => general
                  ? api.deleteLlmRoute("general", provider.id)
                  : api.putLlmRoute("general", provider.id))}
              >
                {general ? `General #${general.position + 1}` : "Добавить в general"}
              </Button>
              <div className="flex flex-wrap items-center gap-2">
                <Button
                  variant={editorial ? "secondary" : "outline"}
                  size="sm"
                  disabled={Boolean(busy)}
                  onClick={() => mutate(`e:${provider.id}`, () => editorial
                    ? api.deleteLlmRoute("editorial", provider.id)
                    : api.putLlmRoute("editorial", provider.id))}
                >
                  {editorial ? `Editorial #${editorial.position + 1}` : "Добавить в editorial"}
                </Button>
                {editorial?.certified_at ? (
                  <Button
                    variant="ghost"
                    size="sm"
                    title={editorial.certified_eval_revision}
                    disabled={Boolean(busy)}
                    onClick={() => mutate(`r:${provider.id}`, () => api.revokeEditorialRoute(provider.id))}
                  >
                    certified {editorial.certified_eval_revision.slice(0, 8)} · отозвать
                  </Button>
                ) : editorial ? (
                  <Button
                    size="sm"
                    disabled={Boolean(busy) || revision.trim().length < 3}
                    onClick={() => mutate(`c:${provider.id}`, () => api.certifyEditorialRoute(provider.id, revision.trim()))}
                  >
                    Сертифицировать
                  </Button>
                ) : null}
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
}

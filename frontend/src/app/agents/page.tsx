"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { Bot, ChevronRight } from "lucide-react";

import { PageHeader } from "@/components/PageHeader";
import { api } from "@/lib/api";
import { toast } from "@/lib/toast";
import type { AgentDefinition } from "@/lib/types";

export default function AgentsPage() {
  const [agents, setAgents] = useState<AgentDefinition[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .listAgents()
      .then(setAgents)
      .catch((e) => toast.error(`Не удалось загрузить агентов: ${e}`))
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="space-y-5">
      <PageHeader
        title="Агенты"
        info="Персона, инструменты, навыки и расписание каждого агента — на его собственном экране. Инструменты выдаются по режимам работы: то, что можно в разговоре, и то, что можно в автономном проходе, — разные наборы."
      />

      {loading ? (
        <div className="grid gap-3 sm:grid-cols-2">
          <div className="h-24 animate-pulse rounded-xl border border-border-subtle bg-bg-secondary" />
          <div className="h-24 animate-pulse rounded-xl border border-border-subtle bg-bg-secondary" />
        </div>
      ) : (
        <ul className="grid gap-3 sm:grid-cols-2">
          {agents.map((agent) => (
            <li key={agent.key}>
              <Link
                href={`/agents/${agent.key}`}
                className="flex items-center gap-3 rounded-xl border border-border-subtle bg-bg-secondary/40 p-4 transition-colors hover:bg-muted"
              >
                <Bot className="size-5 shrink-0 text-accent" aria-hidden />
                <div className="min-w-0 flex-1">
                  <div className="text-sm font-semibold text-text-primary">{agent.label}</div>
                  <div className="mt-0.5 text-xs text-text-secondary">
                    Режимы: {agent.modes.map((m) => m.label).join(" · ") || "—"}
                  </div>
                </div>
                <ChevronRight className="size-4 shrink-0 text-text-tertiary" aria-hidden />
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

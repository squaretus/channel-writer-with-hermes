"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter, useSearchParams } from "next/navigation";

import { AgentCronTab } from "@/components/agents/AgentCronTab";
import { AgentPersonaTab } from "@/components/agents/AgentPersonaTab";
import { AgentSkillsTab } from "@/components/agents/AgentSkillsTab";
import { AgentToolsTab } from "@/components/agents/AgentToolsTab";
import { PageHeader } from "@/components/PageHeader";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { api } from "@/lib/api";
import { toast } from "@/lib/toast";
import type { AgentDefinition, HermesInstance } from "@/lib/types";

const TABS = [
  { id: "persona", label: "Персона" },
  { id: "tools", label: "Инструменты" },
  { id: "skills", label: "Навыки" },
  { id: "cron", label: "Расписание" },
] as const;

export default function AgentPage() {
  const { key } = useParams<{ key: string }>();
  const router = useRouter();
  const search = useSearchParams();
  const tab = search.get("tab") ?? "persona";

  const [agent, setAgent] = useState<AgentDefinition | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .listAgents()
      .then((list) => setAgent(list.find((a) => a.key === key) ?? null))
      .catch((e) => toast.error(`Не удалось загрузить агента: ${e}`))
      .finally(() => setLoading(false));
  }, [key]);

  // Таб живёт в URL: состояние шарится ссылкой и переживает перезагрузку.
  const setTab = (next: string) => router.replace(`/agents/${key}?tab=${next}`);

  if (loading) {
    return <div className="h-[60vh] animate-pulse rounded-xl border border-border-subtle bg-bg-secondary" />;
  }

  if (!agent) {
    return (
      <div className="rounded-xl border border-dashed border-border-subtle py-16 text-center text-sm text-text-secondary">
        Такого агента нет.
      </div>
    );
  }

  return (
    <div className="space-y-5">
      <PageHeader title={agent.label} info="Настройка агента: персона, инструменты, навыки и расписание.">
        <Tabs value={tab} onValueChange={setTab}>
          <TabsList>
            {TABS.map((t) => (
              <TabsTrigger key={t.id} value={t.id}>
                {t.label}
              </TabsTrigger>
            ))}
          </TabsList>
        </Tabs>
      </PageHeader>

      {tab === "persona" && <AgentPersonaTab agentKey={agent.key as HermesInstance} />}
      {tab === "tools" && <AgentToolsTab agentKey={agent.key} modes={agent.modes} />}
      {tab === "skills" && <AgentSkillsTab agentKey={agent.key as HermesInstance} />}
      {tab === "cron" && <AgentCronTab agentKey={agent.key as HermesInstance} />}
    </div>
  );
}

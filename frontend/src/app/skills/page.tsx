"use client";

import { useCallback, useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";

import { PageHeader } from "@/components/PageHeader";
import { Button } from "@/components/ui/button";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { api } from "@/lib/api";
import { toast } from "@/lib/toast";
import type { HermesInstance, SkillInventory } from "@/lib/types";
import { usedAgo, usedExact } from "@/lib/usedAgo";

const OWNERSHIP: Record<SkillInventory["ownership"], string> = {
  "repo-managed": "Из репозитория",
  bundled: "Встроенный",
  installed: "Установленный",
  "agent-learned": "Создан агентом",
  manual: "Локальный",
};

export default function SkillsPage() {
  const [instance, setInstance] = useState<HermesInstance>("personal");
  const [skills, setSkills] = useState<SkillInventory[]>([]);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setSkills(await api.listSkills(instance));
    } catch (error) {
      toast.error(`Не удалось загрузить навыки: ${error}`);
    } finally {
      setLoading(false);
    }
  }, [instance]);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <div className="space-y-5">
      <PageHeader
        title="Навыки"
        info="Инвентарь skills каждого Hermes: происхождение, версия и контрольная сумма. Содержимое навыков и секреты здесь не отображаются."
      >
        <Tabs value={instance} onValueChange={(value) => setInstance(value as HermesInstance)}>
          <TabsList>
            <TabsTrigger value="personal">Личный Hermes</TabsTrigger>
            <TabsTrigger value="editorial">Редактор канала</TabsTrigger>
          </TabsList>
        </Tabs>
        <Button variant="outline" size="icon" onClick={load} aria-label="Обновить" title="Обновить">
          <RefreshCw size={15} className={loading ? "animate-spin" : ""} />
        </Button>
      </PageHeader>

      {!loading && skills.length === 0 ? (
        <div className="rounded-xl border border-dashed border-border-subtle py-16 text-center text-sm text-text-secondary">
          Навыки ещё не обнаружены. Инвентарь появится после запуска выбранного Hermes.
        </div>
      ) : (
        <div className="overflow-hidden rounded-xl border border-border-subtle bg-bg-secondary/40">
          <div className="hidden grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)_100px_100px_120px] gap-3 border-b border-border-subtle px-4 py-2 text-[11px] font-semibold uppercase tracking-wide text-text-tertiary md:grid">
            <span>Навык</span><span>Владелец</span><span>Версия</span><span>Состояние</span><span>Активность</span>
          </div>
          <ul className="divide-y divide-border-subtle/60">
            {skills.map((skill) => (
              <li
                key={`${skill.ownership}:${skill.name}`}
                className="grid gap-2 px-4 py-3 md:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)_100px_100px_120px] md:items-center md:gap-3"
              >
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="truncate font-mono text-sm text-text-primary">{skill.name}</span>
                    {skill.pinned && (
                      <span className="rounded bg-accent/15 px-1.5 py-0.5 text-[10px] font-medium text-accent">pinned</span>
                    )}
                  </div>
                  <p className="mt-0.5 truncate font-mono text-[11px] text-text-tertiary" title={skill.content_hash}>
                    sha256:{skill.content_hash.slice(0, 12)} · {skill.source}
                  </p>
                </div>
                <span className="text-xs text-text-secondary">{OWNERSHIP[skill.ownership]}</span>
                <span className="font-mono text-xs text-text-secondary">{skill.version || "—"}</span>
                <span className="text-xs text-text-secondary">{skill.state}</span>
                <span className="text-xs text-text-tertiary" title={usedExact(skill.last_used_at ?? skill.updated_at)}>
                  {skill.last_used_at ? usedAgo(skill.last_used_at) : "не запускался"}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

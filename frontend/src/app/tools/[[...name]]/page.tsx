"use client";

import { useCallback, useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";

import { api } from "@/lib/api";
import { toast } from "@/lib/toast";
import type { McpTool } from "@/lib/types";
import { cn } from "@/lib/utils";
import { usedAgo } from "@/lib/usedAgo";
import { useDialogRoute } from "@/lib/use-dialog-route";
import { Button } from "@/components/ui/button";
import { NotFoundDialog } from "@/components/NotFoundDialog";
import { PageHeader } from "@/components/PageHeader";
import { ToolDetailDialog } from "@/components/ToolDetailDialog";

export default function ToolsPage() {
  const [tools, setTools] = useState<McpTool[]>([]);
  const [loading, setLoading] = useState(false);
  // деталка ↔ URL /tools/{name}: объект деривируется из списка, локального selected нет
  const route = useDialogRoute("/tools");
  const selected = route.param ? (tools.find((t) => t.name === route.param) ?? null) : null;
  const notFound = Boolean(route.param) && !loading && tools.length > 0 && !selected;

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setTools(await api.listMcpTools());
    } catch (e) {
      toast.error(`Не удалось загрузить инструменты: ${e}`);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  // Группируем по категории, сохраняя порядок из API (он уже отсортирован по категориям, затем по имени).
  const groups: { category: string; tools: McpTool[] }[] = [];
  for (const t of tools) {
    let g = groups.find((x) => x.category === t.category);
    if (!g) {
      g = { category: t.category, tools: [] };
      groups.push(g);
    }
    g.tools.push(t);
  }

  return (
    <div className="space-y-5">
      <PageHeader
        title="Инструменты"
        info="MCP-тулы, которые видит Hermes — из живого реестра. Клик по тулу — описание, параметры и исходник."
      >
        <Button variant="outline" size="icon" onClick={load} aria-label="Обновить" title="Обновить">
          <RefreshCw size={15} className={loading ? "animate-spin" : ""} />
        </Button>
      </PageHeader>

      {tools.length === 0 && !loading ? (
        <div className="rounded-xl border border-dashed border-border-subtle py-16 text-center text-sm text-text-secondary">
          Нет тулов
        </div>
      ) : (
        <div className="space-y-6">
          {groups.map((g) => (
            <section key={g.category} className="space-y-2">
              <div className="flex items-center gap-2">
                <h2 className="font-display text-sm font-semibold text-text-secondary">{g.category}</h2>
                <span className="text-xs text-text-tertiary">{g.tools.length}</span>
              </div>
              <div className="grid gap-2 sm:grid-cols-2">
                {g.tools.map((t) => (
                  <button
                    key={t.name}
                    onClick={() => route.open(t.name)}
                    className="group flex flex-col gap-1 rounded-xl border border-border-subtle bg-bg-secondary/40 px-3.5 py-3 text-left transition-colors hover:border-input hover:bg-bg-tertiary/40"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-sm text-text-primary">{t.name}</span>
                      <span
                        className={cn(
                          "shrink-0 text-[11px]",
                          t.last_used_at ? "text-text-tertiary" : "text-text-tertiary/60",
                        )}
                      >
                        {usedAgo(t.last_used_at)}
                      </span>
                    </div>
                    <span className="line-clamp-2 text-xs leading-relaxed text-text-tertiary">
                      {firstLine(t.description)}
                    </span>
                  </button>
                ))}
              </div>
            </section>
          ))}
        </div>
      )}

      <ToolDetailDialog tool={selected} onClose={route.close} />
      <NotFoundDialog open={notFound} onClose={route.close} text="Такого инструмента нет в реестре." />
    </div>
  );
}

function firstLine(s: string): string {
  const line = (s || "").trim().split("\n")[0];
  return line.length > 140 ? line.slice(0, 140) + "…" : line;
}

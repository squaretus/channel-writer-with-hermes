"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { Clock, X } from "lucide-react";

import type { McpTool } from "@/lib/types";
import { usedExact } from "@/lib/usedAgo";
import { CodeBlock } from "@/components/ui/CodeBlock";

// Читаемый тип параметра из JSON-schema: прямой type, либо не-null варианты anyOf, иначе any.
function paramType(p: { type?: string; anyOf?: { type?: string }[] }): string {
  if (p.type) return p.type;
  const ts = (p.anyOf ?? []).map((a) => a.type).filter((t): t is string => !!t && t !== "null");
  return ts.length ? ts.join(" | ") : "any";
}

export function ToolDetailDialog({ tool, onClose }: { tool: McpTool | null; onClose: () => void }) {
  const open = Boolean(tool);
  const props = tool?.parameters?.properties ?? {};
  const required = new Set(tool?.parameters?.required ?? []);
  const params = Object.entries(props);

  return (
    <Dialog.Root open={open} onOpenChange={(o) => !o && onClose()}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm" />
        <Dialog.Content className="fixed left-1/2 top-1/2 z-50 flex max-h-[85vh] w-[min(640px,calc(100vw-2rem))] -translate-x-1/2 -translate-y-1/2 flex-col overflow-hidden rounded-2xl border border-border-subtle bg-bg-secondary shadow-2xl shadow-black/50 outline-none">
          {tool && (
            <>
              <div className="flex items-start justify-between gap-3 border-b border-border-subtle px-5 py-4">
                <div className="min-w-0">
                  <Dialog.Title className="truncate font-mono text-[15px] font-semibold text-text-primary">
                    {tool.name}
                  </Dialog.Title>
                  <div className="mt-1 flex flex-wrap items-center gap-2">
                    <span className="inline-block rounded-md bg-bg-tertiary px-1.5 py-0.5 text-[11px] font-medium text-text-secondary">
                      {tool.category}
                    </span>
                    <span className="inline-flex items-center gap-1 text-[11px] text-text-tertiary">
                      <Clock size={11} />
                      {usedExact(tool.last_used_at)}
                    </span>
                  </div>
                </div>
                <Dialog.Close
                  aria-label="Закрыть"
                  className="shrink-0 cursor-pointer rounded-md p-1.5 text-text-tertiary transition-colors hover:bg-bg-tertiary hover:text-text-primary"
                >
                  <X size={16} />
                </Dialog.Close>
              </div>

              <div className="space-y-4 overflow-y-auto px-5 py-4">
                <p className="whitespace-pre-wrap break-words text-sm leading-relaxed text-text-secondary">
                  {tool.description || "— без описания —"}
                </p>

                <div>
                  <div className="mb-1.5 text-xs font-medium uppercase tracking-wide text-text-tertiary">
                    Параметры
                  </div>
                  {params.length === 0 ? (
                    <div className="text-sm text-text-tertiary">Без параметров</div>
                  ) : (
                    <div className="space-y-1.5">
                      {params.map(([name, p]) => (
                        <div key={name} className="rounded-lg border border-border-subtle bg-bg px-3 py-2">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-mono text-sm text-text-primary">{name}</span>
                            <span className="rounded-md bg-bg-tertiary px-1.5 py-0.5 font-mono text-[11px] text-text-secondary">
                              {paramType(p)}
                            </span>
                            {required.has(name) ? (
                              <span className="rounded-md bg-accent/15 px-1.5 py-0.5 text-[11px] font-medium text-accent">
                                обязательный
                              </span>
                            ) : (
                              <span className="text-[11px] text-text-tertiary">необязательный</span>
                            )}
                          </div>
                          {p.description && (
                            <p className="mt-1 text-xs leading-relaxed text-text-tertiary">{p.description}</p>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                <CodeBlock
                  code={tool.source}
                  showLabel="Показать исходник"
                  hideLabel="Скрыть исходник"
                  resetKey={tool.name}
                />
              </div>
            </>
          )}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

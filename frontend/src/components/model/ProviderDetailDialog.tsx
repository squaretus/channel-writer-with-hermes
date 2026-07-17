"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { Trash2 } from "lucide-react";
import { useEffect, useState } from "react";

import type { AgentDefinition, HermesInstance, LlmProvider, ProviderTypeInfo } from "@/lib/types";
import { InlineEdit } from "@/components/ui/InlineEdit";
import { Modal, ModalClose } from "@/components/ui/Modal";
import { Pill } from "@/components/ui/Pill";
import { Switch } from "@/components/ui/Switch";
import { ConnectionSection, ModelSection, TestSection } from "./ProviderSections";
import { ProviderAgentAccess } from "./ProviderAgentAccess";
import { useProviderModels } from "./useProviderModels";
import { type Role, StatusChip, useCooldownTick } from "./status";

export function ProviderDetailDialog({
  p,
  role,
  types,
  agents,
  onClose,
  onPatch,
  onModel,
  onTested,
  onDelete,
}: {
  p: LlmProvider | null;
  role: Role | null;
  types: ProviderTypeInfo[];
  agents: AgentDefinition[];
  onClose: () => void;
  onPatch: (body: Record<string, unknown>) => void | Promise<void>;
  onModel: (v: string) => void | Promise<void>;
  onTested: () => void | Promise<void>;
  onDelete: () => void | Promise<void>;
}) {
  return (
    <Modal open={Boolean(p)} onClose={onClose} width={640}>
      {/* key по id: смена провайдера сбрасывает черновики полей (поллинг их не перетирает) */}
      {p && (
        <Body
          key={p.id}
          p={p}
          role={role}
          typeInfo={types.find((t) => t.id === p.provider_type) ?? null}
          agents={agents}
          onPatch={onPatch}
          onModel={onModel}
          onTested={onTested}
          onDelete={onDelete}
        />
      )}
    </Modal>
  );
}

function Body({
  p,
  role,
  typeInfo,
  agents,
  onPatch,
  onModel,
  onTested,
  onDelete,
}: {
  p: LlmProvider;
  role: Role | null;
  typeInfo: ProviderTypeInfo | null;
  agents: AgentDefinition[];
  onPatch: (body: Record<string, unknown>) => void | Promise<void>;
  onModel: (v: string) => void | Promise<void>;
  onTested: () => void | Promise<void>;
  onDelete: () => void | Promise<void>;
}) {

  const needsKey = typeInfo ? typeInfo.needs_key : true;
  const isChat = p.category === "chat";
  const [agentKeys, setAgentKeys] = useState<HermesInstance[]>(p.agents);
  const [savingAgents, setSavingAgents] = useState(false);

  useEffect(() => {
    setAgentKeys(p.agents);
  }, [p.agents]);

  const { models, refreshing } = useProviderModels(p.id, p.api_key_set, needsKey);
  useCooldownTick(p); 

  return (
    <>
      <div className="flex items-center justify-between gap-3 border-b border-border-subtle px-5 py-4">
        <div className="flex min-w-0 items-center gap-2.5">
          <Dialog.Title asChild>
            <span className="min-w-0 font-medium">
              <InlineEdit
                value={p.label}
                onCommit={(v) => onPatch({ label: v })}
                ariaLabel="Название провайдера"
              />
            </span>
          </Dialog.Title>
          {role && <Pill tone={role.tone}>{role.text}</Pill>}
          {typeInfo && (
            <span
              className="shrink-0 rounded-md bg-bg-tertiary px-1.5 py-0.5 text-[11px] text-text-tertiary"
              title="Тип провайдера (задаётся при создании)"
            >
              {typeInfo.title}
            </span>
          )}
          <StatusChip p={p} />
        </div>
        <div className="flex shrink-0 items-center gap-2">
          <Switch
            isSelected={p.enabled}
            onChange={(v) => onPatch({ enabled: v })}
            aria-label="Включить провайдер"
          />
          <ModalClose />
        </div>
      </div>

      <div className="space-y-5 overflow-y-auto px-5 py-4">
        <ModelSection
          p={p}
          models={models}
          refreshing={refreshing}
          isChat={isChat}
          needsKey={needsKey}
          onModel={onModel}
          onPatch={onPatch}
        />
        <section>
          <div className="mb-1.5 text-xs font-medium uppercase tracking-wide text-text-tertiary">
            Доступ агентам
          </div>
          <ProviderAgentAccess
            values={agentKeys}
            agents={agents}
            disabled={savingAgents}
            onChange={(next) => {
              if (savingAgents) return;
              setAgentKeys(next);
              setSavingAgents(true);
              void Promise.resolve(onPatch({ agents: next }))
                .catch(() => undefined)
                .finally(() => {
                  setSavingAgents(false);
                });
            }}
            className="h-9 w-full justify-between"
          />
        </section>
        <ConnectionSection p={p} typeInfo={typeInfo} onPatch={onPatch} />
        <TestSection p={p} hasKey={p.api_key_set || !needsKey} onTested={onTested} />
      </div>

      <div className="flex items-center justify-start border-t border-border-subtle px-5 py-3">
        <button
          onClick={onDelete}
          className="inline-flex cursor-pointer items-center gap-1.5 rounded-md px-2 py-1 text-xs text-danger transition-colors hover:bg-danger/10"
        >
          <Trash2 size={13} />
          Удалить провайдер
        </button>
      </div>
    </>
  );
}

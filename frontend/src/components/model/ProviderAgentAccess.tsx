"use client";

import type { AgentDefinition, HermesInstance } from "@/lib/types";
import { MultiSearchSelect } from "@/components/ui/MultiSearchSelect";

export function ProviderAgentAccess({
  values,
  agents,
  onChange,
  className,
  disabled = false,
}: {
  values: HermesInstance[];
  agents: AgentDefinition[];
  onChange: (values: HermesInstance[]) => void;
  className?: string;
  disabled?: boolean;
}) {
  return (
    <MultiSearchSelect
      values={values}
      onChange={(next) => onChange(next as HermesInstance[])}
      options={agents.map((agent) => ({
        value: agent.key,
        label: agent.label,
        hint: agent.key,
      }))}
      label="Агенты"
      placeholder="Никому"
      searchPlaceholder="Поиск агента…"
      empty="Агенты не найдены"
      className={className}
      matchTriggerWidth
      disabled={disabled}
    />
  );
}

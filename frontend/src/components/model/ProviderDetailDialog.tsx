"use client";

import { useEffect, useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { Trash2, X } from "lucide-react";

import { api } from "@/lib/api";
import type { LlmProvider, ProviderTypeInfo } from "@/lib/types";
import { InlineEdit } from "@/components/ui/InlineEdit";
import { Pill } from "@/components/ui/Pill";
import { SearchSelect } from "@/components/ui/SearchSelect";
import { Switch } from "@/components/ui/Switch";
import { ExtraParamsField, parseExtraParams } from "./ExtraParamsField";
import { ProviderTest } from "./ProviderTest";
import { cooldownSeconds, isCooling, type Role, StatusChip, useCooldownTick } from "./status";

const inputCls =
  "w-full rounded-lg border border-input bg-bg-primary px-2.5 py-1.5 text-sm text-text-primary outline-none focus:border-ring";

/** Деталка провайдера (/model/{uuid}): всё редактирование и «большие данные» — здесь,
 * список остаётся компактным. Провайдер деривируется из поллящегося списка → квоты/кулдаун живые. */
export function ProviderDetailDialog({
  p,
  role,
  types,
  onClose,
  onPatch,
  onModel,
  onTested,
  onDelete,
}: {
  p: LlmProvider | null;
  role: Role | null;
  types: ProviderTypeInfo[];
  onClose: () => void;
  onPatch: (body: Record<string, unknown>) => void | Promise<void>;
  onModel: (v: string) => void | Promise<void>;
  onTested: () => void | Promise<void>;
  onDelete: () => void | Promise<void>;
}) {
  return (
    <Dialog.Root open={Boolean(p)} onOpenChange={(o) => !o && onClose()}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm" />
        <Dialog.Content className="fixed left-1/2 top-1/2 z-50 flex max-h-[85vh] w-[min(640px,calc(100vw-2rem))] -translate-x-1/2 -translate-y-1/2 flex-col overflow-hidden rounded-2xl border border-border-subtle bg-bg-secondary shadow-2xl shadow-black/50 outline-none">
          {/* key по id: смена провайдера сбрасывает черновики полей (поллинг их не перетирает) */}
          {p && (
            <Body
              key={p.id}
              p={p}
              role={role}
              typeInfo={types.find((t) => t.id === p.provider_type) ?? null}
              onPatch={onPatch}
              onModel={onModel}
              onTested={onTested}
              onDelete={onDelete}
            />
          )}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section>
      <div className="mb-1.5 text-xs font-medium uppercase tracking-wide text-text-tertiary">{title}</div>
      {children}
    </section>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="flex flex-col gap-1">
      <span className="text-xs text-text-tertiary">{label}</span>
      {children}
    </label>
  );
}

function Body({
  p,
  role,
  typeInfo,
  onPatch,
  onModel,
  onTested,
  onDelete,
}: {
  p: LlmProvider;
  role: Role | null;
  typeInfo: ProviderTypeInfo | null;
  onPatch: (body: Record<string, unknown>) => void | Promise<void>;
  onModel: (v: string) => void | Promise<void>;
  onTested: () => void | Promise<void>;
  onDelete: () => void | Promise<void>;
}) {
  // Правила типа (реестр с сервера); нет данных о типе → консервативно как раньше (ключ нужен).
  const needsKey = typeInfo ? typeInfo.needs_key : true;
  const urlEditable = typeInfo ? typeInfo.base_url_editable : true;
  const tokenParam = typeInfo?.token_param ?? "max_tokens";
  const isChat = p.category === "chat"; // reasoning-режим — только у чат-моделей
  // ЕДИНАЯ проверка (запрос модели + лимиты) — для chat и embedding; speech пока нет (нужен аудио-вход).
  const isTestable = p.category !== "speech";

  const [key, setKey] = useState("");
  const [baseUrl, setBaseUrl] = useState(p.base_url);
  const [maxTokens, setMaxTokens] = useState(p.max_tokens?.toString() ?? "");
  const [extraText, setExtraText] = useState(
    Object.keys(p.extra_params ?? {}).length ? JSON.stringify(p.extra_params, null, 2) : "",
  );
  const [models, setModels] = useState<{ id: string; free: boolean }[]>([]);
  const [modelsRefreshing, setModelsRefreshing] = useState(false);
  useCooldownTick(p); // живой счётчик кулдауна между поллингами

  // Кэш моделей: мгновенно из БД (GET), затем освежаем в фоне (POST refresh — живой запрос).
  useEffect(() => {
    let alive = true;
    api.providerModels(p.id).then((r) => alive && setModels(r.models)).catch(() => {});
    if (p.api_key_set || !needsKey) {
      setModelsRefreshing(true);
      api
        .refreshProviderModels(p.id)
        .then((r) => alive && setModels(r.models))
        .catch(() => {})
        .finally(() => alive && setModelsRefreshing(false));
    }
    return () => {
      alive = false;
    };
  }, [p.id, p.api_key_set, needsKey]);

  const extra = parseExtraParams(extraText);
  const savedExtra = Object.keys(p.extra_params ?? {}).length
    ? JSON.stringify(p.extra_params, null, 2)
    : "";
  const extraDirty = typeInfo?.supports_extra_params && extraText !== savedExtra;

  // Все поля подключения — inline-сохранение по потере фокуса (кнопки «Сохранить» нет).
  function saveBaseUrl() {
    const v = baseUrl.trim();
    if (urlEditable && v && v !== p.base_url) onPatch({ base_url: v });
  }
  function saveMaxTokens() {
    if ((maxTokens || "") !== (p.max_tokens?.toString() ?? "")) {
      onPatch({ max_tokens: maxTokens ? Number(maxTokens) : null });
    }
  }
  function saveExtra() {
    if (extraDirty && "value" in extra) onPatch({ extra_params: extra.value });
  }

  // Inline-сохранение ключа (по blur/Enter) — новый ключ применяется сразу, поле очищается.
  function saveKey() {
    const v = key.trim();
    if (v) {
      onPatch({ api_key: v });
      setKey("");
    }
  }

  // Enter в однострочном поле → снять фокус (триггерит inline-save по blur).
  const blurOnEnter = (e: React.KeyboardEvent) => {
    if (e.key === "Enter") {
      e.preventDefault();
      (e.target as HTMLInputElement).blur();
    }
  };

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
          <Dialog.Close
            aria-label="Закрыть"
            className="cursor-pointer rounded-md p-1.5 text-text-tertiary transition-colors hover:bg-bg-tertiary hover:text-text-primary"
          >
            <X size={16} />
          </Dialog.Close>
        </div>
      </div>

      <div className="space-y-5 overflow-y-auto px-5 py-4">
        <Section title={modelsRefreshing ? "Модель · обновляется…" : "Модель"}>
          <div className="grid gap-2.5 sm:grid-cols-[1fr_auto]">
            {/* Только выбор из списка (без свободного ввода). Список пуст (нет/невалидный ключ) → поле
                затемнено; текущая модель всё равно видна. */}
            <SearchSelect
              value={p.model}
              onChange={onModel}
              className="h-9"
              disabled={models.length === 0}
              placeholder={
                modelsRefreshing
                  ? "загрузка моделей…"
                  : needsKey && !p.api_key_set
                    ? "вставьте ключ — появится список"
                    : "модели не загрузились — проверьте ключ"
              }
              searchPlaceholder="Поиск модели…"
              options={[
                // Текущая модель, если её нет в подтянутом списке (free неизвестен → без группы,
                // рендерится сверху без заголовка).
                ...(models.some((m) => m.id === p.model) || !p.model
                  ? []
                  : [{ value: p.model, label: p.model }]),
                ...[...models]
                  .sort((a, b) => Number(b.free) - Number(a.free)) // бесплатные — сверху
                  .map((m) => ({
                    value: m.id,
                    label: m.id,
                    group: m.free ? "Бесплатно" : "Платно",
                  })),
              ]}
            />
            {/* reasoning — только для чат-моделей (у эмбеддингов и распознавания речи неприменимо). */}
            {isChat && (
              <select
                value={p.reasoning_effort}
                onChange={(e) => onPatch({ reasoning_effort: e.target.value })}
                title="Reasoning-режим (по доке провайдера)"
                className="h-9 rounded-lg border border-input bg-bg-primary px-1.5 text-xs text-text-secondary outline-none focus:border-ring"
              >
                <option value="off">reasoning: off</option>
                <option value="none">none</option>
                <option value="low">low</option>
                <option value="medium">medium</option>
                <option value="high">high</option>
              </select>
            )}
          </div>
          {isChat && (
            <p className="mt-1 text-[11px] text-text-tertiary">
              Смена модели применяется сразу и сразу же проверяется её лимит.
            </p>
          )}
        </Section>

        <Section title="Подключение">
          <div className="grid gap-2.5 sm:grid-cols-2">
            {urlEditable ? (
              <Field label="base_url (адрес сервера)">
                <input
                  className={`${inputCls} font-mono text-xs`}
                  value={baseUrl}
                  onChange={(e) => setBaseUrl(e.target.value)}
                  onBlur={saveBaseUrl}
                  onKeyDown={blurOnEnter}
                />
              </Field>
            ) : (
              <Field label="base_url (фиксирован типом)">
                <span className="truncate rounded-lg border border-border-subtle bg-bg px-2.5 py-1.5 font-mono text-xs text-text-tertiary">
                  {p.base_url}
                </span>
              </Field>
            )}
            <Field label={`${tokenParam} (опц.)`}>
              <input
                className={inputCls}
                value={maxTokens}
                inputMode="numeric"
                placeholder="—"
                onChange={(e) => setMaxTokens(e.target.value.replace(/[^0-9]/g, ""))}
                onBlur={saveMaxTokens}
                onKeyDown={blurOnEnter}
              />
            </Field>
            {needsKey && (
              <Field label={p.api_key_set ? `Ключ задан (${p.api_key_head}…)` : "Ключ не задан"}>
                {/* Inline-сохранение: ключ применяется по потере фокуса / Enter — без отдельной кнопки. */}
                <input
                  className={`${inputCls} font-mono text-xs`}
                  type="password"
                  value={key}
                  placeholder="вставить новый ключ — сохранится сразу"
                  onChange={(e) => setKey(e.target.value)}
                  onBlur={() => saveKey()}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") {
                      e.preventDefault();
                      (e.target as HTMLInputElement).blur();
                    }
                  }}
                />
              </Field>
            )}
            {typeInfo?.supports_extra_params && (
              <div className="sm:col-span-2">
                <Field label="Доп-параметры запроса (JSON, опц.)">
                  <ExtraParamsField text={extraText} onText={setExtraText} onBlur={saveExtra} />
                </Field>
              </div>
            )}
          </div>
        </Section>

        {isTestable && (
          <Section title="Проверка">
            <div className="space-y-2">
              {/* Одна кнопка: живой запрос (chat → вопрос модели, embedding → вектор) + обновление лимитов. */}
              <ProviderTest
                providerId={p.id}
                hasKey={p.api_key_set || !needsKey}
                onTested={onTested}
              />
              <div className="rounded-lg border border-border-subtle bg-bg px-3 py-2.5">
                <QuotaRows p={p} />
                <div className="mt-2 text-[11px] text-text-tertiary">
                  {p.checked_at
                    ? `проверен ${new Date(p.checked_at).toLocaleTimeString("ru")}`
                    : "ещё не проверялся"}
                </div>
              </div>
            </div>
          </Section>
        )}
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

function QuotaRows({ p }: { p: LlmProvider }) {
  const rows: { k: string; v: string }[] = [];
  // «сделано/лимит» — только когда провайдер отдаёт и лимит, и остаток (Groq). Иначе не выдумываем цифры.
  if (p.limit_requests != null && p.remaining_requests != null) {
    rows.push({ k: "запросы", v: `${p.limit_requests - p.remaining_requests} / ${p.limit_requests}` });
  }
  if (p.limit_tokens != null && p.remaining_tokens != null) {
    rows.push({ k: "токены (окно)", v: `${p.limit_tokens - p.remaining_tokens} / ${p.limit_tokens}` });
  }
  if (isCooling(p)) rows.push({ k: "кулдаун", v: `сброс через ~${cooldownSeconds(p)} с` });

  return (
    <div className="space-y-1">
      {rows.length === 0 && (
        <div className="text-xs text-text-tertiary">
          {p.status === "ok" ? "лимит провайдером не отдаётся (только статус)" : "нет данных о квоте"}
        </div>
      )}
      {rows.map((r) => (
        <div key={r.k} className="flex items-baseline justify-between gap-3 text-xs">
          <span className="text-text-tertiary">{r.k}</span>
          <span className="font-mono tabular-nums text-text-secondary">{r.v}</span>
        </div>
      ))}
      {/* Текст ошибки НЕ дублируем здесь — он уже в блоке результата «Проверки» выше (ProviderTest). */}
    </div>
  );
}

import { useState } from "react";

import { formatTime } from "@/lib/format";
import type { LlmProvider, ProviderTypeInfo } from "@/lib/types";
import { SearchSelect } from "@/components/ui/SearchSelect";
import { ExtraParamsField, parseExtraParams } from "./ExtraParamsField";
import { ProviderTest } from "./ProviderTest";
import { cooldownSeconds, isCooling } from "./status";

const inputCls =
  "w-full rounded-lg border border-input bg-bg-primary px-2.5 py-1.5 text-sm text-text-primary outline-none focus:border-ring";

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

// Enter в однострочном поле → снять фокус (триггерит inline-save по blur).
const blurOnEnter = (e: React.KeyboardEvent) => {
  if (e.key === "Enter") {
    e.preventDefault();
    (e.target as HTMLInputElement).blur();
  }
};

/** Секция «Модель»: только выбор из подтянутого списка (без свободного ввода) + reasoning у чата. */
export function ModelSection({
  p,
  models,
  refreshing,
  isChat,
  needsKey,
  onModel,
  onPatch,
}: {
  p: LlmProvider;
  models: { id: string; free: boolean }[];
  refreshing: boolean;
  isChat: boolean;
  needsKey: boolean;
  onModel: (v: string) => void | Promise<void>;
  onPatch: (body: Record<string, unknown>) => void | Promise<void>;
}) {
  return (
    <Section title={refreshing ? "Модель · обновляется…" : "Модель"}>
      <div className="grid gap-2.5 sm:grid-cols-[1fr_auto]">
        {/* Список пуст (нет/невалидный ключ) → поле затемнено; текущая модель всё равно видна. */}
        <SearchSelect
          value={p.model}
          onChange={onModel}
          className="h-9"
          disabled={models.length === 0}
          placeholder={
            refreshing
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
  );
}

/** Секция «Подключение»: base_url / кап токенов / ключ / доп-параметры. Черновики полей живут
 * здесь (inline-сохранение по blur/Enter); Body сбрасывает их через key={p.id}. */
export function ConnectionSection({
  p,
  typeInfo,
  onPatch,
}: {
  p: LlmProvider;
  typeInfo: ProviderTypeInfo | null;
  onPatch: (body: Record<string, unknown>) => void | Promise<void>;
}) {
  const needsKey = typeInfo ? typeInfo.needs_key : true;
  const urlEditable = typeInfo ? typeInfo.base_url_editable : true;
  const tokenParam = typeInfo?.token_param ?? "max_tokens";

  const [key, setKey] = useState("");
  const [baseUrl, setBaseUrl] = useState(p.base_url);
  const [maxTokens, setMaxTokens] = useState(p.max_tokens?.toString() ?? "");
  const [extraText, setExtraText] = useState(
    Object.keys(p.extra_params ?? {}).length ? JSON.stringify(p.extra_params, null, 2) : "",
  );

  const extra = parseExtraParams(extraText);
  const savedExtra = Object.keys(p.extra_params ?? {}).length
    ? JSON.stringify(p.extra_params, null, 2)
    : "";
  const extraDirty = typeInfo?.supports_extra_params && extraText !== savedExtra;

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
  function saveKey() {
    const v = key.trim();
    if (v) {
      onPatch({ api_key: v });
      setKey("");
    }
  }

  return (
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
              onBlur={saveKey}
              onKeyDown={blurOnEnter}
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
  );
}

/** Секция «Проверка»: единый живой тест (chat → вопрос модели, embedding → вектор) + блок квоты. */
export function TestSection({
  p,
  hasKey,
  onTested,
}: {
  p: LlmProvider;
  hasKey: boolean;
  onTested: () => void | Promise<void>;
}) {
  return (
    <Section title="Проверка">
      <div className="space-y-2">
        <ProviderTest providerId={p.id} hasKey={hasKey} onTested={onTested} />
        <div className="rounded-lg border border-border-subtle bg-bg px-3 py-2.5">
          <QuotaRows p={p} />
          <div className="mt-2 text-[11px] text-text-tertiary">
            {p.checked_at ? `проверен ${formatTime(p.checked_at)}` : "ещё не проверялся"}
          </div>
        </div>
      </div>
    </Section>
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

"use client";

import { useEffect, useMemo, useState } from "react";

import { api } from "@/lib/api";
import type { LlmProviderInput, ProviderCategory, ProviderTypeInfo } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { SearchSelect } from "@/components/ui/SearchSelect";
import { ExtraParamsField, parseExtraParams } from "./ExtraParamsField";

// Единая высота контролов (h-9) → инпут и SearchSelect совпадают, поля не «пляшут» при смене
// инпут↔список моделей. Метки в одну строку (truncate) → контролы левой/правой колонки всегда на одной линии.
const inputCls =
  "h-9 w-full rounded-lg border border-input bg-bg-primary px-2.5 text-sm text-text-primary outline-none focus:border-ring";

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="flex min-w-0 flex-col gap-1">
      <span className="truncate text-xs text-text-tertiary" title={label}>
        {label}
      </span>
      {children}
    </label>
  );
}

/** Форма добавления провайдера: сначала ВЫБОР ТИПА из серверного реестра, поля — по правилам типа
 * (base_url только у editable-типов, ключ скрыт у ollama, JSON-параметры только у openai_compat).
 * Модели подтягиваются автоматически: ollama — сразу, остальные — после вставки ключа (debounce). */
export function ProviderEditor({
  types,
  category = "chat",
  onSave,
  onCancel,
}: {
  types: ProviderTypeInfo[];
  category?: ProviderCategory; // на какой вкладке добавляем → какие модели листать
  onSave: (b: LlmProviderInput) => void | Promise<void>;
  onCancel: () => void;
}) {
  const [typeId, setTypeId] = useState("");
  const [label, setLabel] = useState("");
  const [baseUrl, setBaseUrl] = useState("");
  const [model, setModel] = useState("");
  const [key, setKey] = useState("");
  const [extraText, setExtraText] = useState("");
  const [models, setModels] = useState<{ id: string; free: boolean }[]>([]);
  const [modelsError, setModelsError] = useState("");

  // На вкладке доступны только типы, способные к её категории (embedding — openrouter/gemini/ollama/
  // openai_compat; speech — groq/openai_compat; chat — все).
  const typeOptions = useMemo(
    () => types.filter((x) => x.categories.includes(category)),
    [types, category],
  );
  const t = useMemo(() => typeOptions.find((x) => x.id === typeId) ?? null, [typeOptions, typeId]);

  function pickType(id: string) {
    const nt = types.find((x) => x.id === id);
    if (!nt) return;
    setTypeId(id);
    // Префиллы по типу; label не перетираем, если пользователь уже вписал своё.
    setLabel((prev) => (prev && prev !== t?.title ? prev : nt.title));
    setBaseUrl(nt.base_url ?? "");
    setModel("");
    setModels([]);
    setModelsError("");
  }

  // Автозагрузка моделей: тип выбран и (ключ вставлен ИЛИ типу он не нужен) и base_url есть,
  // если тип его требует. Debounce 600мс — не дёргать провайдера на каждый символ ключа.
  useEffect(() => {
    if (!t) return;
    if (t.needs_key && !key) return;
    if (t.base_url_editable && !baseUrl) return;
    const timer = setTimeout(async () => {
      try {
        const r = await api.providerTypeModels(t.id, {
          api_key: key || undefined,
          base_url: t.base_url_editable ? baseUrl : undefined,
          category,
        });
        setModels(r.models);
        setModelsError(r.error ?? "");
      } catch (e) {
        setModels([]);
        setModelsError(String(e));
      }
    }, 600);
    return () => clearTimeout(timer);
  }, [t, key, baseUrl, category]);

  const extra = parseExtraParams(extraText);
  const extraOk = !t?.supports_extra_params || "value" in extra;
  const valid = Boolean(t && label && model && (!t.base_url_editable || baseUrl) && extraOk);

  function save() {
    if (!t) return;
    const body: LlmProviderInput = {
      label, provider_type: t.id, category, model, api_key: key || undefined,
    };
    if (t.base_url_editable) body.base_url = baseUrl;
    if (t.supports_extra_params && "value" in extra && Object.keys(extra.value).length) {
      body.extra_params = extra.value;
    }
    onSave(body);
  }

  return (
    <div className="rounded-xl border border-accent/40 bg-bg-secondary p-4">
      <div className="grid gap-2.5 sm:grid-cols-2">
        <Field label="Тип провайдера">
          <SearchSelect
            value={typeId}
            onChange={pickType}
            className="h-9"
            placeholder="Выбрать тип…"
            searchPlaceholder="Поиск типа…"
            options={typeOptions.map((x) => ({
              value: x.id,
              label: x.title,
            }))}
          />
        </Field>
        <Field label="Название">
          <input
            className={inputCls}
            value={label}
            onChange={(e) => setLabel(e.target.value)}
            placeholder={t?.title ?? "—"}
            disabled={!t}
          />
        </Field>

        {t?.base_url_editable && (
          <Field label={t.base_url ? "base_url (адрес сервера)" : "base_url (обязателен)"}>
            <input
              className={`${inputCls} font-mono text-xs`}
              value={baseUrl}
              onChange={(e) => setBaseUrl(e.target.value)}
              placeholder={t.base_url ?? "https://.../v1"}
            />
          </Field>
        )}
        {t?.needs_key && (
          <Field label="Ключ (вставь — подтянется список моделей)">
            <input
              className={`${inputCls} font-mono text-xs`}
              type="password"
              value={key}
              onChange={(e) => setKey(e.target.value)}
            />
          </Field>
        )}

        {t && (
          <Field label="Модель">
            {/* Только выбор из подтянутого списка — свободного ввода нет: без валидного ключа список
                не загрузится, поле затемнено. */}
            <SearchSelect
              value={model}
              onChange={setModel}
              className="h-9"
              disabled={models.length === 0}
              placeholder={
                t.needs_key && !key
                  ? "вставьте ключ — появится список"
                  : modelsError
                    ? "модели не загрузились — проверьте ключ"
                    : "загрузка моделей…"
              }
              searchPlaceholder="Поиск модели…"
              options={[...models]
                .sort((a, b) => Number(b.free) - Number(a.free)) // бесплатные — сверху
                .map((m) => ({
                  value: m.id,
                  label: m.id,
                  group: m.free ? "Бесплатно" : "Платно",
                }))}
            />
            {modelsError && <span className="mt-1 text-[11px] text-danger">{modelsError}</span>}
          </Field>
        )}

        {t?.supports_extra_params && (
          <div className="sm:col-span-2">
            <Field label="Доп-параметры запроса (JSON, опц.)">
              <ExtraParamsField text={extraText} onText={setExtraText} />
            </Field>
          </div>
        )}
      </div>
      <div className="mt-3 flex justify-end gap-2">
        <Button variant="ghost" size="sm" onClick={onCancel}>
          Отмена
        </Button>
        <Button size="sm" disabled={!valid} onClick={save}>
          Добавить
        </Button>
      </div>
    </div>
  );
}

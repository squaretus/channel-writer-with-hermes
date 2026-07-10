"use client";

import { useCallback, useEffect, useState } from "react";
import { Plus, RefreshCw } from "lucide-react";

import { api } from "@/lib/api";
import { toast } from "@/lib/toast";
import type { LlmProvider, ProviderTypeInfo } from "@/lib/types";
import { useDialogRoute } from "@/lib/use-dialog-route";
import { Button } from "@/components/ui/button";
import { NotFoundDialog } from "@/components/NotFoundDialog";
import { PageHeader } from "@/components/PageHeader";
import { ProviderDetailDialog } from "@/components/model/ProviderDetailDialog";
import { ProviderEditor } from "@/components/model/ProviderEditor";
import { ProviderRow } from "@/components/model/ProviderRow";
import type { Role } from "@/components/model/status";

export default function ModelPage() {
  const [providers, setProviders] = useState<LlmProvider[]>([]);
  const [types, setTypes] = useState<ProviderTypeInfo[]>([]);
  const [loading, setLoading] = useState(false);
  const [adding, setAdding] = useState(false);

  // Реестр типов статичен — грузим один раз (форма добавления и деталка строятся по нему).
  useEffect(() => {
    api.listProviderTypes().then(setTypes).catch(() => {});
  }, []);

  // деталка ↔ URL /model/{uuid}: провайдер деривируется из поллящегося списка → живые квоты в деталке
  const route = useDialogRoute("/model");
  const selected = route.param ? (providers.find((p) => p.id === route.param) ?? null) : null;
  const notFound = Boolean(route.param) && !loading && providers.length > 0 && !selected;

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setProviders(await api.listProviders()); // порядок и роли — с сервера
    } catch (e) {
      toast.error(`Не удалось загрузить провайдеров: ${e}`);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
    const t = setInterval(load, 30000); // автообновление статусов квоты
    return () => clearInterval(t);
  }, [load]);

  // Роль считает СЕРВЕР (quota-aware, из логики реального роутинга) — здесь только лейбл/цвет.
  const roleOf = useCallback(
    (p: LlmProvider): Role =>
      p.role === "primary"
        ? { text: "основной", cls: "bg-accent/15 text-accent" }
        : p.role === "fallback"
          ? { text: `фолбэк ${p.role_index}`, cls: "bg-bg-tertiary text-text-secondary" }
          : {
              text: p.role === "disabled" ? "выключен" : "нет ключа",
              cls: "bg-bg-tertiary text-text-tertiary",
            },
    [],
  );

  async function patch(id: string, body: Record<string, unknown>) {
    try {
      await api.updateProvider(id, body as never);
      await load();
    } catch (e) {
      toast.error(`Не сохранилось: ${e}`);
    }
  }

  // Смена модели: сервер сам проверяет лимит новой модели после PATCH.
  async function changeModel(id: string, model: string) {
    try {
      await api.updateProvider(id, { model } as never);
      await load();
    } catch (e) {
      toast.error(`Модель не сменилась: ${e}`);
    }
  }

  async function checkOne(id: string) {
    try {
      await api.checkProvider(id);
      await load();
    } catch (e) {
      toast.error(`Проверка не удалась: ${e}`);
    }
  }

  // Атомарный реордеринг на сервере (один запрос вместо двух PATCH); ответ = новый список с ролями.
  async function move(p: LlmProvider, dir: -1 | 1) {
    try {
      setProviders(await api.moveProvider(p.id, dir === -1 ? "up" : "down"));
    } catch (e) {
      toast.error(`Порядок не поменялся: ${e}`);
    }
  }

  async function remove(p: LlmProvider) {
    if (!confirm(`Удалить провайдер «${p.label}»?`)) return;
    try {
      if (route.param === p.id) route.close(); // сначала URL, потом список
      await api.deleteProvider(p.id);
      await load();
    } catch (e) {
      toast.error(`Не удалось удалить провайдер: ${e}`);
    }
  }

  return (
    <div className="space-y-5">
      <PageHeader
        title="Провайдеры"
        info={
          <div className="space-y-1.5">
            <p>
              Провайдеры LLM для Hermes. Порядок = цепочка фолбэка; первый включённый с ключом —
              основной. Клик по провайдеру — настройки, квоты и живой тест. Изменения применяются к
              агенту автоматически (~20с, без перезапуска).
            </p>
            <p>
              Провайдер добавляется выбором ТИПА (Gemini, OpenRouter, Groq, OpenCode Zen, локальная
              Ollama или любой OpenAI-совместимый сервер вроде LiteLLM) — адрес и параметры типа
              известны заранее, список моделей подтягивается автоматически. Ключ хранится в БД
              платформы; LiteLLM без авторизации — вставьте любой непустой ключ. При лимите/ошибке
              основного агент переходит на следующий по порядку.
            </p>
          </div>
        }
      >
        <Button size="sm" onClick={() => setAdding(true)} className="gap-1.5">
          <Plus size={15} />
          Добавить провайдер
        </Button>
        <Button variant="outline" size="icon" onClick={load} aria-label="Обновить" title="Обновить">
          <RefreshCw size={15} className={loading ? "animate-spin" : ""} />
        </Button>
      </PageHeader>

      <div className="space-y-2">
        {adding && (
          <ProviderEditor
            types={types}
            onCancel={() => setAdding(false)}
            onSave={async (body) => {
              try {
                await api.createProvider(body); // позицию (конец цепочки) назначает сервер
                setAdding(false);
                await load();
              } catch (e) {
                toast.error(`Провайдер не добавился: ${e}`);
              }
            }}
          />
        )}

        {providers.map((p) => (
          <ProviderRow
            key={p.id}
            p={p}
            role={roleOf(p)}
            onToggle={(enabled) => patch(p.id, { enabled })}
            onUp={() => move(p, -1)}
            onDown={() => move(p, 1)}
            onOpen={() => route.open(p.id)}
          />
        ))}

        {!loading && providers.length === 0 && (
          <div className="rounded-xl border border-dashed border-border-subtle py-16 text-center text-sm text-text-secondary">
            Нет провайдеров
          </div>
        )}
      </div>

      <ProviderDetailDialog
        p={selected}
        role={selected ? roleOf(selected) : null}
        types={types}
        onClose={route.close}
        onPatch={(body) => (selected ? patch(selected.id, body) : undefined)}
        onModel={(v) => (selected ? changeModel(selected.id, v) : undefined)}
        onCheck={() => (selected ? checkOne(selected.id) : undefined)}
        onDelete={() => (selected ? remove(selected) : undefined)}
      />
      <NotFoundDialog open={notFound} onClose={route.close} text="Провайдера с таким id нет." />
    </div>
  );
}

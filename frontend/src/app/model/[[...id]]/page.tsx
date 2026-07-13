"use client";

import { useCallback, useEffect, useState } from "react";
import { AudioLines, Boxes, MessagesSquare, Plus, RefreshCw } from "lucide-react";

import { api } from "@/lib/api";
import { confirmAction } from "@/lib/confirm";
import { toast } from "@/lib/toast";
import type { LlmProvider, ProviderCategory, ProviderTypeInfo } from "@/lib/types";
import { useDialogRoute } from "@/lib/use-dialog-route";
import { Button } from "@/components/ui/button";
import { ScrollArea, ScrollBar } from "@/components/ui/scroll-area";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { NotFoundDialog } from "@/components/NotFoundDialog";
import { PageHeader } from "@/components/PageHeader";
import { ProviderDetailDialog } from "@/components/model/ProviderDetailDialog";
import { ProviderEditor } from "@/components/model/ProviderEditor";
import { ProviderRow } from "@/components/model/ProviderRow";
import type { Role } from "@/components/model/status";

// Rounded-with-icons (originui): пилюли, активная — бренд-азур (bg-primary = accent).
const triggerCls =
  "rounded-full data-[state=active]:bg-primary data-[state=active]:text-primary-foreground data-[state=active]:shadow-none";

export default function ModelPage() {
  const [providers, setProviders] = useState<LlmProvider[]>([]);
  const [types, setTypes] = useState<ProviderTypeInfo[]>([]);
  const [loading, setLoading] = useState(false);
  const [adding, setAdding] = useState(false);
  const [tab, setTabState] = useState<ProviderCategory>("chat");

  // Реестр типов статичен — грузим один раз (форма добавления и деталка строятся по нему).
  useEffect(() => {
    api
      .listProviderTypes()
      .then(setTypes)
      .catch((e) => toast.error(`Не удалось загрузить типы провайдеров: ${e}`));
  }, []);

  // Активная вкладка ↔ URL (?tab=) через history (как useDialogRoute) — deep-link/refresh сохраняют её.
  useEffect(() => {
    const t = new URLSearchParams(window.location.search).get("tab");
    if (t === "embedding" || t === "speech") setTabState(t);
  }, []);
  function setTab(t: ProviderCategory) {
    setTabState(t);
    setAdding(false);
    window.history.replaceState(null, "", t === "chat" ? "/model" : `/model?tab=${t}`);
  }

  // деталка ↔ URL /model/{uuid}: провайдер деривируется из поллящегося списка → живые квоты в деталке
  const route = useDialogRoute("/model");
  const selected = route.param ? (providers.find((p) => p.id === route.param) ?? null) : null;
  const notFound = Boolean(route.param) && !loading && providers.length > 0 && !selected;
  // Открытый провайдер задаёт вкладку (его категория), иначе — выбранная владельцем.
  const activeTab: ProviderCategory = selected ? selected.category : tab;
  const visible = providers.filter((p) => p.category === activeTab);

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

  // Роль считает СЕРВЕР (quota-aware), НЕЗАВИСИМО по каждой категории (у каждой вкладки своя цепочка
  // основной→фолбэки). Единый бейдж — Pill, тон = семантика роли.
  const roleOf = useCallback((p: LlmProvider): Role | null => {
    if (p.role === "primary") return { text: "основной", tone: "accent" };
    if (p.role === "fallback") return { text: `фолбэк ${p.role_index}`, tone: "neutral" };
    if (p.role === "disabled") return { text: "выключен", tone: "muted" };
    if (p.role === "no_key") return { text: "нет ключа", tone: "muted" };
    return null;
  }, []);

  async function patch(id: string, body: Record<string, unknown>) {
    try {
      await api.updateProvider(id, body as never);
      await load();
    } catch (e) {
      toast.error(`Не сохранилось: ${e}`);
    }
  }

  // Смена модели: сервер сам проверяет лимит новой модели после PATCH (для чата).
  async function changeModel(id: string, model: string) {
    try {
      await api.updateProvider(id, { model } as never);
      await load();
    } catch (e) {
      toast.error(`Модель не сменилась: ${e}`);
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
    if (!(await confirmAction({ title: "Удаление провайдера", message: `Удалить провайдер «${p.label}»?`, confirmLabel: "Удалить", variant: "destructive" }))) return;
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
              Провайдеры LLM для Hermes на трёх независимых вкладках: <b>Текстовые</b> — цепочка
              фолбэка агента (первый включённый с ключом — основной), <b>Эмбеддинг</b> и{" "}
              <b>Распознавание речи</b> — отдельные наборы (пока не используются, только управление).
            </p>
            <p>
              Провайдер добавляется выбором ТИПА (список типов ограничен теми, у кого есть модели этой
              категории); модели подтягиваются автоматически и кэшируются. Ключ хранится в БД
              платформы. При лимите/ошибке основного агент переходит на следующий по порядку.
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

      <Tabs value={activeTab} onValueChange={(v) => setTab(v as ProviderCategory)}>
        <ScrollArea>
          {/* Пилюли (rounded-with-icons, originui) по центру страницы */}
          <TabsList className="mx-auto flex w-fit gap-1 bg-transparent p-0">
            <TabsTrigger value="chat" className={triggerCls}>
              <MessagesSquare className="-ms-0.5 me-1.5 opacity-60" size={16} aria-hidden="true" />
              Текстовые
            </TabsTrigger>
            <TabsTrigger value="embedding" className={triggerCls}>
              <Boxes className="-ms-0.5 me-1.5 opacity-60" size={16} aria-hidden="true" />
              Эмбеддинг
            </TabsTrigger>
            <TabsTrigger value="speech" className={triggerCls}>
              <AudioLines className="-ms-0.5 me-1.5 opacity-60" size={16} aria-hidden="true" />
              Распознавание речи
            </TabsTrigger>
          </TabsList>
          <ScrollBar orientation="horizontal" />
        </ScrollArea>
      </Tabs>

      <div className="space-y-2">
        {adding && (
          <ProviderEditor
            key={activeTab}
            types={types}
            category={activeTab}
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

        {visible.map((p) => (
          <ProviderRow
            key={p.id}
            p={p}
            role={roleOf(p)}
            reorderable
            onToggle={(enabled) => patch(p.id, { enabled })}
            onUp={() => move(p, -1)}
            onDown={() => move(p, 1)}
            onOpen={() => route.open(p.id)}
          />
        ))}

        {!loading && visible.length === 0 && (
          <div className="rounded-xl border border-dashed border-border-subtle py-16 text-center text-sm text-text-secondary">
            {activeTab === "chat"
              ? "Нет текстовых провайдеров"
              : activeTab === "embedding"
                ? "Нет эмбеддинг-провайдеров"
                : "Нет провайдеров распознавания речи"}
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
        onTested={load}
        onDelete={() => (selected ? remove(selected) : undefined)}
      />
      <NotFoundDialog open={notFound} onClose={route.close} text="Провайдера с таким id нет." />
    </div>
  );
}

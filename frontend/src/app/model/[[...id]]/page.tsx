"use client";

import { useCallback, useEffect, useState } from "react";
import { Boxes, Import, MessagesSquare, Plus, RefreshCw } from "lucide-react";

import { api } from "@/lib/api";
import { toast } from "@/lib/toast";
import type { LlmProvider, ProviderCategory, ProviderTypeInfo } from "@/lib/types";
import { useDialogRoute } from "@/lib/use-dialog-route";
import { Button } from "@/components/ui/button";
import { ScrollArea, ScrollBar } from "@/components/ui/scroll-area";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { NotFoundDialog } from "@/components/NotFoundDialog";
import { PageHeader } from "@/components/PageHeader";
import { ImportFromCategoryDialog } from "@/components/model/ImportFromCategoryDialog";
import { ProviderDetailDialog } from "@/components/model/ProviderDetailDialog";
import { ProviderEditor } from "@/components/model/ProviderEditor";
import { ProviderRow } from "@/components/model/ProviderRow";
import type { Role } from "@/components/model/status";

const triggerCls =
  "relative overflow-hidden rounded-none border border-border py-2 after:pointer-events-none after:absolute after:inset-x-0 after:bottom-0 after:h-0.5 first:rounded-s last:rounded-e data-[state=active]:bg-muted data-[state=active]:after:bg-primary";

export default function ModelPage() {
  const [providers, setProviders] = useState<LlmProvider[]>([]);
  const [types, setTypes] = useState<ProviderTypeInfo[]>([]);
  const [loading, setLoading] = useState(false);
  const [adding, setAdding] = useState(false);
  const [importing, setImporting] = useState(false);
  const [tab, setTabState] = useState<ProviderCategory>("chat");

  // Реестр типов статичен — грузим один раз (форма добавления и деталка строятся по нему).
  useEffect(() => {
    api.listProviderTypes().then(setTypes).catch(() => {});
  }, []);

  // Активная вкладка ↔ URL (?tab=) через history (как useDialogRoute) — deep-link/refresh сохраняют её.
  useEffect(() => {
    if (new URLSearchParams(window.location.search).get("tab") === "embedding") setTabState("embedding");
  }, []);
  function setTab(t: ProviderCategory) {
    setTabState(t);
    setAdding(false);
    window.history.replaceState(null, "", t === "embedding" ? "/model?tab=embedding" : "/model");
  }

  // деталка ↔ URL /model/{uuid}: провайдер деривируется из поллящегося списка → живые квоты в деталке
  const route = useDialogRoute("/model");
  const selected = route.param ? (providers.find((p) => p.id === route.param) ?? null) : null;
  const notFound = Boolean(route.param) && !loading && providers.length > 0 && !selected;
  // Открытый провайдер задаёт вкладку (его категория), иначе — выбранная владельцем.
  const activeTab: ProviderCategory = selected ? selected.category : tab;
  const otherTab: ProviderCategory = activeTab === "chat" ? "embedding" : "chat";
  const visible = providers.filter((p) => p.category === activeTab);
  const importCandidates = providers.filter((p) => p.category === otherTab);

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

  // Роль считает СЕРВЕР (quota-aware). Эмбеддинги вне чат-цепочки → role=null → бейджа нет.
  const roleOf = useCallback((p: LlmProvider): Role | null => {
    if (p.role === "primary") return { text: "основной", cls: "bg-accent/15 text-accent" };
    if (p.role === "fallback")
      return { text: `фолбэк ${p.role_index}`, cls: "bg-bg-tertiary text-text-secondary" };
    if (p.role === "disabled") return { text: "выключен", cls: "bg-bg-tertiary text-text-tertiary" };
    if (p.role === "no_key") return { text: "нет ключа", cls: "bg-bg-tertiary text-text-tertiary" };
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

  // «Импорт из категории»: клонировать провайдера другой вкладки в текущую (клон без модели, выключен).
  async function importFrom(id: string) {
    try {
      await api.cloneProvider(id, activeTab);
      setImporting(false);
      await load();
      toast.success("Провайдер импортирован — выберите модель, чтобы включить");
    } catch (e) {
      toast.error(`Импорт не удался: ${e}`);
    }
  }

  return (
    <div className="space-y-5">
      <PageHeader
        title="Провайдеры"
        info={
          <div className="space-y-1.5">
            <p>
              Провайдеры LLM для Hermes на двух вкладках: <b>Чат модели</b> — цепочка фолбэка агента
              (первый включённый с ключом — основной), <b>Эмбеддинг модели</b> — отдельный набор
              (пока не используется, только управление). Один провайдер можно завести в обеих: кнопка
              «Импортировать из категории» копирует его со всеми кредами.
            </p>
            <p>
              Провайдер добавляется выбором ТИПА; список моделей подтягивается автоматически (для
              вкладки — чат- или эмбеддинг-модели) и кэшируется. Ключ хранится в БД платформы. При
              лимите/ошибке основного агент переходит на следующий по порядку.
            </p>
          </div>
        }
      >
        <Button variant="outline" size="icon" onClick={load} aria-label="Обновить" title="Обновить">
          <RefreshCw size={15} className={loading ? "animate-spin" : ""} />
        </Button>
      </PageHeader>

      <Tabs value={activeTab} onValueChange={(v) => setTab(v as ProviderCategory)}>
        <ScrollArea>
          <TabsList className="h-auto -space-x-px bg-background p-0 shadow-sm shadow-black/5">
            <TabsTrigger value="chat" className={triggerCls}>
              <MessagesSquare className="-ms-0.5 me-1.5 opacity-60" size={16} aria-hidden="true" />
              Чат модели
            </TabsTrigger>
            <TabsTrigger value="embedding" className={triggerCls}>
              <Boxes className="-ms-0.5 me-1.5 opacity-60" size={16} aria-hidden="true" />
              Эмбеддинг модели
            </TabsTrigger>
          </TabsList>
          <ScrollBar orientation="horizontal" />
        </ScrollArea>
      </Tabs>

      <div className="flex items-center gap-2">
        <Button size="sm" onClick={() => setAdding(true)} className="gap-1.5">
          <Plus size={15} />
          Добавить провайдер
        </Button>
        <Button variant="outline" size="sm" onClick={() => setImporting(true)} className="gap-1.5">
          <Import size={15} />
          Импортировать из категории
        </Button>
      </div>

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
            reorderable={activeTab === "chat"}
            onToggle={(enabled) => patch(p.id, { enabled })}
            onUp={() => move(p, -1)}
            onDown={() => move(p, 1)}
            onOpen={() => route.open(p.id)}
          />
        ))}

        {!loading && visible.length === 0 && (
          <div className="rounded-xl border border-dashed border-border-subtle py-16 text-center text-sm text-text-secondary">
            {activeTab === "chat" ? "Нет чат-провайдеров" : "Нет эмбеддинг-провайдеров"}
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
      <ImportFromCategoryDialog
        open={importing}
        targetCategory={activeTab}
        candidates={importCandidates}
        onClose={() => setImporting(false)}
        onImport={importFrom}
      />
      <NotFoundDialog open={notFound} onClose={route.close} text="Провайдера с таким id нет." />
    </div>
  );
}

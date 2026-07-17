"use client";

import { useCallback, useEffect, useState } from "react";
import { ChevronRight, RotateCcw, ScrollText, Save } from "lucide-react";

import { api } from "@/lib/api";
import { confirmAction } from "@/lib/confirm";
import { toast } from "@/lib/toast";
import { cn } from "@/lib/utils";
import type { HermesInstance, Soul, SoulVersion } from "@/lib/types";
import { usedAgo, usedExact } from "@/lib/usedAgo";
import { PageHeader } from "@/components/PageHeader";
import { Button } from "@/components/ui/button";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";

const AUTHOR_LABEL: Record<string, string> = { owner: "Владелец", agent: "Агент" };

export default function SoulPage() {
  const [instance, setInstance] = useState<HermesInstance>("personal");
  const [soul, setSoul] = useState<Soul | null>(null);
  const [draft, setDraft] = useState(""); 
  const [versions, setVersions] = useState<SoulVersion[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [s, v] = await Promise.all([
        api.getSoul(instance),
        api.listSoulVersions(instance).catch(() => ({ versions: [] })),
      ]);
      setSoul(s);
      setDraft(s.content);
      setVersions(v.versions);
    } catch (e) {
      toast.error(`Не удалось загрузить персону: ${e}`);
    } finally {
      setLoading(false);
    }
  }, [instance]);

  useEffect(() => {
    load();
  }, [load]);

  const cap = soul?.cap ?? 20000;
  const over = draft.length > cap;
  const dirty = soul != null && draft !== soul.content;
  const empty = draft.trim().length === 0;

  const save = async () => {
    if (!dirty || over || empty) return;
    setSaving(true);
    try {
      const s = await api.updateSoul(instance, draft);
      setSoul(s);
      setDraft(s.content);
      const v = await api.listSoulVersions(instance).catch(() => ({ versions: [] }));
      setVersions(v.versions);
      toast.success("Персона сохранена — применится со следующей сессии агента");
    } catch (e) {
      toast.error(`${e}`);
    } finally {
      setSaving(false);
    }
  };

  const revert = async (id: string) => {
    const ok = await confirmAction({
      title: "Откат персоны",
      message: "Откатить персону к этой версии? Текущий текст сохранится в истории.",
      confirmLabel: "Откатить",
    });
    if (!ok) return;
    try {
      const s = await api.revertSoul(instance, id);
      setSoul(s);
      setDraft(s.content);
      const v = await api.listSoulVersions(instance).catch(() => ({ versions: [] }));
      setVersions(v.versions);
      toast.success("Откат выполнен — применится со следующей сессии агента");
    } catch (e) {
      toast.error(`${e}`);
    }
  };

  return (
    <div className="space-y-5">
      <PageHeader
        title="Персона"
        info={
          <div className="space-y-1.5">
            <p>
              У personal и editorial разные <b>SOUL.md</b>, память и контекст. Личный Hermes решает
              общие задачи, редактор канала отвечает только за редакционный контур.
            </p>
            <p>
              Правит владелец здесь или сам агент из чата («поменяй свой тон…»). Каждая правка сохраняет
              версию — можно откатиться. Изменения применяются со <b>следующей сессии</b> агента (плановый
              прогон подхватит сразу, живой чат — после сброса сессии).
            </p>
          </div>
        }
      >
        <Tabs value={instance} onValueChange={(value) => setInstance(value as HermesInstance)}>
          <TabsList>
            <TabsTrigger value="personal">Личный Hermes</TabsTrigger>
            <TabsTrigger value="editorial">Редактор канала</TabsTrigger>
          </TabsList>
        </Tabs>
        <Button
          onClick={save}
          disabled={!dirty || over || empty || saving}
          className="gap-1.5"
        >
          <Save size={15} />
          {saving ? "Сохранение…" : "Сохранить"}
        </Button>
      </PageHeader>

      {loading && soul == null ? (
        <div className="h-[60vh] animate-pulse rounded-xl border border-border-subtle bg-bg-secondary" />
      ) : soul?.unavailable ? (
        <div className="flex flex-col items-center gap-2 rounded-xl border border-dashed border-border-subtle py-20 text-center">
          <ScrollText size={26} className="text-text-tertiary" />
          <p className="text-sm text-text-secondary">Персона пока недоступна</p>
          <p className="max-w-sm text-xs text-text-tertiary">
            Файл SOUL.md не найден на общем томе. Появится после первого запуска агента (entrypoint
            рендерит персону из шаблона при инициализации).
          </p>
        </div>
      ) : (
        <>
          {/* Редактор */}
          <div className="overflow-hidden rounded-xl border border-border-subtle bg-bg-secondary">
            <div className="flex items-center justify-between gap-3 border-b border-border-subtle bg-bg-tertiary/30 px-4 py-2">
              <span className="text-xs text-text-secondary">
                Изменения применятся со следующей сессии агента
              </span>
              <span className={cn("shrink-0 text-xs tabular-nums", over ? "text-danger" : "text-text-tertiary")}>
                {draft.length.toLocaleString("ru-RU")} / {cap.toLocaleString("ru-RU")}
              </span>
            </div>
            <textarea
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              spellCheck={false}
              className={cn(
                "block min-h-[55vh] w-full resize-y bg-bg px-4 py-3 font-mono text-xs leading-relaxed text-text-primary outline-none placeholder:text-text-tertiary",
                over && "text-danger",
              )}
              placeholder="Роль агента, тон канала, правила…"
            />
          </div>
          {over && (
            <p className="text-xs text-danger">
              Превышен лимит на {(draft.length - cap).toLocaleString("ru-RU")} символов — Hermes обрежет
              персону. Сократи текст.
            </p>
          )}

          {/* История версий */}
          <div>
            <h2 className="mb-2 text-sm font-medium text-text-secondary">История версий</h2>
            {versions.length === 0 ? (
              <div className="rounded-xl border border-dashed border-border-subtle py-8 text-center text-xs text-text-tertiary">
                Пока нет сохранённых версий — история появится после первой правки.
              </div>
            ) : (
              <ul className="divide-y divide-border-subtle/60 overflow-hidden rounded-xl border border-border-subtle bg-bg-secondary">
                {versions.map((v) => (
                  <VersionRow
                    key={v.id}
                    instance={instance}
                    version={v}
                    onRevert={() => revert(v.id)}
                  />
                ))}
              </ul>
            )}
          </div>
        </>
      )}
    </div>
  );
}

function VersionRow({
  instance,
  version,
  onRevert,
}: {
  instance: HermesInstance;
  version: SoulVersion;
  onRevert: () => void;
}) {
  const [open, setOpen] = useState(false);
  const [content, setContent] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const toggle = async () => {
    const next = !open;
    setOpen(next);
    if (next && content === null) {
      setLoading(true);
      try {
        const d = await api.getSoulVersion(instance, version.id);
        setContent(d.content);
      } catch (e) {
        toast.error(`Не удалось загрузить версию: ${e}`);
        setContent("");
      } finally {
        setLoading(false);
      }
    }
  };

  const isOwner = version.author === "owner";
  return (
    <li>
      <div className="flex items-center gap-3 px-4 py-2.5">
        <button onClick={toggle} className="flex min-w-0 flex-1 items-center gap-2 text-left">
          <ChevronRight size={14} className={cn("shrink-0 text-text-tertiary transition-transform", open && "rotate-90")} />
          <span
            className={cn(
              "shrink-0 rounded-md px-1.5 py-0.5 text-[11px] font-medium",
              isOwner ? "bg-accent/15 text-accent" : "bg-muted text-text-secondary",
            )}
          >
            {AUTHOR_LABEL[version.author] ?? version.author}
          </span>
          <span className="truncate text-sm text-text-secondary" title={usedExact(version.created_at)}>
            {usedAgo(version.created_at)}
          </span>
          {version.note && <span className="truncate text-xs text-text-tertiary">· {version.note}</span>}
        </button>
        <span className="shrink-0 text-xs tabular-nums text-text-tertiary">
          {version.char_count.toLocaleString("ru-RU")} симв.
        </span>
        <Button variant="ghost" size="sm" onClick={onRevert} className="shrink-0 gap-1 text-xs">
          <RotateCcw size={13} />
          Откатить
        </Button>
      </div>
      {open && (
        <div className="px-4 pb-3">
          {loading ? (
            <div className="h-16 animate-pulse rounded-lg bg-bg-tertiary/40" />
          ) : (
            <pre className="max-h-[40vh] overflow-auto whitespace-pre-wrap break-words rounded-lg border border-border-subtle bg-bg px-3 py-2.5 font-mono text-xs leading-relaxed text-text-secondary">
              {content}
            </pre>
          )}
        </div>
      )}
    </li>
  );
}

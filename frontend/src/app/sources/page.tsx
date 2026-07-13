"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Plus, RefreshCw, Rss, Trash2 } from "lucide-react";

import { api } from "@/lib/api";
import { confirmAction } from "@/lib/confirm";
import { toast } from "@/lib/toast";
import type { Feed } from "@/lib/types";
import { PageHeader } from "@/components/PageHeader";
import { Button } from "@/components/ui/button";
import { ExpandingSearch } from "@/components/ui/ExpandingSearch";
import { InlineEdit } from "@/components/ui/InlineEdit";
import { Pagination } from "@/components/ui/Pagination";
import { Switch } from "@/components/ui/Switch";

const URL_RE = /^https?:\/\/.+/;

export default function SourcesPage() {
  const [feeds, setFeeds] = useState<Feed[]>([]);
  const [loading, setLoading] = useState(false);
  const [url, setUrl] = useState("");
  const [title, setTitle] = useState("");
  const [query, setQuery] = useState(""); // серверный ?q= (ilike по url/названию)
  const [page, setPage] = useState(0);
  const [pageSize, setPageSize] = useState(10);
  const seqRef = useRef(0); // гонкозащита: отбрасываем устаревшие ответы поиска

  const load = useCallback(async () => {
    const seq = ++seqRef.current;
    setLoading(true);
    try {
      const rows = await api.listFeeds(query);
      if (seq !== seqRef.current) return; // пришёл более свежий запрос — этот ответ устарел
      setFeeds(rows);
    } catch (e) {
      if (seq === seqRef.current) toast.error(`Не удалось загрузить источники: ${e}`);
    } finally {
      if (seq === seqRef.current) setLoading(false);
    }
  }, [query]);

  useEffect(() => {
    load();
  }, [load]);
  useEffect(() => setPage(0), [query]);

  async function add() {
    if (!url.trim()) return;
    try {
      await api.createFeed({ url: url.trim(), title: title.trim() });
      setUrl("");
      setTitle("");
      await load();
    } catch (e) {
      toast.error(`Источник не добавился: ${e}`);
    }
  }

  // Оптимистичный PATCH (title/url/enabled): мгновенно в UI → запрос → реконсиляция/откат.
  const patchFeed = useCallback(
    async (id: string, body: { title?: string; url?: string; enabled?: boolean }) => {
      let prev: Feed[] = [];
      setFeeds((cur) => {
        prev = cur;
        return cur.map((f) => (f.id === id ? { ...f, ...body } : f));
      });
      try {
        const upd = await api.updateFeed(id, body);
        setFeeds((cur) => cur.map((f) => (f.id === id ? upd : f)));
      } catch (e) {
        toast.error(`Не сохранилось: ${e}`);
        setFeeds(prev);
      }
    },
    [],
  );

  async function remove(f: Feed) {
    if (!(await confirmAction({ title: "Удаление источника", message: `Удалить источник «${f.title || f.url}»?`, confirmLabel: "Удалить", variant: "destructive" }))) return;
    try {
      await api.deleteFeed(f.id);
      await load();
    } catch (e) {
      toast.error(`Не удалось удалить источник: ${e}`);
    }
  }

  // Клиентская пагинация (сервер уже отдал отфильтрованное по q).
  const pageCount = Math.max(1, Math.ceil(feeds.length / pageSize));
  const safePage = Math.min(page, pageCount - 1);
  const pageRows = feeds.slice(safePage * pageSize, safePage * pageSize + pageSize);

  return (
    <div className="space-y-5">
      <PageHeader
        title="Источники"
        info="RSS/Atom-ленты — попадают в общую ленту вместе с Telegram-каналами. Опрашиваются автоматически; агент читает их через тот же MCP."
      >
        <ExpandingSearch value={query} onChange={setQuery} placeholder="Название или URL…" />
        <Button variant="outline" size="icon" onClick={load} aria-label="Обновить" title="Обновить">
          <RefreshCw size={15} className={loading ? "animate-spin" : ""} />
        </Button>
      </PageHeader>

      <div className="flex flex-wrap gap-2 rounded-xl border border-border-subtle bg-bg-secondary p-3">
        <input
          className="min-w-[240px] flex-1 rounded-lg border border-input bg-bg-primary px-2.5 py-1.5 font-mono text-xs text-text-primary outline-none focus:border-ring"
          placeholder="https://hnrss.org/frontpage"
          value={url}
          onChange={(e) => setUrl(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && add()}
        />
        <input
          className="w-44 rounded-lg border border-input bg-bg-primary px-2.5 py-1.5 text-sm text-text-primary outline-none focus:border-ring"
          placeholder="Название (опц.)"
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && add()}
        />
        <Button size="sm" onClick={add} disabled={!url.trim()} className="gap-1.5">
          <Plus size={15} />
          Добавить
        </Button>
      </div>

      <div className="space-y-2">
        {pageRows.map((f) => (
          <div
            key={f.id}
            className="flex items-center gap-3 rounded-xl border border-border-subtle bg-bg-secondary p-3"
          >
            <span className="grid h-9 w-9 shrink-0 place-items-center rounded-lg bg-bg-tertiary text-text-secondary">
              <Rss size={16} />
            </span>
            <div className="min-w-0 flex-1 space-y-0.5">
              <InlineEdit
                value={f.title}
                onCommit={(v) => patchFeed(f.id, { title: v })}
                placeholder="Без названия"
                ariaLabel="Название источника"
              />
              <InlineEdit
                value={f.url}
                onCommit={(v) => patchFeed(f.id, { url: v })}
                validate={(v) => URL_RE.test(v)}
                mono
                ariaLabel="URL источника"
              />
              {f.last_error ? (
                <div className="truncate text-[11px] text-danger">ошибка: {f.last_error}</div>
              ) : (
                f.last_ok_at && (
                  <div className="text-[11px] text-text-tertiary">
                    ок: {new Date(f.last_ok_at).toLocaleString("ru")}
                  </div>
                )
              )}
            </div>
            <Switch
              isSelected={f.enabled}
              onChange={(v) => patchFeed(f.id, { enabled: v })}
              aria-label="Включить источник"
            />
            <Button
              variant="ghost"
              size="icon"
              onClick={() => remove(f)}
              className="text-danger hover:bg-danger/10 hover:text-danger"
              title="Удалить"
            >
              <Trash2 size={14} />
            </Button>
          </div>
        ))}

        {!loading && feeds.length === 0 && (
          <div className="rounded-xl border border-dashed border-border-subtle py-16 text-center text-sm text-text-secondary">
            {query ? "По запросу ничего не найдено" : "Нет источников"}
          </div>
        )}
      </div>

      {feeds.length > 10 && (
        <div className="rounded-xl border border-border-subtle bg-bg-secondary px-4 py-2.5">
          <Pagination
            page={safePage}
            pageSize={pageSize}
            total={feeds.length}
            onPageChange={setPage}
            onPageSizeChange={(s) => {
              setPageSize(s);
              setPage(0);
            }}
            label="Источников на странице"
          />
        </div>
      )}
    </div>
  );
}

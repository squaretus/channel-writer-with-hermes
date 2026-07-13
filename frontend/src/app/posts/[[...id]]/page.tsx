"use client";

import { useCallback, useEffect, useState } from "react";
import { ExternalLink, RefreshCw, Trash2 } from "lucide-react";

import { api } from "@/lib/api";
import { confirmAction } from "@/lib/confirm";
import { toast } from "@/lib/toast";
import type { Post } from "@/lib/types";
import { cn } from "@/lib/utils";
import { useDialogRoute } from "@/lib/use-dialog-route";
import { Button } from "@/components/ui/button";
import { NotFoundDialog } from "@/components/NotFoundDialog";
import { PageHeader } from "@/components/PageHeader";
import { PostDialog } from "@/components/PostDialog";
import { PostSources } from "@/components/PostSources";

const TABS = [
  { key: "posted", label: "Опубликованные" },
  { key: "draft", label: "Черновики" },
] as const;

type TabKey = (typeof TABS)[number]["key"];

export default function PostsPage() {
  const [tab, setTab] = useState<TabKey>("posted");
  const [posts, setPosts] = useState<Post[]>([]);
  const [loading, setLoading] = useState(false);
  // прямой заход /posts/{id}: id, по которому поиск в другом табе уже сделан
  const [missChecked, setMissChecked] = useState<string | null>(null);

  // деталка ↔ URL /posts/{id}: объект деривируется из списка текущего таба
  const route = useDialogRoute("/posts");
  const selected = route.param ? (posts.find((p) => p.id === route.param) ?? null) : null;

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setPosts(await api.listPosts(tab));
    } catch (e) {
      toast.error(`Не удалось загрузить публикации: ${e}`);
    } finally {
      setLoading(false);
    }
  }, [tab]);

  useEffect(() => {
    load();
  }, [load]);

  // Прямой заход: пост может быть в другом табе — один поиск по всем статусам + переключение таба.
  useEffect(() => {
    const id = route.param;
    if (!id || loading || missChecked === id) return;
    if (posts.some((p) => p.id === id)) return;
    let cancelled = false;
    api
      .listPosts()
      .then((all) => {
        if (cancelled) return;
        const hit = all.find((p) => p.id === id);
        if (hit && (hit.status === "posted" || hit.status === "draft")) setTab(hit.status);
      })
      .catch(() => undefined)
      .finally(() => !cancelled && setMissChecked(id));
    return () => {
      cancelled = true;
    };
  }, [route.param, loading, posts, missChecked]);

  const notFound = Boolean(route.param) && !loading && !selected && missChecked === route.param;

  // Полное удаление: НЕ оптимистично (побочка в канале) — ждём ответ, показываем warnings.
  const removePost = useCallback(
    async (p: Post) => {
      const q =
        p.status === "posted"
          ? "Пост будет удалён из канала и из базы, новости вернутся в «Ожидает». Продолжить?"
          : "Удалить черновик?";
      if (!(await confirmAction({ title: "Удаление поста", message: q, confirmLabel: "Удалить", variant: "destructive" }))) return;
      try {
        const res = await api.deletePost(p.id);
        if (route.param === p.id) route.close(); // сначала URL, потом список
        setPosts((cur) => cur.filter((x) => x.id !== p.id));
        toast.success(p.status === "posted" ? "Пост удалён из канала и из базы" : "Черновик удалён");
        res.warnings.forEach((w) => toast.warning(w)); // отдельный тост на каждое событие
      } catch (e) {
        toast.error(`Удаление не удалось: ${e}`);
      }
    },
    [route],
  );

  // Правка текста: НЕ оптимистично — сервер сначала правит пост в канале.
  const savePost = useCallback(async (id: string, text: string) => {
    const upd = await api.updatePost(id, { text });
    setPosts((cur) => cur.map((p) => (p.id === id ? upd : p)));
    toast.success(upd.status === "posted" ? "Текст поста обновлён в канале" : "Черновик обновлён");
  }, []);

  return (
    <div className="space-y-5">
      <PageHeader
        title="Публикации"
        info="Черновики на одобрении и опубликованные посты. Клик по посту — полный текст, правка и источники."
      >
        <Button variant="outline" size="icon" onClick={load} aria-label="Обновить" title="Обновить">
          <RefreshCw size={15} className={loading ? "animate-spin" : ""} />
        </Button>
      </PageHeader>

      <div className="flex gap-1 border-b border-border-subtle">
        {TABS.map((t) => (
          <button
            key={t.key}
            onClick={() => setTab(t.key)}
            className={cn(
              "-mb-px border-b-2 px-3 py-2 text-sm transition-colors",
              tab === t.key
                ? "border-accent text-text-primary"
                : "border-transparent text-text-secondary hover:text-text-primary",
            )}
          >
            {t.label}
          </button>
        ))}
      </div>

      {posts.length === 0 && !loading ? (
        <div className="rounded-xl border border-dashed border-border-subtle py-16 text-center text-sm text-text-secondary">
          {tab === "draft" ? "Нет черновиков" : "Нет опубликованных постов"}
        </div>
      ) : (
        <div className="space-y-2">
          {posts.map((p) => (
            <div
              key={p.id}
              className="group rounded-xl border border-border-subtle bg-bg-secondary/40 px-4 py-3 transition-colors hover:border-input"
            >
              <div className="flex items-start gap-2">
                <button onClick={() => route.open(p.id)} className="block min-w-0 flex-1 text-left">
                  <p className="line-clamp-3 whitespace-pre-wrap break-words text-sm leading-relaxed text-text-primary">
                    {p.text}
                  </p>
                </button>
                <button
                  onClick={() => removePost(p)}
                  aria-label="Удалить"
                  title={p.status === "posted" ? "Удалить из канала и из базы" : "Удалить черновик"}
                  className="cursor-pointer rounded-md p-1.5 text-text-tertiary opacity-0 transition-all hover:bg-danger/10 hover:text-danger group-hover:opacity-100"
                >
                  <Trash2 size={14} />
                </button>
              </div>
              <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs">
                <PostSources sources={p.sources} />
                {p.channel_url && (
                  <a
                    href={p.channel_url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 text-text-secondary transition-colors hover:text-accent"
                  >
                    В канале
                    <ExternalLink size={12} />
                  </a>
                )}
                {p.has_media && <span className="text-text-tertiary">🖼</span>}
              </div>
            </div>
          ))}
        </div>
      )}

      <PostDialog
        post={selected}
        onClose={route.close}
        onDelete={(id) => {
          const p = posts.find((x) => x.id === id);
          if (p) removePost(p);
        }}
        onSave={savePost}
      />
      <NotFoundDialog
        open={notFound}
        onClose={route.close}
        text="Поста с таким id нет — возможно, он удалён или отклонён."
      />
    </div>
  );
}

"use client";

import { useCallback, useEffect, useState } from "react";
import { ExternalLink, RefreshCw, Trash2 } from "lucide-react";

import { api } from "@/lib/api";
import { confirmAction } from "@/lib/confirm";
import { toast } from "@/lib/toast";
import type { Post } from "@/lib/types";
import { useDialogRoute } from "@/lib/use-dialog-route";
import { Button } from "@/components/ui/button";
import { NotFoundDialog } from "@/components/NotFoundDialog";
import { PageHeader } from "@/components/PageHeader";
import { PostDialog } from "@/components/PostDialog";
import { PostSources } from "@/components/PostSources";

export default function PostsPage() {
  const [posts, setPosts] = useState<Post[]>([]);
  const [loading, setLoading] = useState(false);

  const [missChecked, setMissChecked] = useState<string | null>(null);

  const route = useDialogRoute("/posts");
  const selected = route.param ? (posts.find((p) => p.id === route.param) ?? null) : null;

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setPosts(await api.listPosts("posted"));
    } catch (e) {
      toast.error(`Не удалось загрузить публикации: ${e}`);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    const id = route.param;
    if (!id || loading || missChecked === id) return;
    if (posts.some((p) => p.id === id)) return;
    let cancelled = false;
    api
      .listPosts("posted")
      .catch(() => undefined)
      .finally(() => !cancelled && setMissChecked(id));
    return () => {
      cancelled = true;
    };
  }, [route.param, loading, posts, missChecked]);

  const notFound = Boolean(route.param) && !loading && !selected && missChecked === route.param;

  const removePost = useCallback(
    async (p: Post) => {
      const q = "Пост будет удалён из канала и из базы, новости вернутся в «Ожидает». Продолжить?";
      if (!(await confirmAction({ title: "Удаление поста", message: q, confirmLabel: "Удалить", variant: "destructive" }))) return;
      try {
        const res = await api.deletePost(p.id);
        if (route.param === p.id) route.close();
        setPosts((cur) => cur.filter((x) => x.id !== p.id));
        toast.success("Пост удалён из канала и из базы");
        res.warnings.forEach((w) => toast.warning(w));
      } catch (e) {
        toast.error(`Удаление не удалось: ${e}`);
      }
    },
    [route],
  );

  const savePost = useCallback(async (id: string, text: string) => {
    const upd = await api.updatePost(id, { text });
    setPosts((cur) => cur.map((p) => (p.id === id ? upd : p)));
    toast.success("Текст поста обновлён в канале");
  }, []);

  return (
    <div className="space-y-5">
      <PageHeader
        title="Публикации"
        info="Опубликованные посты. Клик по посту — полный текст, правка и источники."
      >
        <Button variant="outline" size="icon" onClick={load} aria-label="Обновить" title="Обновить">
          <RefreshCw size={15} className={loading ? "animate-spin" : ""} />
        </Button>
      </PageHeader>

      {posts.length === 0 && !loading ? (
        <div className="rounded-xl border border-dashed border-border-subtle py-16 text-center text-sm text-text-secondary">
          Нет опубликованных постов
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
                  title="Удалить из канала и из базы"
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
        text="Поста с таким id нет — возможно, он удалён."
      />
    </div>
  );
}

"use client";

import { useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { ExternalLink, Loader2, Pencil, Trash2, X } from "lucide-react";

import type { Post } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { PostSources } from "@/components/PostSources";

const STATUS: Record<string, { label: string; cls: string }> = {
  draft: { label: "Черновик", cls: "bg-amber-500/15 text-amber-400" },
  posted: { label: "Опубликован", cls: "bg-emerald-500/15 text-emerald-400" },
  rejected: { label: "Отклонён", cls: "bg-danger/10 text-danger" },
  deleted: { label: "Удалён", cls: "bg-bg-tertiary text-text-tertiary" },
  failed: { label: "Ошибка", cls: "bg-danger/10 text-danger" },
};

export function PostDialog({
  post,
  onClose,
  onDelete,
  onSave,
}: {
  post: Post | null;
  onClose: () => void;
  onDelete?: (id: string) => void;
  onSave?: (id: string, text: string) => Promise<void>;
}) {
  return (
    <Dialog.Root open={Boolean(post)} onOpenChange={(o) => !o && onClose()}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm" />
        <Dialog.Content className="fixed left-1/2 top-1/2 z-50 flex max-h-[85vh] w-[min(680px,calc(100vw-2rem))] -translate-x-1/2 -translate-y-1/2 flex-col overflow-hidden rounded-2xl border border-border-subtle bg-bg-secondary shadow-2xl shadow-black/50 outline-none">
          {/* key по id: смена поста сбрасывает режим редактирования и черновик текста */}
          {post && <Body key={post.id} post={post} onDelete={onDelete} onSave={onSave} />}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

function Body({
  post,
  onDelete,
  onSave,
}: {
  post: Post;
  onDelete?: (id: string) => void;
  onSave?: (id: string, text: string) => Promise<void>;
}) {
  const st = STATUS[post.status] ?? { label: post.status, cls: "bg-bg-tertiary text-text-tertiary" };
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(post.text);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);

  const editable = Boolean(onSave) && (post.status === "draft" || post.status === "posted");
  const dirty = draft.trim() !== post.text.trim();

  async function save() {
    if (!onSave || !dirty || !draft.trim()) return;
    setSaving(true);
    setSaveError(null);
    try {
      await onSave(post.id, draft.trim()); // dirty сравнивается по trim — шлём то же самое
      setEditing(false);
    } catch (e) {
      setSaveError(String(e)); // текст не теряем — остаёмся в режиме редактирования
    } finally {
      setSaving(false);
    }
  }

  return (
    <>
      <div className="flex items-start justify-between gap-3 border-b border-border-subtle px-5 py-4">
        <div className="flex min-w-0 items-center gap-2">
          <span className={`rounded-md px-1.5 py-0.5 text-[11px] font-medium ${st.cls}`}>{st.label}</span>
          <Dialog.Title className="sr-only">Пост</Dialog.Title>
          {post.sources[0]?.channel && (
            <span className="truncate text-xs text-text-tertiary">
              {post.sources.length > 1
                ? `${post.sources.length} источника(ов)`
                : `из «${post.sources[0].channel}»`}
            </span>
          )}
        </div>
        <Dialog.Close
          aria-label="Закрыть"
          className="shrink-0 cursor-pointer rounded-md p-1.5 text-text-tertiary transition-colors hover:bg-bg-tertiary hover:text-text-primary"
        >
          <X size={16} />
        </Dialog.Close>
      </div>

      <div className="flex-1 overflow-y-auto px-5 py-4">
        {editing ? (
          <textarea
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            rows={14}
            autoFocus
            className="w-full resize-y rounded-lg border border-input bg-bg-primary px-3 py-2.5 text-sm leading-relaxed text-text-primary outline-none focus:border-ring"
          />
        ) : (
          <p className="whitespace-pre-wrap break-words text-sm leading-relaxed text-text-primary">
            {post.text || "— без текста —"}
          </p>
        )}
        {!editing && (post.summary || post.topics.length > 0) && (
          <div className="mt-4 space-y-2 border-t border-border-subtle/60 pt-3">
            {post.summary && (
              <div>
                <div className="mb-0.5 text-[11px] uppercase tracking-wide text-text-tertiary">
                  Саммари (память агента)
                </div>
                <p className="text-xs leading-relaxed text-text-secondary">{post.summary}</p>
              </div>
            )}
            {post.topics.length > 0 && (
              <div className="flex flex-wrap gap-1.5">
                {post.topics.map((t) => (
                  <span key={t} className="rounded-md bg-muted px-1.5 py-0.5 text-[11px] text-text-secondary">
                    {t}
                  </span>
                ))}
              </div>
            )}
          </div>
        )}
        {saveError && (
          <div className="mt-3 rounded-lg border border-danger/40 bg-danger/10 px-3 py-2 text-xs text-danger">
            {saveError}
          </div>
        )}
      </div>

      {editing ? (
        <div className="flex items-center justify-between gap-3 border-t border-border-subtle px-5 py-3">
          <span className="text-[11px] text-text-tertiary">
            {post.status === "posted" ? "Сохранение изменит пост в канале" : "Правка текста черновика"}
          </span>
          <div className="flex items-center gap-2">
            <Button variant="ghost" size="sm" onClick={() => setEditing(false)} disabled={saving}>
              Отменить
            </Button>
            <Button size="sm" onClick={save} disabled={saving || !dirty || !draft.trim()} className="gap-1.5">
              {saving && <Loader2 size={13} className="animate-spin" />}
              Сохранить
            </Button>
          </div>
        </div>
      ) : (
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2 border-t border-border-subtle px-5 py-3">
          {onDelete && (
            <button
              onClick={() => onDelete(post.id)}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-md px-2 py-1 text-xs text-danger transition-colors hover:bg-danger/10"
            >
              <Trash2 size={13} />
              Удалить
            </button>
          )}
          {editable && (
            <button
              onClick={() => setEditing(true)}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-md px-2 py-1 text-xs text-text-secondary transition-colors hover:bg-bg-tertiary hover:text-text-primary"
              title={post.status === "posted" ? "Правка изменит пост в канале" : "Правка текста черновика"}
            >
              <Pencil size={13} />
              Редактировать
            </button>
          )}
          <span className="ml-auto inline-flex items-center gap-x-4 text-xs">
            <PostSources sources={post.sources} />
            {post.channel_url && (
              <a
                href={post.channel_url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1.5 text-text-secondary transition-colors hover:text-accent"
              >
                Открыть в канале
                <ExternalLink size={13} />
              </a>
            )}
          </span>
        </div>
      )}
    </>
  );
}

"use client";

import * as Dialog from "@radix-ui/react-dialog";
import DOMPurify from "dompurify";
import { ExternalLink, Play, Trash2 } from "lucide-react";

import { MessageStatus } from "@/components/StatusPill";
import { StatusSelect } from "@/components/StatusSelect";
import { Modal } from "@/components/ui/Modal";
import { formatDateTime } from "@/lib/format";
import type { Message } from "@/lib/types";

const SANITIZE = {
  ALLOWED_TAGS: [
    "b", "strong", "i", "em", "u", "s", "strike", "del", "a",
    "code", "pre", "br", "blockquote", "span", "tg-spoiler",
  ],
  ALLOWED_ATTR: ["href", "class"],
  ADD_TAGS: ["tg-spoiler"],
};

export function MessageDialog({
  message,
  onClose,
  onDelete,
  onChangeStatus,
}: {
  message: Message | null;
  onClose: () => void;
  onDelete?: (id: string) => void;
  onChangeStatus?: (id: string, status: string) => void;
}) {
  const html =
    message?.html && typeof window !== "undefined"
      ? DOMPurify.sanitize(message.html, SANITIZE)
      : "";

  return (
    <Modal
      open={Boolean(message)}
      onClose={onClose}
      width={680}
      title={
        message && (
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <Dialog.Title className="truncate font-medium text-text-primary">
                {message.channel_title}
              </Dialog.Title>
              {onChangeStatus ? (
                <StatusSelect status={message.status} onChange={(s) => onChangeStatus(message.id, s)} />
              ) : (
                <MessageStatus status={message.status} />
              )}
            </div>
            <div className="mt-0.5 font-mono text-[11px] text-text-tertiary">
              {message.channel_key} · {formatDateTime(message.received_at)}
            </div>
          </div>
        )
      }
      footer={
        message && (
          <div className="flex items-center justify-between gap-2">
            {onDelete ? (
              <button
                onClick={() => onDelete(message.id)}
                className="inline-flex cursor-pointer items-center gap-1.5 rounded-md px-2 py-1 text-xs text-danger transition-colors hover:bg-danger/10"
              >
                <Trash2 size={13} />
                Удалить
              </button>
            ) : (
              <span />
            )}
            <a
              href={message.url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 text-xs text-text-secondary transition-colors hover:text-accent"
            >
              Открыть в источнике
              <ExternalLink size={13} />
            </a>
          </div>
        )
      }
    >
      {message && (
        <div className="space-y-4 overflow-y-auto px-5 py-4">
          {message.media.length > 0 && (
            <div className="grid gap-2">
              {message.media.map((m, i) =>
                m.src ? (
                  <div key={i} className="relative overflow-hidden rounded-lg border border-border-subtle">
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img src={m.src} alt="" className="max-h-[60vh] w-full object-contain bg-bg" />
                    {m.type === "video" && (
                      <a
                        href={message.url}
                        target="_blank"
                        rel="noreferrer"
                        className="absolute inset-0 grid place-items-center bg-black/25 transition-colors hover:bg-black/40"
                      >
                        <span className="grid h-12 w-12 place-items-center rounded-full bg-black/60 text-white">
                          <Play size={20} fill="currentColor" />
                        </span>
                      </a>
                    )}
                  </div>
                ) : null,
              )}
            </div>
          )}

          {html ? (
            <div
              className="tg-content text-sm leading-relaxed text-text-primary"
              dangerouslySetInnerHTML={{ __html: html }}
            />
          ) : (
            <p className="whitespace-pre-wrap break-words text-sm leading-relaxed text-text-primary">
              {message.text || "— без текста —"}
            </p>
          )}
        </div>
      )}
    </Modal>
  );
}

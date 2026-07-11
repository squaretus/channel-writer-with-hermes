"use client";

import { useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { KeyRound, X } from "lucide-react";

import type { LlmProvider, ProviderCategory } from "@/lib/types";

/** «Импортировать из категории»: выбрать уже добавленного провайдера ДРУГОЙ вкладки — он клонируется
 * со всеми кредами в текущую (модель не переносится). Шелл — как ProviderDetailDialog. */
export function ImportFromCategoryDialog({
  open,
  targetCategory,
  candidates,
  onClose,
  onImport,
}: {
  open: boolean;
  targetCategory: ProviderCategory;
  candidates: LlmProvider[]; // провайдеры ДРУГОЙ категории
  onClose: () => void;
  onImport: (id: string) => void | Promise<void>;
}) {
  const [busy, setBusy] = useState<string | null>(null);
  const fromLabel = targetCategory === "embedding" ? "чата" : "эмбеддингов";

  async function pick(id: string) {
    setBusy(id);
    try {
      await onImport(id);
    } finally {
      setBusy(null);
    }
  }

  return (
    <Dialog.Root open={open} onOpenChange={(o) => !o && onClose()}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm" />
        <Dialog.Content className="fixed left-1/2 top-1/2 z-50 flex max-h-[80vh] w-[min(520px,calc(100vw-2rem))] -translate-x-1/2 -translate-y-1/2 flex-col overflow-hidden rounded-2xl border border-border-subtle bg-bg-secondary shadow-2xl shadow-black/50 outline-none">
          <div className="flex items-center justify-between gap-3 border-b border-border-subtle px-5 py-4">
            <Dialog.Title className="font-medium">Импортировать из {fromLabel}</Dialog.Title>
            <Dialog.Close
              aria-label="Закрыть"
              className="cursor-pointer rounded-md p-1.5 text-text-tertiary transition-colors hover:bg-bg-tertiary hover:text-text-primary"
            >
              <X size={16} />
            </Dialog.Close>
          </div>

          <div className="space-y-2 overflow-y-auto px-5 py-4">
            <p className="text-xs text-text-tertiary">
              Провайдер скопируется со всеми кредами. Модель не переносится — выберите
              {targetCategory === "embedding" ? " эмбеддинг" : " чат"}-модель после импорта, тогда
              провайдер можно будет включить.
            </p>
            {candidates.length === 0 ? (
              <div className="rounded-xl border border-dashed border-border-subtle py-10 text-center text-sm text-text-secondary">
                Нет провайдеров в другой категории
              </div>
            ) : (
              candidates.map((p) => (
                <button
                  key={p.id}
                  disabled={busy !== null}
                  onClick={() => pick(p.id)}
                  className="flex w-full cursor-pointer items-center gap-3 rounded-xl border border-border-subtle bg-bg-primary px-4 py-3 text-left transition-colors hover:border-input disabled:opacity-50"
                >
                  <div className="flex min-w-0 flex-1 flex-col gap-0.5">
                    <span className="truncate font-medium text-text-primary">{p.label}</span>
                    <span className="flex items-center gap-2 text-xs text-text-tertiary">
                      <span className="font-mono">{p.provider_type}</span>
                      {p.api_key_set && (
                        <span className="inline-flex items-center gap-1">
                          <KeyRound size={11} />
                          {p.api_key_head}…
                        </span>
                      )}
                    </span>
                  </div>
                  {busy === p.id && <span className="text-xs text-text-tertiary">импорт…</span>}
                </button>
              ))
            )}
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

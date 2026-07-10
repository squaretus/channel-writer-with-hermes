"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { SearchX } from "lucide-react";

import { Button } from "@/components/ui/button";

/** Заглушка деталки для прямого захода по URL на несуществующий объект (`/feed/{id}` и т.п.). */
export function NotFoundDialog({
  open,
  onClose,
  text,
}: {
  open: boolean;
  onClose: () => void;
  text: string;
}) {
  return (
    <Dialog.Root open={open} onOpenChange={(o) => !o && onClose()}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm" />
        <Dialog.Content className="fixed left-1/2 top-1/2 z-50 flex w-[min(420px,calc(100vw-2rem))] -translate-x-1/2 -translate-y-1/2 flex-col items-center gap-3 rounded-2xl border border-border-subtle bg-bg-secondary px-6 py-8 text-center shadow-2xl shadow-black/50 outline-none">
          <SearchX size={28} className="text-text-tertiary" />
          <Dialog.Title className="font-display text-base font-semibold text-text-primary">
            Объект не найден
          </Dialog.Title>
          <p className="text-sm text-text-secondary">{text}</p>
          <Button variant="outline" size="sm" onClick={onClose} className="mt-2">
            К списку
          </Button>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { X } from "lucide-react";

import { cn } from "@/lib/utils";

/** Крестик закрытия — Radix Dialog.Close с единым видом. Для диалогов с собственной «шапкой»
 * (статус-пилюли, inline-правка заголовка): вставляется в их разметку вместо копии Close-X. */
export function ModalClose() {
  return (
    <Dialog.Close
      aria-label="Закрыть"
      className="shrink-0 cursor-pointer rounded-md p-1.5 text-text-tertiary transition-colors hover:bg-bg-tertiary hover:text-text-primary"
    >
      <X size={16} />
    </Dialog.Close>
  );
}

/** Общий шелл модалки: Radix Dialog (Overlay + центрированный Content со скруглением и тенью).
 * `title` — левая часть шапки (может нести Dialog.Title, пилюли, подзаголовок); при наличии Modal
 * сам добавляет Close-X. Без `title` разметку шапки полностью задаёт `children` (тогда крестик —
 * через <ModalClose/>). `footer` рисуется в подвале с бордюром. `width` — max-ширина в px. */
export function Modal({
  open,
  onClose,
  title,
  footer,
  width = 640,
  className,
  children,
}: {
  open: boolean;
  onClose: () => void;
  title?: React.ReactNode;
  footer?: React.ReactNode;
  width?: number;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <Dialog.Root open={open} onOpenChange={(o) => !o && onClose()}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm" />
        <Dialog.Content
          style={{ ["--modal-w" as string]: `${width}px` }}
          className={cn(
            "fixed left-1/2 top-1/2 z-50 flex max-h-[85vh] w-[min(var(--modal-w),calc(100vw-2rem))] -translate-x-1/2 -translate-y-1/2 flex-col overflow-hidden rounded-2xl border border-border-subtle bg-bg-secondary shadow-2xl shadow-black/50 outline-none",
            className,
          )}
        >
          {title != null && (
            <div className="flex items-start justify-between gap-3 border-b border-border-subtle px-5 py-4">
              {title}
              <ModalClose />
            </div>
          )}
          {children}
          {footer != null && (
            <div className="border-t border-border-subtle px-5 py-3">{footer}</div>
          )}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

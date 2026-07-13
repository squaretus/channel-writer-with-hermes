"use client";

/**
 * Единая модалка подтверждения: вызывается ИМПЕРАТИВНО из любого места (как toast) —
 * `confirmAction({message})` (промис true/false) или `openConfirm({message, buttons})` с
 * произвольными кнопками (текст + действие/куда ведёт). Рендерит <ConfirmHost /> в корневом layout.
 * Модульный store без контекста/провайдеров — просто импортируй и зови.
 */
export type ConfirmButtonVariant = "default" | "secondary" | "outline" | "ghost" | "destructive";

export interface ConfirmButton {
  label: string; // текст кнопки
  variant?: ConfirmButtonVariant;
  onClick?: () => void | Promise<void>; // действие
  href?: string; // куда ведёт (навигация после действия)
}

export interface ConfirmState {
  title?: string;
  message: string;
  buttons: ConfirmButton[];
  onDismiss?: () => void; // закрыли без кнопки (overlay/Esc/крестик)
}

let current: ConfirmState | null = null;
const listeners = new Set<() => void>();

function emit() {
  listeners.forEach((l) => l());
}

export function subscribeConfirm(fn: () => void): () => void {
  listeners.add(fn);
  return () => {
    listeners.delete(fn);
  };
}

export function getConfirm(): ConfirmState | null {
  return current;
}

export function getServerConfirm(): ConfirmState | null {
  return null; // SSR-снапшот
}

/** Закрыть модалку. dismissed=true (закрыли БЕЗ кнопки) → зовём onDismiss. */
export function closeConfirm(dismissed = false) {
  if (!current) return; // уже закрыта (напр. onOpenChange после клика по кнопке) → no-op
  const st = current;
  current = null;
  emit();
  if (dismissed) st.onDismiss?.();
}

/** Открыть с произвольными кнопками ({label, variant, onClick, href}). */
export function openConfirm(state: ConfirmState) {
  current = state;
  emit();
}

/** Частый случай: «Отмена / Подтвердить» → промис true|false. */
export function confirmAction(opts: {
  title?: string;
  message: string;
  confirmLabel?: string;
  cancelLabel?: string;
  variant?: ConfirmButtonVariant; // тон кнопки подтверждения (destructive для удаления)
}): Promise<boolean> {
  return new Promise((resolve) => {
    openConfirm({
      title: opts.title,
      message: opts.message,
      onDismiss: () => resolve(false),
      buttons: [
        { label: opts.cancelLabel ?? "Отмена", variant: "outline", onClick: () => resolve(false) },
        { label: opts.confirmLabel ?? "Подтвердить", variant: opts.variant ?? "default", onClick: () => resolve(true) },
      ],
    });
  });
}

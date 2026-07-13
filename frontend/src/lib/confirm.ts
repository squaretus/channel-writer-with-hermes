"use client";

export type ConfirmButtonVariant = "default" | "secondary" | "outline" | "ghost" | "destructive";

export interface ConfirmButton {
  label: string; 
  variant?: ConfirmButtonVariant;
  onClick?: () => void | Promise<void>; 
  href?: string; 
}

export interface ConfirmState {
  title?: string;
  message: string;
  buttons: ConfirmButton[];
  onDismiss?: () => void; 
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
  return null; 
}

export function closeConfirm(dismissed = false) {
  if (!current) return; 
  const st = current;
  current = null;
  emit();
  if (dismissed) st.onDismiss?.();
}

export function openConfirm(state: ConfirmState) {
  current = state;
  emit();
}

export function confirmAction(opts: {
  title?: string;
  message: string;
  confirmLabel?: string;
  cancelLabel?: string;
  variant?: ConfirmButtonVariant; 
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

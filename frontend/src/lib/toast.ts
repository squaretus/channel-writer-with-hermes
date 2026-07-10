"use client";

/**
 * Единая система уведомлений: `toast.error/warning/success/info("...")` из любого места —
 * всплывашка в правом нижнем углу (рендерит <Toaster /> в корневом layout), по одной на событие.
 * Модульный store без контекста/провайдеров — просто импортируй и зови.
 */

export type ToastKind = "info" | "success" | "warning" | "error";

export interface ToastItem {
  id: number;
  kind: ToastKind;
  text: string;
}

// Автозакрытие: инфо/успех быстро; предупреждения/ошибки дольше — их надо успеть прочитать.
const DURATION: Record<ToastKind, number> = { info: 4000, success: 4000, warning: 8000, error: 8000 };

let items: ToastItem[] = [];
let seq = 0;
const listeners = new Set<() => void>();
const EMPTY: ToastItem[] = [];

function emit() {
  listeners.forEach((l) => l());
}

export function subscribeToasts(fn: () => void): () => void {
  listeners.add(fn);
  return () => {
    listeners.delete(fn);
  };
}

export function getToasts(): ToastItem[] {
  return items;
}

export function getServerToasts(): ToastItem[] {
  return EMPTY; // SSR-снапшот: на сервере тостов нет
}

export function dismissToast(id: number) {
  if (!items.some((t) => t.id === id)) return;
  items = items.filter((t) => t.id !== id);
  emit();
}

function push(kind: ToastKind, text: string) {
  const id = ++seq;
  items = [...items, { id, kind, text }];
  emit();
  setTimeout(() => dismissToast(id), DURATION[kind]);
}

export const toast = {
  info: (text: string) => push("info", text),
  success: (text: string) => push("success", text),
  warning: (text: string) => push("warning", text),
  error: (text: string) => push("error", text),
};

"use client";

import { useSyncExternalStore } from "react";
import { CircleAlert, CircleCheck, Info, TriangleAlert, X } from "lucide-react";

import { cn } from "@/lib/utils";
import {
  dismissToast,
  getServerToasts,
  getToasts,
  subscribeToasts,
  type ToastKind,
} from "@/lib/toast";

const STYLE: Record<ToastKind, { icon: typeof Info; border: string; icon_cls: string }> = {
  info: { icon: Info, border: "border-accent/40", icon_cls: "text-accent" },
  success: { icon: CircleCheck, border: "border-emerald-500/40", icon_cls: "text-emerald-400" },
  warning: { icon: TriangleAlert, border: "border-amber-500/40", icon_cls: "text-amber-400" },
  error: { icon: CircleAlert, border: "border-danger/50", icon_cls: "text-danger" },
};

/** Стек всплывающих уведомлений в правом нижнем углу (стиль reui alert). Монтируется один раз
 * в корневом layout; события публикуются через `toast.*` из lib/toast. aria-live=polite —
 * скринридер озвучивает, фокус не крадётся. */
export function Toaster() {
  const toasts = useSyncExternalStore(subscribeToasts, getToasts, getServerToasts);
  if (toasts.length === 0) return null;

  return (
    <div
      aria-live="polite"
      className="pointer-events-none fixed bottom-4 right-4 z-[100] flex w-[min(380px,calc(100vw-2rem))] flex-col gap-2"
    >
      {toasts.map((t) => {
        const s = STYLE[t.kind];
        const Icon = s.icon;
        return (
          <div
            key={t.id}
            role="status"
            className={cn(
              "tc-toast-in pointer-events-auto flex items-start gap-2.5 rounded-xl border bg-bg-secondary px-3.5 py-3 shadow-xl shadow-black/40",
              s.border,
            )}
          >
            <Icon size={16} className={cn("mt-0.5 shrink-0", s.icon_cls)} />
            <p className="min-w-0 flex-1 break-words text-sm leading-snug text-text-primary">
              {t.text}
            </p>
            <button
              onClick={() => dismissToast(t.id)}
              aria-label="Закрыть уведомление"
              className="shrink-0 cursor-pointer rounded-md p-1 text-text-tertiary transition-colors hover:bg-bg-tertiary hover:text-text-primary"
            >
              <X size={13} />
            </button>
          </div>
        );
      })}
    </div>
  );
}

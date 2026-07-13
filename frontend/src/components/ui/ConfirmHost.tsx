"use client";

import { useSyncExternalStore } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { useRouter } from "next/navigation";
import { X } from "lucide-react";

import {
  closeConfirm,
  getConfirm,
  getServerConfirm,
  subscribeConfirm,
  type ConfirmButton,
} from "@/lib/confirm";
import { Button } from "@/components/ui/button";

/** Единая модалка подтверждения. Монтируется ОДИН раз в корневом layout; открывается императивно
 * через `confirmAction()`/`openConfirm()` из lib/confirm (как toast). Кнопки — {текст, тон, действие,
 * куда ведёт}. Закрытие overlay/Esc/крестиком = dismiss (для confirmAction → false). */
export function ConfirmHost() {
  const state = useSyncExternalStore(subscribeConfirm, getConfirm, getServerConfirm);
  const router = useRouter();
  const open = Boolean(state);

  async function click(b: ConfirmButton) {
    await b.onClick?.();
    closeConfirm(false); // обработано кнопкой → не dismiss
    if (b.href) router.push(b.href);
  }

  return (
    <Dialog.Root open={open} onOpenChange={(o) => !o && closeConfirm(true)}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-[110] bg-black/60 backdrop-blur-sm" />
        <Dialog.Content className="fixed left-1/2 top-1/2 z-[110] w-[min(440px,calc(100vw-2rem))] -translate-x-1/2 -translate-y-1/2 rounded-2xl border border-border-subtle bg-bg-secondary p-5 shadow-2xl shadow-black/50 outline-none">
          {state && (
            <>
              <div className="mb-2 flex items-start justify-between gap-3">
                <Dialog.Title className="text-[15px] font-semibold text-text-primary">
                  {state.title ?? "Подтверждение"}
                </Dialog.Title>
                <Dialog.Close
                  aria-label="Закрыть"
                  className="-mr-1 -mt-1 shrink-0 cursor-pointer rounded-md p-1.5 text-text-tertiary transition-colors hover:bg-bg-tertiary hover:text-text-primary"
                >
                  <X size={16} />
                </Dialog.Close>
              </div>
              <Dialog.Description className="whitespace-pre-line text-sm leading-relaxed text-text-secondary">
                {state.message}
              </Dialog.Description>
              <div className="mt-5 flex flex-wrap justify-end gap-2">
                {state.buttons.map((b, i) => (
                  <Button key={i} variant={b.variant ?? "default"} size="sm" onClick={() => click(b)}>
                    {b.label}
                  </Button>
                ))}
              </div>
            </>
          )}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

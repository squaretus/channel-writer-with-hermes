"use client";

import * as PopoverPrimitive from "@radix-ui/react-popover";
import { Info } from "lucide-react";
import type { ReactNode } from "react";

/**
 * Единая шапка страницы: заголовок + (i)-попап с описанием слева, действия справа —
 * на одной линии с заголовком, одинаково на всех страницах. Описание скрыто за (i)
 * (progressive disclosure): шапка одной высоты везде и не переносит кнопки вниз,
 * как это делал длинный подзаголовок.
 */
export function PageHeader({
  title,
  info,
  children,
}: {
  title: string;
  /** Описание страницы для (i)-попапа; несколько абзацев — ReactNode. */
  info?: ReactNode;
  /** Действия страницы (кнопки/тумблеры) — правый верхний угол. */
  children?: ReactNode;
}) {
  return (
    <div className="flex items-center justify-between gap-3">
      <div className="flex min-w-0 items-center gap-1">
        <h1 className="truncate font-display text-xl font-semibold tracking-tight">{title}</h1>
        {info && <PageInfo>{info}</PageInfo>}
      </div>
      {children && <div className="flex shrink-0 items-center gap-2">{children}</div>}
    </div>
  );
}

function PageInfo({ children }: { children: ReactNode }) {
  return (
    <PopoverPrimitive.Root>
      <PopoverPrimitive.Trigger
        aria-label="О странице"
        title="О странице"
        className="cursor-pointer rounded-md p-1.5 text-text-tertiary outline-offset-2 transition-colors hover:bg-muted hover:text-text-secondary focus-visible:outline focus-visible:outline-2 focus-visible:outline-ring/70 data-[state=open]:bg-muted data-[state=open]:text-text-secondary"
      >
        <Info size={15} />
      </PopoverPrimitive.Trigger>
      <PopoverPrimitive.Portal>
        <PopoverPrimitive.Content
          side="bottom"
          align="start"
          sideOffset={6}
          collisionPadding={12}
          className="z-50 max-w-sm rounded-lg border border-border bg-popover px-3.5 py-3 text-[13px] leading-relaxed text-text-secondary shadow-lg shadow-black/5 data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0 data-[state=closed]:zoom-out-95 data-[state=open]:zoom-in-95 data-[side=bottom]:slide-in-from-top-2 data-[side=top]:slide-in-from-bottom-2"
        >
          {children}
        </PopoverPrimitive.Content>
      </PopoverPrimitive.Portal>
    </PopoverPrimitive.Root>
  );
}

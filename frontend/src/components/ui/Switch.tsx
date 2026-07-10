"use client";

import { Switch as AriaSwitch, type SwitchProps } from "react-aria-components";

import { cn } from "@/lib/utils";

/**
 * Доступный свитч на react-aria-components (как jolly-ui / 21st.dev),
 * стилизован под тему проекта. Состояние — через data-атрибуты react-aria.
 */
export function Switch({ className, ...props }: SwitchProps) {
  return (
    <AriaSwitch
      className={cn("group inline-flex cursor-pointer items-center outline-none", className)}
      {...props}
    >
      <span
        className={cn(
          "relative flex h-5 w-9 shrink-0 items-center rounded-full border transition-colors duration-200",
          "border-border-subtle bg-bg-tertiary",
          "group-data-[selected]:border-accent group-data-[selected]:bg-accent",
          "group-data-[focus-visible]:ring-2 group-data-[focus-visible]:ring-accent/40 group-data-[focus-visible]:ring-offset-2 group-data-[focus-visible]:ring-offset-bg",
          "group-data-[disabled]:opacity-50",
        )}
      >
        <span
          className={cn(
            "block h-4 w-4 rounded-full bg-white shadow-sm transition-transform duration-200 ease-out",
            "translate-x-0.5 group-data-[selected]:translate-x-[18px]",
          )}
        />
      </span>
    </AriaSwitch>
  );
}

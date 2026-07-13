"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { CalendarClock, ChartColumn, Cpu, Database, Megaphone, MessagesSquare, Newspaper, Rss, ScrollText, Send, Users, Wrench } from "lucide-react";

import { cn } from "@/lib/utils";

const NAV = [
  { href: "/feed", label: "Лайв-лента", icon: Newspaper },
  { href: "/accounts", label: "Аккаунты", icon: Users },
  { href: "/sources", label: "Источники", icon: Rss },
  { href: "/posts", label: "Публикации", icon: Megaphone },
  { href: "/model", label: "Провайдеры", icon: Cpu },
  { href: "/usage", label: "Использование", icon: ChartColumn },
  { href: "/indexing", label: "Индексация", icon: Database },
  { href: "/chat", label: "Админ-чат", icon: MessagesSquare },
  { href: "/cron", label: "Расписание", icon: CalendarClock },
  { href: "/soul", label: "Персона", icon: ScrollText },
  { href: "/tools", label: "Инструменты", icon: Wrench },
];

export function Sidebar() {
  const path = usePathname();
  return (
    <aside className="hidden sm:flex w-60 shrink-0 flex-col border-r border-border-subtle bg-bg-secondary/40">
      <div className="flex h-14 items-center gap-2 border-b border-border-subtle px-5">
        <span className="grid h-7 w-7 place-items-center rounded-lg bg-accent/15 text-accent">
          <Send size={15} strokeWidth={2} />
        </span>
        <span className="font-display text-[15px] font-semibold tracking-tight text-text-primary">
          telegram<span className="text-text-tertiary">·</span>channel
        </span>
      </div>

      <nav className="flex flex-col gap-1 p-3">
        {NAV.map(({ href, label, icon: Icon }) => {
          const active = path.startsWith(href);
          return (
            <Link
              key={href}
              href={href}
              className={cn(
                "group flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm transition-colors",
                active
                  ? "bg-bg-tertiary text-text-primary"
                  : "text-text-secondary hover:bg-bg-tertiary/50 hover:text-text-primary",
              )}
            >
              <Icon
                size={16}
                className={active ? "text-accent" : "text-text-tertiary group-hover:text-text-secondary"}
              />
              {label}
              {active && <span className="ml-auto h-1.5 w-1.5 rounded-full bg-accent" />}
            </Link>
          );
        })}
      </nav>
    </aside>
  );
}

"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Blocks, CalendarClock, ChartColumn, Cpu, Database, ListChecks, Megaphone, MessagesSquare, Newspaper, Rss, ScrollText, ShieldCheck, Users, Wrench } from "lucide-react";

import { cn } from "@/lib/utils";

const NAV_GROUPS = [
  {
    title: "Контент",
    items: [
      { href: "/feed", label: "Лайв-лента", icon: Newspaper },
      { href: "/posts", label: "Публикации", icon: Megaphone },
    ],
  },
  {
    title: "Сбор",
    items: [
      { href: "/accounts", label: "Аккаунты", icon: Users },
      { href: "/sources", label: "Источники", icon: Rss },
    ],
  },
  {
    title: "Агент",
    items: [
      { href: "/chat", label: "Чаты с агентами", icon: MessagesSquare },
      { href: "/cron", label: "Расписание", icon: CalendarClock },
      { href: "/runs", label: "Прогоны редактора", icon: ListChecks },
      { href: "/approvals", label: "Подтверждения", icon: ShieldCheck },
      { href: "/soul", label: "Персона", icon: ScrollText },
      { href: "/skills", label: "Навыки", icon: Blocks },
      { href: "/tools", label: "Инструменты", icon: Wrench },
    ],
  },
  {
    title: "Система",
    items: [
      { href: "/model", label: "Провайдеры", icon: Cpu },
      { href: "/usage", label: "Использование", icon: ChartColumn },
      { href: "/indexing", label: "Индексация", icon: Database },
    ],
  },
];

export function Sidebar() {
  const path = usePathname();
  return (
    <aside className="hidden sm:flex w-60 shrink-0 flex-col border-r border-border-subtle bg-bg-secondary/40">
      <nav className="flex flex-col gap-0.5 p-3">
        {NAV_GROUPS.map((group, i) => (
          <div
            key={group.title}
            className={cn(
              "flex flex-col gap-0.5",
              i !== 0 && "mt-3 border-t border-border-subtle pt-3",
            )}
          >
            <div className="px-3 pb-1.5 text-[11px] font-semibold uppercase tracking-[0.12em] text-text-secondary">
              {group.title}
            </div>
            {group.items.map(({ href, label, icon: Icon }) => {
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
          </div>
        ))}
      </nav>
    </aside>
  );
}

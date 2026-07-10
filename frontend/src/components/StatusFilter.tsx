"use client";

import { ChevronDown, ListFilter } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuCheckboxItem,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { messageStatusColor } from "@/components/StatusPill";

const OPTIONS: { value: string; label: string }[] = [
  { value: "pending", label: "Ожидают" },
  { value: "posted", label: "Использовано в публикации" },
  { value: "rejected", label: "Отклонено" },
  { value: "archived", label: "Архив" },
];

export function StatusFilter({
  value,
  onChange,
}: {
  value: string[];
  onChange: (v: string[]) => void;
}) {
  const toggle = (status: string, on: boolean) =>
    onChange(on ? [...value, status] : value.filter((s) => s !== status));

  const label = value.length === 0 ? "Все статусы" : `Статусы · ${value.length}`;

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="outline" size="sm" className="gap-1.5">
          <ListFilter size={14} className="opacity-70" />
          {label}
          <ChevronDown size={14} className="opacity-60" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="min-w-52">
        <DropdownMenuLabel>Фильтр по статусу</DropdownMenuLabel>
        {OPTIONS.map((o) => (
          <DropdownMenuCheckboxItem
            key={o.value}
            checked={value.includes(o.value)}
            onCheckedChange={(c) => toggle(o.value, Boolean(c))}
            onSelect={(e) => e.preventDefault()}
          >
            <span className="flex items-center gap-2">
              <span
                className="h-2 w-2 shrink-0 rounded-full"
                style={{ backgroundColor: messageStatusColor(o.value) }}
              />
              {o.label}
            </span>
          </DropdownMenuCheckboxItem>
        ))}
        {value.length > 0 && (
          <>
            <DropdownMenuSeparator />
            <DropdownMenuItem
              onSelect={(e) => {
                e.preventDefault();
                onChange([]);
              }}
              className="justify-center text-xs text-text-tertiary"
            >
              Сбросить
            </DropdownMenuItem>
          </>
        )}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

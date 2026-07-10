"use client";

import Link from "next/link";
import { ChevronDown, ExternalLink, Link2, Newspaper } from "lucide-react";

import type { PostSource } from "@/lib/types";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";

function hostname(url: string | null): string {
  try {
    return url ? new URL(url).hostname.replace(/^www\./, "") : "";
  } catch {
    return "";
  }
}

/** Источники поста (has_many): 0 — «неизвестен», 1 — прямая ссылка, >1 — dropdown «Источники · N».
 * Элемент без url ведёт на деталку новости в ленте (/feed/{id}). */
export function PostSources({ sources }: { sources: PostSource[] }) {
  if (sources.length === 0) {
    return <span className="text-text-tertiary/70">источник неизвестен</span>;
  }

  if (sources.length === 1) {
    const s = sources[0];
    if (!s.url) {
      return (
        <Link
          href={`/feed/${s.message_id}`}
          className="inline-flex items-center gap-1 text-text-secondary transition-colors hover:text-accent"
        >
          <Newspaper size={12} />
          {s.channel || "Источник в ленте"}
        </Link>
      );
    }
    return (
      <a
        href={s.url}
        target="_blank"
        rel="noreferrer"
        className="inline-flex items-center gap-1 text-text-secondary transition-colors hover:text-accent"
      >
        <Link2 size={12} />
        {s.channel || "Источник"}
      </a>
    );
  }

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <button
          onClick={(e) => e.stopPropagation()}
          className="inline-flex cursor-pointer items-center gap-1 text-text-secondary transition-colors hover:text-accent"
        >
          <Link2 size={12} />
          Источники · {sources.length}
          <ChevronDown size={12} className="opacity-60" />
        </button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start" className="min-w-56" onClick={(e) => e.stopPropagation()}>
        {sources.map((s) => (
          <DropdownMenuItem key={s.message_id} asChild>
            {s.url ? (
              <a href={s.url} target="_blank" rel="noreferrer" className="flex items-center gap-2">
                <span className="min-w-0 flex-1">
                  <span className="block truncate">{s.channel || hostname(s.url) || "Источник"}</span>
                  {s.channel && hostname(s.url) && (
                    <span className="block truncate font-mono text-[10px] text-text-tertiary">
                      {hostname(s.url)}
                    </span>
                  )}
                </span>
                <ExternalLink size={12} className="shrink-0 text-text-tertiary" />
              </a>
            ) : (
              <Link href={`/feed/${s.message_id}`} className="flex items-center gap-2">
                <span className="min-w-0 flex-1 truncate">{s.channel || "Новость в ленте"}</span>
                <Newspaper size={12} className="shrink-0 text-text-tertiary" />
              </Link>
            )}
          </DropdownMenuItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

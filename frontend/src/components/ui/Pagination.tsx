"use client";

import { ChevronLeft, ChevronRight, ChevronsLeft, ChevronsRight } from "lucide-react";

import { Button } from "@/components/ui/button";

// Клиентский пагинатор в стиле OriginUI: контролируемый (page/pageSize снаружи).
export function Pagination({
  page,
  pageSize,
  total,
  onPageChange,
  onPageSizeChange,
  pageSizeOptions = [10, 25, 50, 100],
  label = "Строк на странице",
}: {
  page: number;
  pageSize: number;
  total: number;
  onPageChange: (p: number) => void;
  onPageSizeChange: (s: number) => void;
  pageSizeOptions?: number[];
  label?: string;
}) {
  const pageCount = Math.max(1, Math.ceil(total / pageSize));
  const from = total === 0 ? 0 : page * pageSize + 1;
  const to = Math.min(total, (page + 1) * pageSize);
  const atStart = page <= 0;
  const atEnd = page >= pageCount - 1;

  return (
    <div className="flex flex-wrap items-center justify-between gap-3 text-xs text-text-tertiary">
      <div className="flex items-center gap-2">
        <span>{label}</span>
        <select
          value={pageSize}
          onChange={(e) => onPageSizeChange(Number(e.target.value))}
          aria-label={label}
          className="h-8 cursor-pointer rounded-md border border-border-subtle bg-bg-secondary px-2 text-xs text-text-primary outline-none focus:border-accent/50"
        >
          {pageSizeOptions.map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </select>
      </div>

      <div className="flex items-center gap-3">
        <span className="tabular-nums">
          {from}–{to} из {total}
        </span>
        <div className="flex items-center gap-1">
          <Button
            variant="outline"
            size="icon"
            className="h-8 w-8"
            disabled={atStart}
            onClick={() => onPageChange(0)}
            aria-label="Первая страница"
          >
            <ChevronsLeft size={15} />
          </Button>
          <Button
            variant="outline"
            size="icon"
            className="h-8 w-8"
            disabled={atStart}
            onClick={() => onPageChange(page - 1)}
            aria-label="Предыдущая страница"
          >
            <ChevronLeft size={15} />
          </Button>
          <Button
            variant="outline"
            size="icon"
            className="h-8 w-8"
            disabled={atEnd}
            onClick={() => onPageChange(page + 1)}
            aria-label="Следующая страница"
          >
            <ChevronRight size={15} />
          </Button>
          <Button
            variant="outline"
            size="icon"
            className="h-8 w-8"
            disabled={atEnd}
            onClick={() => onPageChange(pageCount - 1)}
            aria-label="Последняя страница"
          >
            <ChevronsRight size={15} />
          </Button>
        </div>
      </div>
    </div>
  );
}

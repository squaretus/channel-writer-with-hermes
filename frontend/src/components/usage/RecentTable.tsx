import { FileText } from "lucide-react";

import { formatDateTime, NUM } from "@/lib/format";
import { cn } from "@/lib/utils";
import { PAGINATION_THRESHOLD, usePagedSlice } from "@/lib/use-paged-slice";
import type { UsageRecentItem } from "@/lib/types";
import { Pagination } from "@/components/ui/Pagination";
import { SOURCE_LABEL } from "@/components/usage/labels";

/** Таблица последних запросов (табличный фолбэк данных чартов); пагинация клиентская — срез уже
 * загруженных строк (бэк отдаёт recent_limit=200). Клик по строке → деталка (тела). */
export function RecentTable({
  rows,
  withService,
  page,
  pageSize,
  onPageChange,
  onPageSizeChange,
  onOpen,
}: {
  rows: UsageRecentItem[];
  withService: boolean;
  page: number;
  pageSize: number;
  onPageChange: (p: number) => void;
  onPageSizeChange: (s: number) => void;
  onOpen: (id: string) => void;
}) {
  const { pageRows } = usePagedSlice(rows, pageSize, page);
  return (
    <div className="overflow-hidden rounded-xl border border-border-subtle bg-bg-secondary">
      <div className="flex items-baseline justify-between px-4 pt-3.5">
        <h2 className="font-display text-sm font-semibold text-text-primary">Последние запросы</h2>
        <span className="text-xs text-text-tertiary">клик — детали · до 200 за период</span>
      </div>
      <div className="mt-2 overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="border-b border-border-subtle bg-bg-tertiary/30 text-text-tertiary">
            <tr className="text-[11px] uppercase tracking-wider">
              <th className="py-2 pl-4 pr-3 text-left font-medium">Когда</th>
              <th className="px-3 py-2 text-left font-medium">Провайдер</th>
              <th className="px-3 py-2 text-left font-medium">Модель</th>
              {withService && <th className="px-3 py-2 text-left font-medium">Тип</th>}
              <th className="px-3 py-2 text-right font-medium">↑ вход</th>
              <th className="px-3 py-2 text-right font-medium">↓ выход</th>
              <th className="px-3 py-2 text-right font-medium">Время</th>
              <th className="px-4 py-2 text-right font-medium">Статус</th>
            </tr>
          </thead>
          <tbody>
            {pageRows.map((r) => {
              const failed = r.status_code !== 200 || Boolean(r.error_detail);
              return (
                <tr
                  key={r.id}
                  onClick={() => onOpen(r.id)}
                  className={cn(
                    "cursor-pointer border-t border-border-subtle/60 transition-colors hover:bg-bg-tertiary/40",
                    failed && "bg-danger/5",
                  )}
                >
                  <td className="whitespace-nowrap py-2 pl-4 pr-3 align-top font-mono text-xs text-text-tertiary">
                    {formatDateTime(r.created_at)}
                  </td>
                  <td className="px-3 py-2 align-top whitespace-nowrap text-text-primary">
                    <span className="inline-flex items-center gap-1.5">
                      {r.provider_label}
                      {r.has_bodies && (
                        <FileText size={12} className="text-text-tertiary" aria-label="есть тела запроса/ответа" />
                      )}
                    </span>
                  </td>
                  <td className="max-w-72 px-3 py-2 align-top">
                    <div className="truncate font-mono text-xs text-text-secondary">{r.model}</div>
                    {r.error_detail && (
                      /* текст ошибки — прямо в строке (механизм видимости ошибок Hermes) */
                      <div className="mt-1 max-w-72 text-xs leading-snug break-words text-danger">
                        {r.error_detail}
                      </div>
                    )}
                  </td>
                  {withService && (
                    <td className="px-3 py-2 align-top text-xs text-text-tertiary">
                      {SOURCE_LABEL[r.source] ?? r.source}
                    </td>
                  )}
                  <td className="px-3 py-2 text-right align-top tabular-nums text-text-secondary">
                    {r.prompt_tokens === null ? "—" : NUM.format(r.prompt_tokens)}
                  </td>
                  <td className="px-3 py-2 text-right align-top tabular-nums text-text-secondary">
                    {r.completion_tokens === null ? "—" : NUM.format(r.completion_tokens)}
                  </td>
                  <td className="px-3 py-2 text-right align-top tabular-nums text-xs text-text-tertiary">
                    {r.latency_ms === null ? "—" : `${NUM.format(r.latency_ms)} мс`}
                  </td>
                  <td className="px-4 py-2 text-right align-top">
                    <span
                      className={
                        failed ? "text-xs font-medium text-danger" : "text-xs text-[color:var(--color-st-posted)]"
                      }
                    >
                      {r.status_code === 0 ? "сеть" : r.status_code}
                      {r.status_code === 200 && r.error_detail ? " ⚠" : ""}
                    </span>
                  </td>
                </tr>
              );
            })}
            {rows.length === 0 && (
              <tr>
                <td colSpan={withService ? 8 : 7} className="px-4 py-10 text-center text-xs text-text-tertiary">
                  За период запросов не было
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      {/* по правилу проекта пагинатор показывается, когда строк больше минимальной страницы */}
      {rows.length > PAGINATION_THRESHOLD && (
        <div className="border-t border-border-subtle px-4 py-3">
          <Pagination
            page={page}
            pageSize={pageSize}
            total={rows.length}
            onPageChange={onPageChange}
            onPageSizeChange={onPageSizeChange}
            pageSizeOptions={[10, 25, 50]}
            label="Запросов на странице"
          />
        </div>
      )}
    </div>
  );
}

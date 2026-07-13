import { useMemo } from "react";

export const PAGINATION_THRESHOLD = 10;

export function usePagedSlice<T>(items: T[], pageSize: number, page: number) {
  return useMemo(() => {
    const pageCount = Math.max(1, Math.ceil(items.length / pageSize));
    const safePage = Math.min(page, pageCount - 1);
    const pageRows = items.slice(safePage * pageSize, safePage * pageSize + pageSize);
    return { pageRows, pageCount, safePage };
  }, [items, pageSize, page]);
}

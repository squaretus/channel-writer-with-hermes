import { useMemo } from "react";

// Порог показа пагинатора по умолчанию: элементов больше минимальной страницы (правило проекта).
export const PAGINATION_THRESHOLD = 10;

/** Клиентская пагинация поверх уже загруженного массива: считает число страниц, зажимает page в
 * допустимый диапазон и режет окно. Ленты в проекте фильтрует сервер — здесь только срез. */
export function usePagedSlice<T>(items: T[], pageSize: number, page: number) {
  return useMemo(() => {
    const pageCount = Math.max(1, Math.ceil(items.length / pageSize));
    const safePage = Math.min(page, pageCount - 1);
    const pageRows = items.slice(safePage * pageSize, safePage * pageSize + pageSize);
    return { pageRows, pageCount, safePage };
  }, [items, pageSize, page]);
}

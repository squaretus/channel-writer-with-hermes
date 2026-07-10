// Сериализация значения фильтра дат в query-параметр period (пресет | JSON-диапазон).
export function periodParam(selection: string | [string, string] | null): string | null {
  if (!selection) return null;
  return Array.isArray(selection) ? JSON.stringify(selection) : selection;
}

// UUIDv7 канонические строки сортируются как значения → max = «самый новый» id.
export function maxId(ids: string[]): string | null {
  if (ids.length === 0) return null;
  return ids.reduce((a, b) => (b > a ? b : a), ids[0]);
}

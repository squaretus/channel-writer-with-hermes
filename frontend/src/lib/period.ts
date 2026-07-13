
export function periodParam(selection: string | [string, string] | null): string | null {
  if (!selection) return null;
  return Array.isArray(selection) ? JSON.stringify(selection) : selection;
}

export function maxId(ids: string[]): string | null {
  if (ids.length === 0) return null;
  return ids.reduce((a, b) => (b > a ? b : a), ids[0]);
}

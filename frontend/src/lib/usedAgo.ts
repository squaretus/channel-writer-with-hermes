import { DISPLAY_TZ } from "./format";

// Относительное «использован N назад» для витрины тулов. null → «не использовался».
export function usedAgo(iso: string | null): string {
  if (!iso) return "не использовался";
  const sec = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
  if (sec < 60) return "только что";
  const min = sec / 60;
  if (min < 60) return `${Math.floor(min)} мин назад`;
  const hr = min / 60;
  if (hr < 24) return `${Math.floor(hr)} ч назад`;
  const day = hr / 24;
  if (day < 30) return `${Math.floor(day)} дн назад`;
  return `${Math.floor(day / 30)} мес назад`;
}

// Точная дата/время для диалога. null → «ещё не вызывался».
export function usedExact(iso: string | null): string {
  if (!iso) return "ещё не вызывался";
  return new Date(iso).toLocaleString("ru-RU", {
    timeZone: DISPLAY_TZ,
    day: "2-digit",
    month: "long",
    hour: "2-digit",
    minute: "2-digit",
  });
}

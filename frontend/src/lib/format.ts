// Единая таймзона отображения дат (не таймзона браузера — иначе время «плывёт» между устройствами).
export const DISPLAY_TZ = "Europe/Moscow";

const LOCALE = "ru-RU";

// Форматтеры чисел (ru-RU): обычный и компактный (1.2K).
export const NUM = new Intl.NumberFormat(LOCALE);
export const NUM_COMPACT = new Intl.NumberFormat(LOCALE, {
  notation: "compact",
  maximumFractionDigits: 1,
});

// Все форматтеры дат ОБЯЗАТЕЛЬНО через DISPLAY_TZ — иначе время зависит от устройства.

// Дата+время: «02 нояб., 14:30».
export function formatDateTime(iso: string): string {
  return new Date(iso).toLocaleString(LOCALE, {
    timeZone: DISPLAY_TZ,
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
}

// Дата+время с секундами: «02 нояб., 14:30:05».
export function formatDateTimeSec(iso: string): string {
  return new Date(iso).toLocaleString(LOCALE, {
    timeZone: DISPLAY_TZ,
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

// Только время: «14:30».
export function formatTime(iso: string): string {
  return new Date(iso).toLocaleTimeString(LOCALE, {
    timeZone: DISPLAY_TZ,
    hour: "2-digit",
    minute: "2-digit",
  });
}

// День целиком (разделитель дней в чате): «02 ноября 2026 г.».
export function formatDay(iso: string): string {
  return new Date(iso).toLocaleDateString(LOCALE, {
    timeZone: DISPLAY_TZ,
    day: "2-digit",
    month: "long",
    year: "numeric",
  });
}

// Подпись бакета графика: по часам → дата+время, по дням → дата.
export function formatBucket(iso: string, bucket: "hour" | "day"): string {
  return bucket === "hour"
    ? formatDateTime(iso)
    : new Date(iso).toLocaleString(LOCALE, { timeZone: DISPLAY_TZ, day: "2-digit", month: "short" });
}

// Длительность: «850 мс» / «2.3 с».
export function formatDuration(ms: number): string {
  return ms < 1000 ? `${Math.round(ms)} мс` : `${(ms / 1000).toFixed(1)} с`;
}

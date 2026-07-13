
export const DISPLAY_TZ = "Europe/Moscow";

const LOCALE = "ru-RU";

export const NUM = new Intl.NumberFormat(LOCALE);
export const NUM_COMPACT = new Intl.NumberFormat(LOCALE, {
  notation: "compact",
  maximumFractionDigits: 1,
});

export function formatDateTime(iso: string): string {
  return new Date(iso).toLocaleString(LOCALE, {
    timeZone: DISPLAY_TZ,
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
}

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

export function formatTime(iso: string): string {
  return new Date(iso).toLocaleTimeString(LOCALE, {
    timeZone: DISPLAY_TZ,
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function formatDay(iso: string): string {
  return new Date(iso).toLocaleDateString(LOCALE, {
    timeZone: DISPLAY_TZ,
    day: "2-digit",
    month: "long",
    year: "numeric",
  });
}

export function formatBucket(iso: string, bucket: "hour" | "day"): string {
  return bucket === "hour"
    ? formatDateTime(iso)
    : new Date(iso).toLocaleString(LOCALE, { timeZone: DISPLAY_TZ, day: "2-digit", month: "short" });
}

export function formatDuration(ms: number): string {
  return ms < 1000 ? `${Math.round(ms)} мс` : `${(ms / 1000).toFixed(1)} с`;
}

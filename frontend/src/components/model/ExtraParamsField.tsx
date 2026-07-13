"use client";

// Зеркало серверной PROTECTED_BODY_KEYS (services/provider_types.py) — быстрая подсветка на фронте,
// бэк валидирует ещё раз (защита в глубину).
const PROTECTED_BODY_KEYS = ["model", "messages", "stream", "tools", "tool_choice", "stream_options"];

/** Разбор текста доп-параметров: пусто → {}, невалидный JSON / не объект / служебные ключи → error. */
export function parseExtraParams(
  text: string,
): { value: Record<string, unknown> } | { error: string } {
  const t = text.trim();
  if (!t) return { value: {} };
  let parsed: unknown;
  try {
    parsed = JSON.parse(t);
  } catch {
    return { error: "невалидный JSON" };
  }
  if (typeof parsed !== "object" || parsed === null || Array.isArray(parsed)) {
    return { error: "нужен JSON-объект: {\"temperature\": 0.6, …}" };
  }
  const bad = Object.keys(parsed).filter((k) => PROTECTED_BODY_KEYS.includes(k));
  if (bad.length) return { error: `служебные ключи нельзя переопределять: ${bad.join(", ")}` };
  return { value: parsed as Record<string, unknown> };
}

/** JSON-textarea доп-параметров тела запроса (только OpenAI-совместимый тип).
 * Контролируется текстом; валидность родитель берёт из parseExtraParams(text). */
export function ExtraParamsField({
  text,
  onText,
  onBlur,
}: {
  text: string;
  onText: (v: string) => void;
  onBlur?: () => void; // inline-сохранение по потере фокуса
}) {
  const res = parseExtraParams(text);
  const error = "error" in res ? res.error : null;
  return (
    <div className="flex flex-col gap-1">
      <textarea
        value={text}
        onChange={(e) => onText(e.target.value)}
        onBlur={onBlur}
        rows={3}
        spellCheck={false}
        placeholder='{"temperature": 0.6, "top_p": 0.9}'
        aria-label="Доп-параметры запроса (JSON)"
        aria-invalid={Boolean(error)}
        className={`w-full resize-y rounded-lg border bg-bg-primary px-2.5 py-1.5 font-mono text-xs text-text-primary outline-none focus:border-ring ${
          error ? "border-danger" : "border-input"
        }`}
      />
      {error ? (
        <span className="text-[11px] text-danger">{error}</span>
      ) : (
        <span className="text-[11px] text-text-tertiary">
          JSON-объект, мерджится в каждый запрос (model/messages/stream/tools менять нельзя)
        </span>
      )}
    </div>
  );
}

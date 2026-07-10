"use client";

import { useEffect, useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { AlertCircle, X } from "lucide-react";

import { api } from "@/lib/api";
import { DISPLAY_TZ } from "@/lib/format";
import { toast } from "@/lib/toast";
import type { UsageDetail } from "@/lib/types";
import { CodeBlock } from "@/components/ui/CodeBlock";

const NUM = new Intl.NumberFormat("ru-RU");
const SOURCE_LABEL: Record<string, string> = { proxy: "агент", test: "тест", probe: "проба" };

function fmt(iso: string): string {
  return new Date(iso).toLocaleString("ru-RU", {
    timeZone: DISPLAY_TZ, day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit", second: "2-digit",
  });
}

// pretty-print JSON, если тело парсится; иначе — как есть (текст ошибки провайдера).
function pretty(body: string): string {
  if (!body) return "";
  try {
    return JSON.stringify(JSON.parse(body), null, 2);
  } catch {
    return body;
  }
}

/** Деталка запроса: грузится по id при открытии. `id` в URL → строку в списке может быть не видно
 *  (другая страница пагинации), поэтому фетчим полную запись, а не берём из списка. */
export function UsageDetailDialog({ id, onClose }: { id: string | null; onClose: () => void }) {
  const open = Boolean(id);
  const [detail, setDetail] = useState<UsageDetail | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!id) return;
    let alive = true;
    setDetail(null);
    setLoading(true);
    api
      .getUsageDetail(id)
      .then((d) => alive && setDetail(d))
      .catch((e) => alive && toast.error(`Не удалось загрузить запрос: ${e}`))
      .finally(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
  }, [id]);

  const failed = detail && (detail.status_code !== 200 || Boolean(detail.error_detail));

  return (
    <Dialog.Root open={open} onOpenChange={(o) => !o && onClose()}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm" />
        <Dialog.Content className="fixed left-1/2 top-1/2 z-50 flex max-h-[85vh] w-[min(680px,calc(100vw-2rem))] -translate-x-1/2 -translate-y-1/2 flex-col overflow-hidden rounded-2xl border border-border-subtle bg-bg-secondary shadow-2xl shadow-black/50 outline-none">
          <div className="flex items-start justify-between gap-3 border-b border-border-subtle px-5 py-4">
            <div className="min-w-0">
              <Dialog.Title className="truncate text-[15px] font-semibold text-text-primary">
                {detail ? detail.provider_label : "Запрос"}
              </Dialog.Title>
              {detail && (
                <div className="mt-1 flex flex-wrap items-center gap-2 text-[11px]">
                  <span className="rounded-md bg-bg-tertiary px-1.5 py-0.5 font-medium text-text-secondary">
                    {SOURCE_LABEL[detail.source] ?? detail.source}
                  </span>
                  <span
                    className={
                      failed
                        ? "rounded-md bg-danger/15 px-1.5 py-0.5 font-medium text-danger"
                        : "rounded-md bg-[color:var(--color-st-posted)]/15 px-1.5 py-0.5 font-medium text-[color:var(--color-st-posted)]"
                    }
                  >
                    {detail.status_code === 0 ? "сеть" : detail.status_code}
                    {detail.status_code === 200 && detail.error_detail ? " ⚠ in-stream" : ""}
                  </span>
                  {detail.streamed && <span className="text-text-tertiary">стрим</span>}
                </div>
              )}
            </div>
            <Dialog.Close
              aria-label="Закрыть"
              className="shrink-0 cursor-pointer rounded-md p-1.5 text-text-tertiary transition-colors hover:bg-bg-tertiary hover:text-text-primary"
            >
              <X size={16} />
            </Dialog.Close>
          </div>

          <div className="space-y-4 overflow-y-auto px-5 py-4">
            {loading && !detail ? (
              <div className="h-40 animate-pulse rounded-lg bg-bg-tertiary/40" aria-hidden />
            ) : detail ? (
              <>
                <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm sm:grid-cols-3">
                  <Meta label="Когда" value={fmt(detail.created_at)} />
                  <Meta label="Модель" value={detail.model} mono />
                  <Meta
                    label="Время"
                    value={detail.latency_ms === null ? "—" : `${NUM.format(detail.latency_ms)} мс`}
                  />
                  <Meta label="↑ вход" value={detail.prompt_tokens === null ? "—" : NUM.format(detail.prompt_tokens)} />
                  <Meta label="↓ выход" value={detail.completion_tokens === null ? "—" : NUM.format(detail.completion_tokens)} />
                  <Meta label="Σ токенов" value={detail.total_tokens === null ? "—" : NUM.format(detail.total_tokens)} />
                </dl>

                {detail.error_detail && (
                  <div className="flex gap-2 rounded-lg bg-danger/10 px-3 py-2.5 text-sm text-danger">
                    <AlertCircle size={15} className="mt-0.5 shrink-0" />
                    <span className="min-w-0 break-words leading-relaxed">{detail.error_detail}</span>
                  </div>
                )}

                {detail.request_body || detail.response_body ? (
                  <div className="space-y-3">
                    {detail.request_body && (
                      <Section title="Запрос к провайдеру">
                        <CodeBlock
                          code={pretty(detail.request_body)}
                          showLabel="Показать тело запроса"
                          hideLabel="Скрыть тело запроса"
                          resetKey={detail.id}
                        />
                      </Section>
                    )}
                    {detail.response_body && (
                      <Section title="Ответ провайдера">
                        <CodeBlock
                          code={pretty(detail.response_body)}
                          showLabel="Показать тело ответа"
                          hideLabel="Скрыть тело ответа"
                          defaultOpen
                          resetKey={detail.id}
                        />
                      </Section>
                    )}
                  </div>
                ) : (
                  <p className="rounded-lg border border-dashed border-border-subtle px-3 py-4 text-center text-xs text-text-tertiary">
                    {failed
                      ? "Тела для этого запроса не сохранены — запись сделана до включения логирования тел."
                      : "Тела запроса и ответа хранятся только у ошибок — этот запрос прошёл успешно."}
                  </p>
                )}
              </>
            ) : null}
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

function Meta({ label, value, mono }: { label: string; value: string; mono?: boolean }) {
  return (
    <div className="min-w-0">
      <dt className="text-[11px] uppercase tracking-wide text-text-tertiary">{label}</dt>
      <dd className={mono ? "truncate font-mono text-xs text-text-primary" : "tabular-nums text-text-primary"}>
        {value}
      </dd>
    </div>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div>
      <div className="mb-1.5 text-xs font-medium uppercase tracking-wide text-text-tertiary">{title}</div>
      {children}
    </div>
  );
}

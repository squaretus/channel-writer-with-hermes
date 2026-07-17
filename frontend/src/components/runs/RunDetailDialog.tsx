"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { ExternalLink, X } from "lucide-react";

import type { EditorialRunDetail } from "@/lib/types";

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section>
      <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-text-tertiary">{title}</h3>
      {children}
    </section>
  );
}

export function RunDetailDialog({ run, onClose }: { run: EditorialRunDetail | null; onClose: () => void }) {
  return (
    <Dialog.Root open={Boolean(run)} onOpenChange={(open) => !open && onClose()}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm" />
        <Dialog.Content className="fixed left-1/2 top-1/2 z-50 flex max-h-[88vh] w-[min(760px,calc(100vw-2rem))] -translate-x-1/2 -translate-y-1/2 flex-col overflow-hidden rounded-2xl border border-border-subtle bg-bg-secondary shadow-2xl outline-none">
          {run ? (
            <>
              <header className="flex items-start justify-between gap-4 border-b border-border-subtle px-5 py-4">
                <div>
                  <Dialog.Title className="font-display text-base font-semibold text-text-primary">
                    Slot {new Date(run.slot_started_at).toLocaleString("ru-RU")}
                  </Dialog.Title>
                  <p className="mt-1 text-xs text-text-tertiary">
                    {run.origin} · {run.status} · {run.model_route}
                  </p>
                </div>
                <Dialog.Close className="rounded-md p-1.5 text-text-tertiary hover:bg-bg-tertiary hover:text-text-primary">
                  <X size={16} />
                </Dialog.Close>
              </header>
              <div className="space-y-5 overflow-y-auto px-5 py-4 text-sm">
                <Section title="Решение">
                  <p className="whitespace-pre-wrap text-text-secondary">
                    {run.decision || run.rationale || "Решение не зафиксировано"}
                  </p>
                  {run.post_url ? (
                    <a className="mt-2 inline-flex items-center gap-1 text-accent" href={run.post_url} target="_blank" rel="noreferrer">
                      Пост в канале <ExternalLink size={12} />
                    </a>
                  ) : null}
                </Section>

                {run.shadow_preview_text ? (
                  <Section title="Shadow preview — в Telegram не отправлено">
                    <article className="rounded-lg border border-accent/25 bg-accent/5 px-4 py-3">
                      <p className="whitespace-pre-wrap leading-relaxed text-text-primary">
                        {run.shadow_preview_text}
                      </p>
                      {run.shadow_preview_sources.length ? (
                        <div className="mt-3 flex flex-wrap gap-x-3 gap-y-1 border-t border-border-subtle pt-3 text-xs">
                          {run.shadow_preview_sources.map((source, index) => (
                            <a
                              key={`${source.url}-${index}`}
                              className="inline-flex items-center gap-1 text-accent hover:underline"
                              href={source.url}
                              target="_blank"
                              rel="noreferrer"
                            >
                              {source.title || source.domain || "Источник"} <ExternalLink size={11} />
                            </a>
                          ))}
                        </div>
                      ) : null}
                      {run.shadow_preview_media_path ? (
                        <div className="mt-2 font-mono text-[11px] text-text-tertiary">
                          media: {run.shadow_preview_media_path}
                        </div>
                      ) : null}
                    </article>
                  </Section>
                ) : null}

                <Section title={`Кандидаты (${run.candidates_shown.length})`}>
                  <div className="space-y-2">
                    {run.candidates_shown.map((candidate, index) => (
                      <div key={candidate.id ?? index} className="rounded-lg border border-border-subtle bg-bg px-3 py-2">
                        <div className="text-text-primary">{candidate.title || "Без заголовка"}</div>
                        <div className="mt-1 text-xs text-text-tertiary">{candidate.channel || "—"}</div>
                      </div>
                    ))}
                  </div>
                </Section>

                <Section title={`Evidence (${run.research_evidence.length})`}>
                  <div className="space-y-2">
                    {run.research_evidence.length ? run.research_evidence.map((item, index) => (
                      <div key={`${item.research_ref}-${index}`} className="rounded-lg border border-border-subtle bg-bg px-3 py-2">
                        <div className="font-medium text-text-primary">{item.claim || "Утверждение"}</div>
                        <blockquote className="mt-1 border-l-2 border-accent/50 pl-2 text-xs leading-relaxed text-text-secondary">
                          {item.support_quote || "—"}
                        </blockquote>
                      </div>
                    )) : <p className="text-text-tertiary">Evidence не сохранён</p>}
                  </div>
                </Section>

                {run.image_receipt ? (
                  <Section title="Иллюстрация">
                    <div className="rounded-lg border border-border-subtle bg-bg px-3 py-2 text-xs text-text-secondary">
                      <div>{run.image_receipt.status} · {run.image_receipt.aspect_ratio}</div>
                      <div className="mt-1 font-mono text-text-tertiary">
                        {run.image_receipt.provider || "provider не настроен"}
                        {run.image_receipt.model ? ` / ${run.image_receipt.model}` : ""}
                        {run.image_receipt.content_hash ? ` · sha256:${run.image_receipt.content_hash.slice(0, 12)}` : ""}
                      </div>
                      {run.image_receipt.error ? <div className="mt-1 text-danger">{run.image_receipt.error}</div> : null}
                    </div>
                  </Section>
                ) : null}

                {run.rejections.length ? (
                  <Section title="Отказы по кандидатам">
                    <div className="space-y-1 text-xs text-text-secondary">
                      {run.rejections.map((item, index) => (
                        <div key={index}>{item.outcome || "rejected"}: {item.detail || "—"}</div>
                      ))}
                    </div>
                  </Section>
                ) : null}

                {run.error ? <p className="rounded-lg bg-danger/10 px-3 py-2 text-danger">{run.error}</p> : null}
              </div>
            </>
          ) : null}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

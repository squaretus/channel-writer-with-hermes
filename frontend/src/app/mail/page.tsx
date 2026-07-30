"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  ExternalLink,
  Inbox,
  Mail,
  Pencil,
  Plus,
  RefreshCw,
  Trash2,
} from "lucide-react";

import { MailboxDialog } from "@/components/mail/MailboxDialog";
import { PageHeader } from "@/components/PageHeader";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/Switch";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { api } from "@/lib/api";
import { confirmAction } from "@/lib/confirm";
import { toast } from "@/lib/toast";
import type { MailAccount, MailOverview, MailStream } from "@/lib/types";
import { usedAgo, usedExact } from "@/lib/usedAgo";
import { cn } from "@/lib/utils";

const KIND_LABEL: Record<string, string> = {
  newsletter: "Рассылка",
  service: "Сервис",
  person: "Человек",
  system: "Системное",
  unknown: "Не определено",
};

const FILTERS = [
  { id: "queued", label: "Очередь на отписку" },
  { id: "all", label: "Все потоки" },
  { id: "keep_forever", label: "Оставлены навсегда" },
  { id: "unsubscribed", label: "Отписан" },
] as const;

export default function MailPage() {
  const [overview, setOverview] = useState<MailOverview | null>(null);
  const [streams, setStreams] = useState<MailStream[]>([]);
  const [filter, setFilter] = useState<string>("queued");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState<string | null>(null);
  const [dialogOpen, setDialogOpen] = useState(false);
  const [editing, setEditing] = useState<MailAccount | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [ov, list] = await Promise.all([
        api.getMailOverview(),
        api.listMailStreams(filter === "all" ? {} : { decision: filter }),
      ]);
      setOverview(ov);
      setStreams(list);
    } catch (e) {
      toast.error(`Не удалось загрузить почту: ${e}`);
    } finally {
      setLoading(false);
    }
  }, [filter]);

  useEffect(() => {
    load();
  }, [load]);

  const act = async (
    stream: MailStream,
    kind: "unsubscribe" | "keep" | "mark",
  ) => {
    if (kind === "unsubscribe") {
      const ok = await confirmAction({
        title: `Отписаться от «${stream.display_name || stream.stream_key}»?`,
        message: `Запрос уйдёт на ${domainOf(stream.unsubscribe_url)}. Письма перестанут приходить, уже полученные останутся на месте — мы ничего не удаляем.`,
        confirmLabel: "Отписаться",
      });
      if (!ok) return;
    }
    setBusy(stream.id);
    try {
      const res =
        kind === "unsubscribe"
          ? await api.unsubscribeMailStream(stream.id)
          : kind === "keep"
            ? await api.keepMailStream(stream.id)
            : await api.markMailStreamUnsubscribed(stream.id);
      if (!res.ok) {
        toast.error(res.error || "Не получилось");
      } else {
        toast.success(
          kind === "keep" ? "Оставили навсегда — больше не предложим" : "Готово",
        );
      }
      await load();
    } catch (e) {
      toast.error(`${e}`);
    } finally {
      setBusy(null);
    }
  };

  const removeAccount = async (id: string, label: string) => {
    const ok = await confirmAction({
      title: `Удалить ящик «${label}»?`,
      message:
        "Удалится НАША копия: письма, потоки и решения по ним. В самом ящике ничего не изменится — " +
        "мы туда не пишем. Заводить заново придётся с нуля, включая повторный бэкфилл.",
      confirmLabel: "Удалить",
      variant: "destructive",
    });
    if (!ok) return;
    try {
      await api.deleteMailAccount(id);
      toast.success("Ящик удалён");
      await load();
    } catch (e) {
      toast.error(`${e}`);
    }
  };

  const toggleHygiene = async (next: boolean) => {
    try {
      await api.setMailHygiene(next);
      toast.success(next ? "Недельный разбор включён" : "Недельный разбор выключен");
      await load();
    } catch (e) {
      toast.error(`${e}`);
    }
  };

  const syncNow = async () => {
    try {
      const res = await api.syncMailNow();
      toast[res.ok ? "success" : "error"](
        res.ok ? "Синхронизация поставлена в очередь" : res.error,
      );
    } catch (e) {
      toast.error(`${e}`);
    }
  };

  const accounts = overview?.accounts ?? [];
  const backfill = useMemo(
    () => accounts.reduce((sum, a) => sum + a.without_body, 0),
    [accounts],
  );

  return (
    <div className="space-y-5">
      <PageHeader
        title="Почта"
        info={
          <div className="space-y-1.5">
            <p>
              Раз в неделю агент разбирает потоки писем и складывает сюда те, что считает лишними.
              Отписываешься <b>ты</b> — у агента нет такого инструмента.
            </p>
            <p>
              Читать письма здесь нельзя и не нужно: это не почтовый клиент. Ничего не удаляется и
              не перемещается — поток просто перекрывается на входе.
            </p>
          </div>
        }
      >
        <Button variant="outline" size="icon" onClick={load} aria-label="Обновить" title="Обновить">
          <RefreshCw size={15} className={loading ? "animate-spin" : ""} />
        </Button>
        <Button
          className="gap-1.5"
          disabled={!overview?.secret_key_ready}
          title={
            overview?.secret_key_ready
              ? undefined
              : "Не задан MAIL_SECRET_KEY — без него пароль ящика негде зашифровать"
          }
          onClick={() => {
            setEditing(null);
            setDialogOpen(true);
          }}
        >
          <Plus size={15} />
          Добавить ящик
        </Button>
      </PageHeader>

      <MailboxDialog
        open={dialogOpen}
        account={editing}
        onClose={() => setDialogOpen(false)}
        onSaved={load}
      />

      {overview && !overview.secret_key_ready && (
        <p className="rounded-md border border-danger/40 bg-danger/10 px-3 py-2 text-xs text-danger">
          Не задан <code>MAIL_SECRET_KEY</code> в <code>.env</code> — пароли ящиков негде шифровать,
          поэтому добавление недоступно. Сгенерировать:{" "}
          <code>
            python -c &quot;from cryptography.fernet import Fernet;
            print(Fernet.generate_key().decode())&quot;
          </code>
        </p>
      )}

      {/* Ящики */}
      {accounts.length === 0 ? (
        <div className="flex flex-col items-center gap-2 rounded-xl border border-dashed border-border-subtle py-14 text-center">
          <Inbox size={24} className="text-text-tertiary" />
          <p className="text-sm text-text-secondary">Ящики не заведены</p>
          <p className="max-w-md text-xs text-text-tertiary">
            Нажми «Добавить ящик»: понадобятся адрес и пароль приложения. IMAP-хост подставится по
            домену, а перед сохранением можно проверить подключение.
          </p>
        </div>
      ) : (
        <ul className="grid gap-3 sm:grid-cols-2">
          {accounts.map((acc) => (
            <li
              key={acc.id}
              className="rounded-xl border border-border-subtle bg-bg-secondary/40 p-4"
            >
              <div className="flex items-center gap-2">
                <Mail size={15} className="shrink-0 text-accent" aria-hidden />
                <span className="truncate text-sm font-semibold">{acc.label}</span>
                {!acc.enabled && (
                  <span className="rounded-sm bg-muted px-1.5 py-0.5 text-[11px] text-text-secondary">
                    выключен
                  </span>
                )}
                <div className="ml-auto flex shrink-0 items-center gap-0.5">
                  <button
                    onClick={() => {
                      setEditing(acc);
                      setDialogOpen(true);
                    }}
                    className="rounded-md p-1 text-text-tertiary transition-colors hover:bg-bg-tertiary hover:text-text-primary"
                    aria-label="Настройки ящика"
                    title="Название, пароль, синхронизация"
                  >
                    <Pencil size={14} />
                  </button>
                  <button
                    onClick={() => removeAccount(acc.id, acc.label)}
                    className="rounded-md p-1 text-text-tertiary transition-colors hover:bg-bg-tertiary hover:text-danger"
                    aria-label="Удалить ящик"
                    title="Удалить нашу копию ящика"
                  >
                    <Trash2 size={14} />
                  </button>
                </div>
              </div>
              <p className="mt-0.5 truncate text-xs text-text-secondary">{acc.email}</p>
              <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs tabular-nums text-text-tertiary">
                <span>писем: {acc.total_messages.toLocaleString("ru-RU")}</span>
                <span>папок: {acc.folders}</span>
                <span>без тела: {acc.without_body.toLocaleString("ru-RU")}</span>
                <span title={usedExact(acc.last_sync_at)}>
                  синк: {acc.last_sync_at ? usedAgo(acc.last_sync_at) : "не было"}
                </span>
              </div>
              {acc.last_error && (
                <p className="mt-2 flex items-start gap-1.5 text-xs text-danger">
                  <AlertTriangle size={13} className="mt-0.5 shrink-0" />
                  {acc.last_error}
                </p>
              )}
            </li>
          ))}
        </ul>
      )}

      {accounts.length > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border-subtle bg-bg-secondary/40 px-4 py-3">
          <div>
            <div className="text-sm text-text-primary">Недельный разбор почты</div>
            <div className="mt-0.5 text-xs text-text-secondary">
              {overview?.hygiene_enabled
                ? "Агент проходит по потокам и наполняет очередь. Письма он только читает."
                : "Выключен: агент почту не разбирает. Поиск по письмам в чате работает всегда."}
            </div>
          </div>
          <Switch
            isSelected={Boolean(overview?.hygiene_enabled)}
            onChange={toggleHygiene}
            aria-label="Недельный разбор почты"
          />
        </div>
      )}

      {backfill > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-border-subtle bg-bg-secondary/40 px-3 py-2">
          <span className="text-xs text-text-secondary">
            Тела ещё догружаются: осталось{" "}
            <b className="tabular-nums">{backfill.toLocaleString("ru-RU")}</b> писем. Заголовки уже
            на месте, поиск по темам работает.
          </span>
          <Button variant="outline" size="sm" onClick={syncNow}>
            Синхронизировать сейчас
          </Button>
        </div>
      )}

      {/* Потоки */}
      <div className="space-y-3">
        <Tabs value={filter} onValueChange={setFilter}>
          <TabsList>
            {FILTERS.map((f) => (
              <TabsTrigger key={f.id} value={f.id}>
                {f.label}
                {f.id === "queued" && overview?.queued ? ` (${overview.queued})` : ""}
              </TabsTrigger>
            ))}
          </TabsList>
        </Tabs>

        {!loading && streams.length === 0 ? (
          <div className="rounded-xl border border-dashed border-border-subtle py-14 text-center">
            <p className="text-sm text-text-secondary">
              {filter === "queued"
                ? "Агент пока ничего не предложил"
                : "Здесь пусто"}
            </p>
            {filter === "queued" && (
              <p className="mt-1 text-xs text-text-tertiary">
                Ближайший разбор — в понедельник утром.
              </p>
            )}
          </div>
        ) : (
          <ul className="divide-y divide-border-subtle/60 overflow-hidden rounded-xl border border-border-subtle bg-bg-secondary/40">
            {streams.map((s) => (
              <StreamRow
                key={s.id}
                stream={s}
                busy={busy === s.id}
                onAction={(kind) => act(s, kind)}
              />
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

function domainOf(url: string | null): string {
  if (!url) return "адрес отправителя";
  try {
    return new URL(url).hostname;
  } catch {
    return url;
  }
}

function StreamRow({
  stream,
  busy,
  onAction,
}: {
  stream: MailStream;
  busy: boolean;
  onAction: (kind: "unsubscribe" | "keep" | "mark") => void;
}) {
  const settled = stream.decision === "keep_forever" || stream.decision === "unsubscribed";

  return (
    <li className="flex flex-wrap items-start gap-3 px-4 py-3">
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2">
          <span className="truncate text-sm font-medium text-text-primary">
            {stream.display_name || stream.stream_key}
          </span>
          <span className="rounded-sm bg-muted px-1.5 py-0.5 text-[11px] text-text-secondary">
            {KIND_LABEL[stream.kind] ?? stream.kind}
          </span>
          {stream.spam_count > 0 && (
            <span className="rounded-sm bg-danger/15 px-1.5 py-0.5 text-[11px] text-danger">
              был в спаме
            </span>
          )}
          {stream.decision === "keep_forever" && (
            <span className="rounded-sm bg-accent/15 px-1.5 py-0.5 text-[11px] text-accent">
              оставлен навсегда
            </span>
          )}
          {stream.decision === "unsubscribed" && (
            <span className="rounded-sm bg-muted px-1.5 py-0.5 text-[11px] text-text-secondary">
              отписан
            </span>
          )}
        </div>
        <p className="mt-0.5 truncate font-mono text-[11px] text-text-tertiary">
          {stream.stream_key}
        </p>
        <div className="mt-1 flex flex-wrap gap-x-4 gap-y-0.5 text-xs tabular-nums text-text-tertiary">
          <span>{stream.msg_count.toLocaleString("ru-RU")} писем</span>
          <span>не открыто: {stream.unread_count.toLocaleString("ru-RU")}</span>
          <span title={usedExact(stream.last_seen_at)}>
            последнее: {stream.last_seen_at ? usedAgo(stream.last_seen_at) : "—"}
          </span>
        </div>
        {!stream.can_one_click && stream.blocked_reason && !settled && (
          <p className="mt-1 text-xs text-text-secondary">{stream.blocked_reason}</p>
        )}
      </div>

      {!settled && (
        <div className="flex shrink-0 flex-wrap items-center gap-2">
          {stream.can_one_click ? (
            <Button size="sm" disabled={busy} onClick={() => onAction("unsubscribe")}>
              Отписаться
            </Button>
          ) : stream.unsubscribe_url || stream.unsubscribe_mailto ? (
            <>
              <a
                href={stream.unsubscribe_url ?? `mailto:${stream.unsubscribe_mailto}`}
                target="_blank"
                rel="noreferrer noopener"
                className={cn(
                  "inline-flex items-center gap-1 rounded-md border border-border-subtle px-2.5 py-1.5 text-xs",
                  stream.spam_count > 0 && "pointer-events-none opacity-40",
                )}
              >
                Открыть ссылку
                <ExternalLink size={12} />
              </a>
              <Button
                variant="outline"
                size="sm"
                disabled={busy}
                onClick={() => onAction("mark")}
              >
                Я отписался
              </Button>
            </>
          ) : null}
          <Button variant="ghost" size="sm" disabled={busy} onClick={() => onAction("keep")}>
            Оставить навсегда
          </Button>
        </div>
      )}
    </li>
  );
}

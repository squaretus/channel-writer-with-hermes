"use client";

import { useEffect, useMemo, useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { AlertTriangle, Check, KeyRound, Loader2, X } from "lucide-react";

import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { toast } from "@/lib/toast";
import { Switch } from "@/components/ui/Switch";
import type { MailAccount, MailPreset, MailTestResult } from "@/lib/types";
import { cn } from "@/lib/utils";

const ROLE_LABEL: Record<string, string> = {
  inbox: "Входящие",
  spam: "Спам",
  trash: "Корзина",
  sent: "Отправленные",
  drafts: "Черновики",
  archive: "Архив",
  other: "—",
};

/** Порядок ролей на выдаче: сначала то, ради чего мы вообще смотрим на папки. */
const ROLE_ORDER = ["inbox", "spam", "trash", "archive", "sent", "drafts", "other"];

/** Домен → provider пресета. Дублирует серверный маппинг, чтобы подставлять хост без запроса. */
const DOMAIN_PROVIDER: Record<string, string> = {
  "gmail.com": "gmail",
  "googlemail.com": "gmail",
  "yandex.ru": "yandex",
  "yandex.com": "yandex",
  "ya.ru": "yandex",
  "mail.ru": "mailru",
  "inbox.ru": "mailru",
  "bk.ru": "mailru",
  "list.ru": "mailru",
  "icloud.com": "icloud",
  "me.com": "icloud",
  "outlook.com": "outlook",
  "hotmail.com": "outlook",
  "live.com": "outlook",
};

const INPUT_CLS =
  "h-10 w-full rounded-lg border border-border-subtle bg-bg-tertiary/30 px-3 text-sm " +
  "text-text-primary outline-none placeholder:text-text-tertiary focus:border-accent/50";

function Field({
  id,
  label,
  optional,
  hint,
  children,
}: {
  id: string;
  label: string;
  optional?: boolean;
  hint?: string;
  children: React.ReactNode;
}) {
  return (
    <div className="space-y-1.5">
      <label htmlFor={id} className="text-xs font-medium text-text-secondary">
        {label}{" "}
        {optional && <span className="text-[11px] text-text-tertiary">(необязательно)</span>}
      </label>
      {children}
      {hint && <p className="text-[11px] text-text-tertiary">{hint}</p>}
    </div>
  );
}

interface Props {
  open: boolean;
  onClose: () => void;
  onSaved: () => void;
  /** Задан → правка существующего ящика; не задан → заведение нового. */
  account?: MailAccount | null;
}

/**
 * Заведение и правка почтового ящика — одна форма на оба случая.
 *
 * При заведении порядок шагов намеренный: адрес → хост подставляется сам → пароль → «Проверить» →
 * «Добавить». Кнопка добавления неактивна до успешной проверки: молча записать нерабочий ящик и
 * узнать об этом через полчаса из лога синка — худший из возможных сценариев.
 *
 * При правке адрес не меняется (это была бы уже другая почта), а пароль можно оставить пустым —
 * тогда он не трогается. Смена пароля здесь важнее всего: пароли приложений отзывают и ротируют,
 * и без этой формы единственным лечением было бы удалить ящик вместе со всем синком.
 */
export function MailboxDialog({ open, onClose, onSaved, account }: Props) {
  const [presets, setPresets] = useState<MailPreset[]>([]);
  const [label, setLabel] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [host, setHost] = useState("");
  const [hostTouched, setHostTouched] = useState(false);
  const [port, setPort] = useState(993);
  const [enabled, setEnabled] = useState(true);
  const [testing, setTesting] = useState(false);
  const [saving, setSaving] = useState(false);
  const [probe, setProbe] = useState<MailTestResult | null>(null);

  const editing = Boolean(account);

  useEffect(() => {
    if (open) api.listMailPresets().then(setPresets).catch(() => setPresets([]));
  }, [open]);

  // При открытии подставляем данные правимого ящика; пароль НЕ подставляем — его нам не отдают.
  useEffect(() => {
    if (!open) return;
    if (account) {
      setLabel(account.label);
      setEmail(account.email);
      setHost(account.imap_host);
      setHostTouched(true);
      setEnabled(account.enabled);
    } else {
      reset();
    }
    setPassword("");
    setProbe(null);
  }, [open, account]);

  function reset() {
    setLabel("");
    setEmail("");
    setPassword("");
    setHost("");
    setHostTouched(false);
    setPort(993);
    setEnabled(true);
    setProbe(null);
  }

  const domain = email.split("@")[1]?.toLowerCase() ?? "";
  const preset = useMemo(
    () => presets.find((p) => p.provider === DOMAIN_PROVIDER[domain]) ?? null,
    [domain, presets],
  );

  // Хост подставляем, пока владелец не тронул поле руками.
  useEffect(() => {
    if (!hostTouched && preset) {
      setHost(preset.imap_host);
      setPort(preset.imap_port);
    }
  }, [preset, hostTouched]);

  // Любая правка полей обесценивает прошлую проверку.
  useEffect(() => {
    setProbe(null);
  }, [email, password, host, port]);

  const effectiveHost = host || preset?.imap_host || "";
  const canTest = email.includes("@") && password.length > 0 && effectiveHost.length > 0 && !testing;

  const runTest = async () => {
    setTesting(true);
    try {
      setProbe(
        await api.testMailAccount({
          email: email.trim(),
          password,
          imap_host: effectiveHost,
          imap_port: port,
        }),
      );
    } catch (e) {
      toast.error(`${e}`);
    } finally {
      setTesting(false);
    }
  };

  const save = async () => {
    setSaving(true);
    try {
      if (account) {
        await api.updateMailAccount(account.id, {
          label: label.trim(),
          enabled,
          ...(password ? { password } : {}),
        });
        toast.success(password ? "Ящик обновлён, пароль заменён" : "Ящик обновлён");
      } else {
        await api.createMailAccount({
          label: label.trim(),
          email: email.trim(),
          password,
          imap_host: effectiveHost,
          imap_port: port,
        });
        toast.success("Ящик добавлен — синк подхватит его на ближайшем проходе");
      }
      onSaved();
      reset();
      onClose();
    } catch (e) {
      toast.error(`${e}`);
    } finally {
      setSaving(false);
    }
  };

  const sortedFolders = useMemo(
    () =>
      [...(probe?.folders ?? [])].sort(
        (a, b) => ROLE_ORDER.indexOf(a.role) - ROLE_ORDER.indexOf(b.role),
      ),
    [probe],
  );

  const busy = testing || saving;

  return (
    <Dialog.Root
      open={open}
      onOpenChange={(o) => {
        if (!o && !busy) {
          reset();
          onClose();
        }
      }}
    >
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm" />
        <Dialog.Content className="fixed left-1/2 top-1/2 z-50 flex max-h-[88vh] w-[min(540px,calc(100vw-2rem))] -translate-x-1/2 -translate-y-1/2 flex-col overflow-hidden rounded-2xl border border-border-subtle bg-bg-secondary shadow-2xl shadow-black/50 outline-none">
          <div className="flex items-start justify-between gap-3 border-b border-border-subtle px-5 py-4">
            <div>
              <Dialog.Title className="font-medium text-text-primary">
                {editing ? "Настройки ящика" : "Новый почтовый ящик"}
              </Dialog.Title>
              <Dialog.Description className="mt-0.5 text-xs text-text-tertiary">
                {editing
                  ? "Адрес и хост не меняются — это была бы уже другая почта"
                  : "Нужен пароль приложения — обычный пароль от почты не подойдёт"}
              </Dialog.Description>
            </div>
            <Dialog.Close
              aria-label="Закрыть"
              disabled={busy}
              className="shrink-0 cursor-pointer rounded-md p-1.5 text-text-tertiary transition-colors hover:bg-bg-tertiary hover:text-text-primary disabled:opacity-40"
            >
              <X size={16} />
            </Dialog.Close>
          </div>

          <div className="space-y-4 overflow-y-auto px-5 py-4">
            <Field
              id="mb-email"
              label="Адрес"
              hint={editing ? undefined : "по домену подставим IMAP-хост"}
            >
              <input
                id="mb-email"
                type="email"
                autoComplete="off"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                readOnly={editing}
                placeholder="you@gmail.com"
                className={cn(INPUT_CLS, editing && "text-text-secondary")}
              />
            </Field>

            <Field id="mb-label" label="Название" optional>
              <input
                id="mb-label"
                value={label}
                onChange={(e) => setLabel(e.target.value)}
                placeholder={email || "напр. Личный — иначе возьмём адрес"}
                className={INPUT_CLS}
              />
            </Field>

            <Field
              id="mb-password"
              label="Пароль приложения"
              optional={editing}
              hint={
                editing
                  ? "оставь пустым, чтобы не менять; заполни, если старый пароль отозвали"
                  : preset?.hint
              }
            >
              <input
                id="mb-password"
                type="password"
                autoComplete="new-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder={editing ? "••••••••  без изменений" : "xxxx xxxx xxxx xxxx"}
                className={INPUT_CLS}
              />
            </Field>

            <div className="grid grid-cols-[1fr_110px] gap-3">
              <Field
                id="mb-host"
                label="IMAP-хост"
                hint={preset && !hostTouched ? "подставлен автоматически" : undefined}
              >
                <input
                  id="mb-host"
                  value={host}
                  onChange={(e) => {
                    setHostTouched(true);
                    setHost(e.target.value);
                  }}
                  readOnly={editing}
                  placeholder="imap.example.com"
                  className={cn(INPUT_CLS, editing && "text-text-secondary")}
                />
              </Field>
              <Field id="mb-port" label="Порт">
                <input
                  id="mb-port"
                  type="number"
                  value={port}
                  onChange={(e) => setPort(Number(e.target.value) || 993)}
                  readOnly={editing}
                  className={cn(INPUT_CLS, editing && "text-text-secondary")}
                />
              </Field>
            </div>

            {editing && (
              <div className="flex items-center justify-between gap-3 rounded-lg border border-border-subtle bg-bg-tertiary/30 px-3 py-2.5">
                <div>
                  <div className="text-sm text-text-primary">Синхронизировать</div>
                  <div className="text-[11px] text-text-tertiary">
                    Выключишь — новые письма перестанут забираться, уже собранные останутся.
                  </div>
                </div>
                <Switch isSelected={enabled} onChange={setEnabled} aria-label="Синхронизировать" />
              </div>
            )}

            <div className="flex items-start gap-2.5 rounded-lg border border-border-subtle bg-bg-tertiary/30 px-3 py-2.5">
              <KeyRound size={14} className="mt-0.5 shrink-0 text-text-tertiary" />
              <p className="text-[11px] leading-relaxed text-text-tertiary">
                Пароль шифруется и хранится в базе. Доступ к ящику только на чтение: писать, удалять
                и отправлять проект не умеет. Контейнер, который обслуживает агента, ключа
                расшифровки не получает.
              </p>
            </div>

            {probe && !probe.ok && (
              <div className="flex items-start gap-2 rounded-lg border border-danger/40 bg-danger/10 px-3 py-2 text-sm text-danger">
                <AlertTriangle size={15} className="mt-0.5 shrink-0" />
                <span>{probe.error}</span>
              </div>
            )}

            {probe?.ok && (
              <div className="space-y-2 rounded-lg border border-accent/40 bg-accent/5 px-3 py-2.5">
                <p className="flex items-center gap-2 text-xs text-accent">
                  <Check size={14} className="shrink-0" />
                  Подключились. Папки и как мы их распознали:
                </p>
                <ul className="grid gap-1 sm:grid-cols-2">
                  {sortedFolders.map((f) => (
                    <li key={f.name} className="flex items-center gap-2 text-[11px]">
                      <span
                        className={cn(
                          "w-[86px] shrink-0 rounded px-1.5 py-0.5 text-center",
                          f.role === "other"
                            ? "bg-bg-tertiary text-text-tertiary"
                            : "bg-accent/15 text-accent",
                        )}
                      >
                        {ROLE_LABEL[f.role] ?? f.role}
                      </span>
                      <span className="truncate font-mono text-text-secondary">{f.name}</span>
                    </li>
                  ))}
                </ul>
                {probe.warnings.map((w) => (
                  <p key={w} className="flex items-start gap-2 text-[11px] text-danger">
                    <AlertTriangle size={13} className="mt-0.5 shrink-0" />
                    {w}
                  </p>
                ))}
              </div>
            )}
          </div>

          <div className="flex items-center justify-end gap-2 border-t border-border-subtle px-5 py-3">
            <Button variant="secondary" size="sm" onClick={onClose} disabled={busy}>
              Отмена
            </Button>
            <Button variant="outline" size="sm" onClick={runTest} disabled={!canTest}>
              {testing && <Loader2 size={14} className="mr-1.5 animate-spin" />}
              Проверить подключение
            </Button>
            <Button size="sm" onClick={save} disabled={saving || (!editing && !probe?.ok)}>
              {saving ? "Сохраняю…" : editing ? "Сохранить" : "Добавить"}
            </Button>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

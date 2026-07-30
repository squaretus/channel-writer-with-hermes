"use client";

import { useEffect, useMemo, useState } from "react";
import { AlertTriangle, Check, KeyRound, Loader2 } from "lucide-react";

import { Modal } from "@/components/ui/Modal";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { toast } from "@/lib/toast";
import type { MailPreset, MailTestResult } from "@/lib/types";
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

interface Props {
  open: boolean;
  onClose: () => void;
  onCreated: () => void;
}

/**
 * Добавление ящика.
 *
 * Порядок шагов намеренный: адрес → хост подставляется сам → пароль → «Проверить» → «Добавить».
 * Кнопка добавления неактивна до успешной проверки: молча записать нерабочий ящик и узнать об этом
 * через полчаса из лога синка — худший из возможных сценариев.
 */
export function AddMailboxDialog({ open, onClose, onCreated }: Props) {
  const [presets, setPresets] = useState<MailPreset[]>([]);
  const [label, setLabel] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [host, setHost] = useState("");
  const [port, setPort] = useState(993);
  const [testing, setTesting] = useState(false);
  const [saving, setSaving] = useState(false);
  const [probe, setProbe] = useState<MailTestResult | null>(null);

  useEffect(() => {
    if (open) api.listMailPresets().then(setPresets).catch(() => setPresets([]));
  }, [open]);

  useEffect(() => {
    if (!open) {
      setLabel("");
      setEmail("");
      setPassword("");
      setHost("");
      setPort(993);
      setProbe(null);
    }
  }, [open]);

  const domain = email.split("@")[1]?.toLowerCase() ?? "";
  const preset = useMemo(() => {
    if (!domain) return null;
    const byHost: Record<string, string> = {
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
    return presets.find((p) => p.provider === byHost[domain]) ?? null;
  }, [domain, presets]);

  // Хост подставляем, пока владелец не тронул поле руками.
  const [hostTouched, setHostTouched] = useState(false);
  useEffect(() => {
    if (!hostTouched && preset) {
      setHost(preset.imap_host);
      setPort(preset.imap_port);
    }
  }, [preset, hostTouched]);

  const effectiveHost = host || preset?.imap_host || "";
  const canTest = email.includes("@") && password.length > 0 && effectiveHost.length > 0;

  // Любая правка полей обесценивает прошлую проверку.
  useEffect(() => {
    setProbe(null);
  }, [email, password, host, port]);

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
      await api.createMailAccount({
        label: label.trim(),
        email: email.trim(),
        password,
        imap_host: effectiveHost,
        imap_port: port,
      });
      toast.success("Ящик добавлен — синк подхватит его на ближайшем проходе");
      onCreated();
      onClose();
    } catch (e) {
      toast.error(`${e}`);
    } finally {
      setSaving(false);
    }
  };

  const sortedFolders = useMemo(() => {
    if (!probe?.folders) return [];
    return [...probe.folders].sort(
      (a, b) => ROLE_ORDER.indexOf(a.role) - ROLE_ORDER.indexOf(b.role),
    );
  }, [probe]);

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Новый почтовый ящик"
      width={620}
      footer={
        <div className="flex items-center justify-end gap-2">
          <Button variant="ghost" onClick={onClose}>
            Отмена
          </Button>
          <Button variant="outline" disabled={!canTest || testing} onClick={runTest}>
            {testing && <Loader2 size={14} className="mr-1.5 animate-spin" />}
            Проверить подключение
          </Button>
          <Button disabled={!probe?.ok || saving} onClick={save}>
            Добавить
          </Button>
        </div>
      }
    >
      <div className="space-y-4">
        <Field label="Адрес" hint="по домену подставим IMAP-хост">
          <input
            type="email"
            autoComplete="off"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="you@gmail.com"
            className={inputCls}
          />
        </Field>

        <Field label="Название" hint="как показывать в списке; необязательно">
          <input
            value={label}
            onChange={(e) => setLabel(e.target.value)}
            placeholder={email || "Личный"}
            className={inputCls}
          />
        </Field>

        <Field
          label="Пароль приложения"
          hint={preset?.hint ?? "обычный пароль от почты не подойдёт — нужен пароль приложения"}
        >
          <input
            type="password"
            autoComplete="new-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="xxxx xxxx xxxx xxxx"
            className={inputCls}
          />
        </Field>

        <div className="grid grid-cols-[1fr_120px] gap-3">
          <Field label="IMAP-хост" hint={preset ? "подставлен автоматически" : "укажи вручную"}>
            <input
              value={host}
              onChange={(e) => {
                setHostTouched(true);
                setHost(e.target.value);
              }}
              placeholder="imap.example.com"
              className={inputCls}
            />
          </Field>
          <Field label="Порт">
            <input
              type="number"
              value={port}
              onChange={(e) => setPort(Number(e.target.value) || 993)}
              className={inputCls}
            />
          </Field>
        </div>

        <p className="flex items-start gap-2 rounded-md border border-border-subtle bg-bg-secondary/40 px-3 py-2 text-xs text-text-secondary">
          <KeyRound size={13} className="mt-0.5 shrink-0 text-text-tertiary" />
          Пароль шифруется и хранится в базе. Доступ к ящику — только на чтение: писать, удалять и
          отправлять проект не умеет. Контейнер, который обслуживает агента, ключа расшифровки не
          получает.
        </p>

        {probe && !probe.ok && (
          <p className="flex items-start gap-2 rounded-md border border-danger/40 bg-danger/10 px-3 py-2 text-xs text-danger">
            <AlertTriangle size={13} className="mt-0.5 shrink-0" />
            {probe.error}
          </p>
        )}

        {probe?.ok && (
          <div className="space-y-2 rounded-md border border-border-subtle bg-bg-secondary/40 p-3">
            <p className="flex items-center gap-2 text-xs text-accent">
              <Check size={13} />
              Подключились. Папки и как мы их распознали:
            </p>
            <ul className="grid gap-1 sm:grid-cols-2">
              {sortedFolders.map((f) => (
                <li key={f.name} className="flex items-center gap-2 text-xs">
                  <span
                    className={cn(
                      "shrink-0 rounded-sm px-1.5 py-0.5 text-[11px]",
                      f.role === "other"
                        ? "bg-muted text-text-tertiary"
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
              <p key={w} className="flex items-start gap-2 text-xs text-danger">
                <AlertTriangle size={13} className="mt-0.5 shrink-0" />
                {w}
              </p>
            ))}
          </div>
        )}
      </div>
    </Modal>
  );
}

const inputCls =
  "w-full rounded-md border border-border-subtle bg-bg px-3 py-2 text-sm text-text-primary outline-none placeholder:text-text-tertiary focus:border-accent";

function Field({
  label,
  hint,
  children,
}: {
  label: string;
  hint?: string;
  children: React.ReactNode;
}) {
  return (
    <label className="block space-y-1">
      <span className="text-xs font-medium text-text-secondary">{label}</span>
      {children}
      {hint && <span className="block text-[11px] text-text-tertiary">{hint}</span>}
    </label>
  );
}

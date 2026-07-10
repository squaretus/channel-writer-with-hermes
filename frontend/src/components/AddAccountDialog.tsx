"use client";

import { useRef, useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { FileUp, Paperclip, X } from "lucide-react";

import { api } from "@/lib/api";
import type { Account } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/Switch";
import { cn } from "@/lib/utils";

const PROXY_TYPES = ["socks5", "socks4", "http"] as const;

function FileField({
  label,
  accept,
  required,
  hint,
  file,
  onPick,
}: {
  label: string;
  accept: string;
  required?: boolean;
  hint?: string;
  file: File | null;
  onPick: (f: File | null) => void;
}) {
  const ref = useRef<HTMLInputElement>(null);
  return (
    <div className="space-y-1.5">
      <div className="flex items-baseline gap-1.5">
        <span className="text-xs font-medium text-text-secondary">{label}</span>
        {required && <span className="text-danger">*</span>}
        {hint && <span className="text-[11px] text-text-tertiary">{hint}</span>}
      </div>
      <button
        type="button"
        onClick={() => ref.current?.click()}
        className={cn(
          "flex w-full items-center gap-2.5 rounded-lg border px-3 py-2.5 text-left text-sm transition-colors cursor-pointer",
          file
            ? "border-accent/50 bg-accent/5 text-text-primary"
            : "border-dashed border-border-subtle bg-bg-tertiary/30 text-text-tertiary hover:border-accent/40 hover:text-text-secondary",
        )}
      >
        {file ? <Paperclip size={15} className="shrink-0 text-accent" /> : <FileUp size={15} className="shrink-0" />}
        <span className="min-w-0 flex-1 truncate font-mono text-xs">
          {file ? file.name : "Выбрать файл…"}
        </span>
        {file && (
          <span
            role="button"
            aria-label="Убрать файл"
            onClick={(e) => {
              e.stopPropagation();
              onPick(null);
              if (ref.current) ref.current.value = "";
            }}
            className="shrink-0 rounded p-0.5 text-text-tertiary hover:text-danger"
          >
            <X size={14} />
          </span>
        )}
      </button>
      <input
        ref={ref}
        type="file"
        accept={accept}
        className="hidden"
        onChange={(e) => onPick(e.target.files?.[0] ?? null)}
      />
    </div>
  );
}

export function AddAccountDialog({
  open,
  onClose,
  onAdded,
}: {
  open: boolean;
  onClose: () => void;
  onAdded: (a: Account) => void;
}) {
  const [label, setLabel] = useState("");
  const [creds, setCreds] = useState<File | null>(null);
  const [sessionFile, setSessionFile] = useState<File | null>(null);
  const [tdata, setTdata] = useState<File | null>(null);
  const [pyrogram, setPyrogram] = useState<File | null>(null);
  const [useProxy, setUseProxy] = useState(false);
  const [proxyType, setProxyType] = useState<(typeof PROXY_TYPES)[number]>("socks5");
  const [showExtra, setShowExtra] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const canSubmit = Boolean(creds && sessionFile) && !busy;

  function reset() {
    setLabel("");
    setCreds(null);
    setSessionFile(null);
    setTdata(null);
    setPyrogram(null);
    setUseProxy(false);
    setProxyType("socks5");
    setShowExtra(false);
    setError(null);
  }

  async function submit() {
    if (!creds || !sessionFile) return;
    setBusy(true);
    setError(null);
    try {
      const form = new FormData();
      form.append("creds", creds);
      form.append("session_file", sessionFile);
      form.append("label", label.trim());
      form.append("use_proxy", String(useProxy));
      form.append("proxy_type", useProxy ? proxyType : "");
      if (tdata) form.append("tdata", tdata);
      if (pyrogram) form.append("pyrogram", pyrogram);
      const acc = await api.uploadAccount(form);
      onAdded(acc);
      reset();
      onClose();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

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
              <Dialog.Title className="font-medium text-text-primary">Добавить аккаунт</Dialog.Title>
              <Dialog.Description className="mt-0.5 text-xs text-text-tertiary">
                Из бандла сессии: <span className="font-mono">&lt;id&gt;.json</span> +{" "}
                <span className="font-mono">&lt;id&gt;_telethon.session</span>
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
            <div className="space-y-1.5">
              <label htmlFor="acc-label" className="text-xs font-medium text-text-secondary">
                Метка <span className="text-[11px] text-text-tertiary">(необязательно)</span>
              </label>
              <input
                id="acc-label"
                value={label}
                onChange={(e) => setLabel(e.target.value)}
                placeholder="напр. circletus — иначе возьмём из кредов"
                className="h-10 w-full rounded-lg border border-border-subtle bg-bg-tertiary/30 px-3 text-sm text-text-primary outline-none placeholder:text-text-tertiary focus:border-accent/50"
              />
            </div>

            <FileField
              label="Креды"
              accept=".json,application/json"
              required
              hint="<id>.json"
              file={creds}
              onPick={setCreds}
            />
            <FileField
              label="Сессия Telethon"
              accept=".session"
              required
              hint="<id>_telethon.session"
              file={sessionFile}
              onPick={setSessionFile}
            />

            <button
              type="button"
              onClick={() => setShowExtra((v) => !v)}
              className="text-xs text-text-tertiary underline-offset-2 hover:text-text-secondary hover:underline cursor-pointer"
            >
              {showExtra ? "− Скрыть дополнительные файлы" : "+ Дополнительные файлы (tdata, pyrogram)"}
            </button>
            {showExtra && (
              <div className="space-y-4 rounded-lg border border-border-subtle bg-bg/40 p-3">
                <FileField label="tdata (zip)" accept=".zip" hint="опц." file={tdata} onPick={setTdata} />
                <FileField
                  label="Сессия Pyrogram"
                  accept=".session"
                  hint="опц."
                  file={pyrogram}
                  onPick={setPyrogram}
                />
              </div>
            )}

            <div className="flex items-center justify-between gap-3 rounded-lg border border-border-subtle bg-bg-tertiary/30 px-3 py-2.5">
              <div>
                <div className="text-sm text-text-primary">Прокси</div>
                <div className="text-[11px] text-text-tertiary">
                  По умолчанию выкл — аккаунт коннектится напрямую.
                </div>
              </div>
              <div className="flex items-center gap-2.5">
                {useProxy && (
                  <select
                    value={proxyType}
                    onChange={(e) => setProxyType(e.target.value as (typeof PROXY_TYPES)[number])}
                    className="h-8 rounded-md border border-border-subtle bg-bg-secondary px-2 text-xs text-text-primary outline-none focus:border-accent/50"
                  >
                    {PROXY_TYPES.map((t) => (
                      <option key={t} value={t}>
                        {t}
                      </option>
                    ))}
                  </select>
                )}
                <Switch isSelected={useProxy} onChange={setUseProxy} aria-label="Использовать прокси" />
              </div>
            </div>

            {error && (
              <div className="rounded-lg border border-danger/40 bg-danger/10 px-3 py-2 text-sm text-danger">
                {error}
              </div>
            )}
          </div>

          <div className="flex items-center justify-end gap-2 border-t border-border-subtle px-5 py-3">
            <Button variant="secondary" size="sm" onClick={onClose} disabled={busy}>
              Отмена
            </Button>
            <Button size="sm" onClick={submit} disabled={!canSubmit}>
              {busy ? "Добавляю…" : "Добавить"}
            </Button>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

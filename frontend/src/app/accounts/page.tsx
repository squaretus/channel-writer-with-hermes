"use client";

import { useCallback, useEffect, useState } from "react";
import { Plus, RefreshCw, Trash2, UserRound } from "lucide-react";

import { api } from "@/lib/api";
import { confirmAction } from "@/lib/confirm";
import { toast } from "@/lib/toast";
import type { Account } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { usePagedSlice } from "@/lib/use-paged-slice";
import { Pagination } from "@/components/ui/Pagination";
import { AccountStatus } from "@/components/StatusPill";
import { AddAccountDialog } from "@/components/AddAccountDialog";
import { PageHeader } from "@/components/PageHeader";

const PAGE_SIZES = [12, 24, 48];

export default function AccountsPage() {
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [loading, setLoading] = useState(false);
  const [reconnecting, setReconnecting] = useState<Set<string>>(new Set());
  const [addOpen, setAddOpen] = useState(false);
  const [page, setPage] = useState(0);
  const [pageSize, setPageSize] = useState(PAGE_SIZES[0]);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setAccounts(await api.listAccounts());
    } catch (e) {
      toast.error(`Не удалось загрузить аккаунты: ${e}`);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function remove(id: string) {
    if (!(await confirmAction({ title: "Удаление аккаунта", message: "Удалить аккаунт из платформы?", confirmLabel: "Удалить", variant: "destructive" }))) return;
    try {
      await api.deleteAccount(id);
      await load();
    } catch (e) {
      toast.error(`Не удалось удалить аккаунт: ${e}`);
    }
  }

  async function reconnect(id: string) {
    setReconnecting((s) => new Set(s).add(id));
    try {
      await api.reconnectAccount(id);
      toast.success("Переподключение запущено");
      await load();
    } catch (e) {
      toast.error(`Не удалось переподключить аккаунт: ${e}`);
    } finally {
      setReconnecting((s) => {
        const next = new Set(s);
        next.delete(id);
        return next;
      });
    }
  }

  const { pageRows: pageAccounts, safePage } = usePagedSlice(accounts, pageSize, page);

  return (
    <div className="space-y-5">
      <PageHeader
        title="Аккаунты"
        info={
          <div className="space-y-1.5">
            <p>Личные Telegram-аккаунты — источники новостей (только чтение).</p>
            <p>
              Аккаунт добавляется из бандла сессии (<span className="font-mono">.json</span> +{" "}
              <span className="font-mono">.session</span>) — listener подхватит его автоматически.
              Новые каналы-источники добавлять не нужно: просто подпишите аккаунт на них в Telegram.
            </p>
          </div>
        }
      >
        <Button size="sm" onClick={() => setAddOpen(true)} className="gap-1.5">
          <Plus size={15} />
          Добавить аккаунт
        </Button>
        <Button variant="outline" size="icon" onClick={load} aria-label="Обновить" title="Обновить">
          <RefreshCw size={15} className={loading ? "animate-spin" : ""} />
        </Button>
      </PageHeader>

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {pageAccounts.map((a) => (
          <div
            key={a.id}
            className="flex flex-col gap-3 rounded-xl border border-border-subtle bg-bg-secondary p-4"
          >
            <div className="flex items-start justify-between gap-2">
              <div className="flex items-center gap-2.5">
                <span className="grid h-9 w-9 place-items-center rounded-lg bg-bg-tertiary text-text-secondary">
                  <UserRound size={18} />
                </span>
                <div>
                  <div className="font-medium text-text-primary">{a.label}</div>
                  <div className="font-mono text-[11px] text-text-tertiary">
                    {a.tg_username ? `@${a.tg_username}` : `ref ${a.account_ref}`}
                  </div>
                </div>
              </div>
              <AccountStatus status={a.status} />
            </div>

            <div className="flex items-center gap-4 text-xs text-text-tertiary">
              <span>
                прокси: <span className="text-text-secondary">{a.use_proxy ? a.proxy_type || "вкл" : "выкл"}</span>
              </span>
              {a.tg_user_id && <span className="font-mono">id {a.tg_user_id}</span>}
            </div>

            {a.last_error && (
              <div className="truncate rounded-md bg-danger/10 px-2 py-1 text-xs text-danger">{a.last_error}</div>
            )}

            <div className="mt-auto flex items-center justify-between pt-1">
              <Button
                variant="ghost"
                size="sm"
                onClick={() => reconnect(a.id)}
                disabled={reconnecting.has(a.id)}
                className="gap-1.5"
              >
                <RefreshCw size={13} className={reconnecting.has(a.id) ? "animate-spin" : ""} />
                Переподключить
              </Button>
              <Button
                variant="ghost"
                size="sm"
                onClick={() => remove(a.id)}
                className="gap-1.5 text-danger hover:bg-danger/10 hover:text-danger"
              >
                <Trash2 size={13} />
                Удалить
              </Button>
            </div>
          </div>
        ))}

        {!loading && accounts.length === 0 && (
          <div className="col-span-full rounded-xl border border-dashed border-border-subtle py-16 text-center text-sm text-text-secondary">
            Нет аккаунтов
          </div>
        )}
      </div>

      {accounts.length > PAGE_SIZES[0] && (
        <Pagination
          page={safePage}
          pageSize={pageSize}
          total={accounts.length}
          onPageChange={setPage}
          onPageSizeChange={(s) => {
            setPageSize(s);
            setPage(0);
          }}
          label="Аккаунтов на странице"
          pageSizeOptions={PAGE_SIZES}
        />
      )}

      <AddAccountDialog
        open={addOpen}
        onClose={() => setAddOpen(false)}
        onAdded={() => load()}
      />
    </div>
  );
}

"use client";

import { useCallback, useEffect, useState } from "react";
import { Check, Loader2, RefreshCw, ShieldCheck, X } from "lucide-react";

import { PageHeader } from "@/components/PageHeader";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { toast } from "@/lib/toast";
import type { WorkspaceApproval } from "@/lib/types";

const STATUS_LABELS: Record<string, string> = {
  pending: "Ждёт решения",
  approved: "Подтверждено",
  denied: "Отклонено",
  expired: "Истекло",
};

const OPERATION_LABELS: Record<string, string> = {
  workspace_exec: "Выполнить команду",
  workspace_write: "Перезаписать файл",
  workspace_delete: "Удалить файл или каталог",
};

export default function WorkspaceApprovalsPage() {
  const [approvals, setApprovals] = useState<WorkspaceApproval[]>([]);
  const [loading, setLoading] = useState(false);
  const [deciding, setDeciding] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setApprovals(await api.listWorkspaceApprovals());
    } catch (error) {
      toast.error(`Не удалось загрузить подтверждения: ${error}`);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const decide = async (approval: WorkspaceApproval, decision: "approve" | "deny") => {
    if (decision === "approve" && !window.confirm("Разрешить агенту выполнить ровно это действие один раз?")) return;
    setDeciding(approval.id);
    try {
      const updated = await api.decideWorkspaceApproval(
        approval.id,
        decision,
        decision === "approve" ? "Подтверждено владельцем в админке" : "Отклонено владельцем в админке",
      );
      setApprovals((current) => current.map((item) => item.id === updated.id ? updated : item));
      toast.success(decision === "approve" ? "Одноразовое действие подтверждено" : "Действие отклонено");
    } catch (error) {
      toast.error(`Не удалось сохранить решение: ${error}`);
    } finally {
      setDeciding(null);
    }
  };

  return (
    <div className="space-y-5">
      <PageHeader
        title="Подтверждения workspace"
        info="Опасные команды, перезапись и удаление выполняются только по одноразовому разрешению, привязанному к точным аргументам."
      >
        <Button variant="outline" size="icon" onClick={load} aria-label="Обновить">
          <RefreshCw size={15} className={loading ? "animate-spin" : ""} />
        </Button>
      </PageHeader>

      {!approvals.length && !loading ? (
        <div className="rounded-xl border border-dashed border-border-subtle py-16 text-center text-sm text-text-secondary">
          Запросов на подтверждение пока нет
        </div>
      ) : (
        <div className="space-y-3 [content-visibility:auto]">
          {approvals.map((approval) => (
            <article key={approval.id} className="rounded-xl border border-border-subtle bg-bg-secondary/40 p-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0">
                  <div className="flex items-center gap-2 text-sm font-medium text-text-primary">
                    <ShieldCheck size={15} className="text-accent" />
                    {OPERATION_LABELS[approval.operation] ?? approval.operation}
                  </div>
                  <p className="mt-1 text-sm text-text-secondary">{approval.summary || "Без пояснения агента"}</p>
                  <p className="mt-1 text-xs text-text-tertiary">
                    {new Date(approval.requested_at).toLocaleString("ru-RU")} · {STATUS_LABELS[approval.status] ?? approval.status}
                  </p>
                </div>
                {approval.status === "pending" ? (
                  <div className="flex gap-2">
                    <Button variant="outline" size="sm" disabled={deciding === approval.id} onClick={() => decide(approval, "deny")}>
                      <X size={13} /> Отклонить
                    </Button>
                    <Button size="sm" disabled={deciding === approval.id} onClick={() => decide(approval, "approve")}>
                      {deciding === approval.id ? <Loader2 size={13} className="animate-spin" /> : <Check size={13} />}
                      Разрешить один раз
                    </Button>
                  </div>
                ) : null}
              </div>
              <pre className="mt-3 max-h-64 overflow-auto rounded-lg border border-border-subtle bg-bg p-3 text-xs leading-relaxed text-text-secondary">
                {JSON.stringify(approval.payload, null, 2)}
              </pre>
              <div className="mt-2 font-mono text-[10px] text-text-tertiary">hash {approval.payload_hash}</div>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}

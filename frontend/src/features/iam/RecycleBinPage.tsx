import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { RotateCcw, Trash2 } from "lucide-react";
import { ApiError, apiRequest } from "@/api/client";
import type { RecycleBinItem } from "@/api/types";
import { StepUpModal } from "@/components/StepUpModal";

export function RecycleBinPage() {
  const qc = useQueryClient();
  const [entityType, setEntityType] = useState("");
  const [notice, setNotice] = useState<string | null>(null);
  const [stepUpOpen, setStepUpOpen] = useState(false);
  const [pendingId, setPendingId] = useState<string | null>(null);

  const { data: items = [] } = useQuery<RecycleBinItem[]>({
    queryKey: ["recycle-bin", entityType],
    queryFn: () => apiRequest<RecycleBinItem[]>(`/iam/recycle-bin?entity_type=${entityType}`),
  });

  const restoreMut = useMutation({
    mutationFn: (id: string) => apiRequest<{ detail: string }>(`/iam/recycle-bin/${id}/restore`, { method: "POST" }),
    onSuccess: (res) => {
      setNotice(res.detail);
      qc.invalidateQueries({ queryKey: ["recycle-bin"] });
    },
  });

  const purgeMut = useMutation({
    mutationFn: (id: string) => apiRequest<{ detail: string }>(`/iam/recycle-bin/${id}`, { method: "DELETE" }),
    onSuccess: (res) => {
      setNotice(res.detail);
      qc.invalidateQueries({ queryKey: ["recycle-bin"] });
    },
    onError: (err, id) => {
      if (err instanceof ApiError && err.status === 403 && err.message.toLowerCase().includes("step-up")) {
        setPendingId(id);
        setStepUpOpen(true);
      }
    },
  });

  return (
    <div className="space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold flex items-center gap-2">
            <Trash2 className="w-6 h-6 text-red-500" /> Recycle Bin
          </h1>
          <p className="text-xs text-slate-500">
            Soft-deleted Customers, Plans, Routers &amp; Staff Users. Restore in 1 click or Step-Up purge permanently.
          </p>
        </div>
        <select value={entityType} onChange={(e) => setEntityType(e.target.value)} className="surface-input rounded-lg px-3 py-2 text-xs">
          <option value="">All Types</option>
          <option value="customer">Customers</option>
          <option value="plan">Packages / Plans</option>
          <option value="router">Routers</option>
          <option value="admin_user">Admin Users</option>
        </select>
      </div>

      {notice && <div className="rounded-lg bg-emerald-500/15 text-emerald-500 px-4 py-2 text-xs font-semibold">{notice}</div>}

      <div className="surface-card rounded-xl overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-blue-600 text-white uppercase tracking-wider">
            <tr>
              <th className="px-4 py-3">Type</th>
              <th className="px-4 py-3">Name / Item</th>
              <th className="px-4 py-3">Deleted By</th>
              <th className="px-4 py-3">Deleted At</th>
              <th className="px-4 py-3 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-500/15">
            {items.length === 0 ? (
              <tr>
                <td colSpan={5} className="px-4 py-8 text-center text-slate-400">Recycle Bin is empty.</td>
              </tr>
            ) : (
              items.map((item) => (
                <tr key={item.id}>
                  <td className="px-4 py-2.5 uppercase font-bold text-[10px]">{item.entity_type}</td>
                  <td className="px-4 py-2.5 font-bold">{item.display_name}</td>
                  <td className="px-4 py-2.5">{item.deleted_by}</td>
                  <td className="px-4 py-2.5">{new Date(item.deleted_at).toLocaleString()}</td>
                  <td className="px-4 py-2.5 text-right space-x-2">
                    <button
                      onClick={() => restoreMut.mutate(item.id)}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-emerald-500/15 text-emerald-500 font-bold"
                    >
                      <RotateCcw className="w-3 h-3" /> Restore
                    </button>
                    <button
                      onClick={() => {
                        if (window.confirm(`Permanently purge '${item.display_name}'?`)) purgeMut.mutate(item.id);
                      }}
                      className="px-2.5 py-1 rounded bg-red-500/15 text-red-500 font-bold"
                    >
                      Purge
                    </button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      <StepUpModal
        open={stepUpOpen}
        onClose={() => setStepUpOpen(false)}
        title="Confirm Permanent Purge"
        onVerified={() => {
          setStepUpOpen(false);
          if (pendingId) purgeMut.mutate(pendingId);
          setPendingId(null);
        }}
      />
    </div>
  );
}

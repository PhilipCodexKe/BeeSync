import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, HardDriveDownload, RefreshCw } from "lucide-react";
import { apiRequest } from "@/api/client";
import type { RouterBackupItem, RouterItem } from "@/api/types";

export function RouterBackupsPage() {
  const qc = useQueryClient();
  const [selectedRouter, setSelectedRouter] = useState("");
  const [notice, setNotice] = useState<string | null>(null);

  const { data: routers = [] } = useQuery<RouterItem[]>({
    queryKey: ["network-routers"],
    queryFn: () => apiRequest<RouterItem[]>("/network/routers"),
  });

  const { data: backups = [] } = useQuery<RouterBackupItem[]>({
    queryKey: ["network-backups"],
    queryFn: () => apiRequest<RouterBackupItem[]>("/network/backups"),
  });

  const triggerMutation = useMutation({
    mutationFn: (routerId: string) =>
      apiRequest<RouterBackupItem>(`/network/backups/routers/${routerId}/trigger`, {
        method: "POST",
      }),
    onSuccess: (b) => {
      setNotice(`Backup job queued (${b.filename}). Retains the 2 most recent snapshots per router.`);
      qc.invalidateQueries({ queryKey: ["network-backups"] });
    },
  });

  const downloadBackup = (b: RouterBackupItem) => {
    const blob = new Blob([b.content_preview || "# Empty backup preview"], { type: "text/plain" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = b.filename;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold flex items-center gap-2">
            <HardDriveDownload className="w-6 h-6 text-blue-500" /> Router Backups
          </h1>
          <p className="text-xs text-slate-500">
            Automated MikroTik <code>.rsc</code> backup vault — retains the 2 most recent snapshots per router on the low-priority bulk queue.
          </p>
        </div>
        <div className="flex items-center gap-2 text-xs">
          <select
            value={selectedRouter}
            onChange={(e) => setSelectedRouter(e.target.value)}
            className="surface-input rounded-lg px-3 py-2"
          >
            <option value="">Select router to backup...</option>
            {routers.map((r) => (
              <option key={r.id} value={r.id}>
                {r.name}
              </option>
            ))}
          </select>
          <button
            disabled={!selectedRouter || triggerMutation.isPending}
            onClick={() => triggerMutation.mutate(selectedRouter)}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white font-bold"
          >
            <RefreshCw className="w-3.5 h-3.5" /> Backup Now
          </button>
        </div>
      </div>

      {notice && <div className="rounded-lg bg-blue-500/15 text-blue-500 px-4 py-2 text-xs font-semibold">{notice}</div>}

      <div className="surface-card rounded-xl overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-blue-600 text-white uppercase tracking-wider">
            <tr>
              <th className="px-4 py-3">Router</th>
              <th className="px-4 py-3">Filename</th>
              <th className="px-4 py-3">Size</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3">Created</th>
              <th className="px-4 py-3 text-right">Download</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-500/15">
            {backups.length === 0 ? (
              <tr>
                <td colSpan={6} className="px-4 py-8 text-center text-slate-400">
                  No backups captured yet.
                </td>
              </tr>
            ) : (
              backups.map((b) => (
                <tr key={b.id} className="hover:bg-blue-500/5">
                  <td className="px-4 py-3 font-bold">{b.router_name}</td>
                  <td className="px-4 py-3 font-mono">{b.filename}</td>
                  <td className="px-4 py-3 font-mono">{b.size_bytes} B</td>
                  <td className="px-4 py-3 uppercase font-bold text-[10px]">{b.status}</td>
                  <td className="px-4 py-3">{new Date(b.created_at).toLocaleString()}</td>
                  <td className="px-4 py-3 text-right">
                    <button
                      disabled={b.status !== "synced"}
                      onClick={() => downloadBackup(b)}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-emerald-500/15 text-emerald-500 font-bold disabled:opacity-40"
                    >
                      <Download className="w-3 h-3" /> .rsc
                    </button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { LogOut, RefreshCw, ShieldAlert } from "lucide-react";
import { apiRequest } from "@/api/client";
import type { SessionItem } from "@/api/types";

export function SessionsPage() {
  const qc = useQueryClient();
  const { data: sessions = [], isLoading, refetch } = useQuery<SessionItem[]>({
    queryKey: ["iam-sessions"],
    queryFn: () => apiRequest<SessionItem[]>("/iam/sessions"),
  });

  const revokeOne = useMutation({
    mutationFn: (id: string) => apiRequest(`/iam/sessions/${id}`, { method: "DELETE" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["iam-sessions"] }),
  });

  const logoutOthers = useMutation({
    mutationFn: () => apiRequest("/iam/sessions/logout-others", { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["iam-sessions"] }),
  });

  return (
    <div className="space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold">Active Sessions</h1>
          <p className="text-xs text-slate-500">
            Every authenticated device inside this tenant workspace. Revoked sessions terminate immediately.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => void refetch()}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg surface-card text-xs font-bold"
          >
            <RefreshCw className="w-3.5 h-3.5" /> Refresh
          </button>
          <button
            onClick={() => logoutOthers.mutate()}
            disabled={logoutOthers.isPending}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-red-600 hover:bg-red-500 text-white text-xs font-bold"
          >
            <ShieldAlert className="w-3.5 h-3.5" /> Log Out All Others
          </button>
        </div>
      </div>

      <div className="surface-card rounded-xl overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-blue-600 text-white uppercase tracking-wider">
            <tr>
              <th className="px-4 py-3">Session</th>
              <th className="px-4 py-3">Username</th>
              <th className="px-4 py-3">IP Address</th>
              <th className="px-4 py-3">Device / Browser</th>
              <th className="px-4 py-3">Last Activity</th>
              <th className="px-4 py-3 text-right">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-500/15">
            {isLoading ? (
              <tr>
                <td colSpan={6} className="px-4 py-8 text-center text-slate-400">
                  Loading active sessions...
                </td>
              </tr>
            ) : (
              sessions.map((s) => (
                <tr key={s.id} className="hover:bg-blue-500/5">
                  <td className="px-4 py-3 font-mono">{s.session_prefix}…</td>
                  <td className="px-4 py-3 font-bold">{s.username}</td>
                  <td className="px-4 py-3 font-mono">{s.ip_address || "—"}</td>
                  <td className="px-4 py-3 max-w-xs truncate text-slate-400" title={s.user_agent}>
                    {s.user_agent || "Unknown"}
                  </td>
                  <td className="px-4 py-3">{new Date(s.last_seen_at).toLocaleString()}</td>
                  <td className="px-4 py-3 text-right">
                    {s.is_current ? (
                      <span className="px-2.5 py-1 rounded-full bg-emerald-500/15 text-emerald-500 font-bold">
                        Current Device
                      </span>
                    ) : (
                      <button
                        onClick={() => revokeOne.mutate(s.id)}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-red-500/15 text-red-500 font-semibold hover:bg-red-500/25"
                      >
                        <LogOut className="w-3 h-3" /> Log Out
                      </button>
                    )}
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

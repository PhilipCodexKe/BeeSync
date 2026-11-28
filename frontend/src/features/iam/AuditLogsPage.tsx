import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Search } from "lucide-react";
import { apiRequest } from "@/api/client";
import type { AuditLogPage } from "@/api/types";

export function AuditLogsPage() {
  const [search, setSearch] = useState("");
  const [cursor, setCursor] = useState("");

  const { data, isLoading } = useQuery<AuditLogPage>({
    queryKey: ["iam-audit-logs", search, cursor],
    queryFn: () =>
      apiRequest<AuditLogPage>(
        `/iam/audit-logs?search=${encodeURIComponent(search)}&cursor=${encodeURIComponent(cursor)}&limit=50`
      ),
  });

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-extrabold">Immutable Audit Log</h1>
        <p className="text-xs text-slate-500">
          Append-only tenant-isolated security trail ({data?.total_count ?? 0} total events).
        </p>
      </div>

      <div className="surface-card rounded-xl p-3 flex items-center gap-2">
        <Search className="w-4 h-4 text-slate-400" />
        <input
          type="text"
          value={search}
          onChange={(e) => {
            setSearch(e.target.value);
            setCursor("");
          }}
          placeholder="Search actor, action (e.g. auth.login), or target ID..."
          className="bg-transparent text-sm flex-1 focus:outline-none"
        />
      </div>

      <div className="surface-card rounded-xl overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-blue-600 text-white uppercase tracking-wider">
            <tr>
              <th className="px-4 py-3">Timestamp</th>
              <th className="px-4 py-3">Actor</th>
              <th className="px-4 py-3">Action</th>
              <th className="px-4 py-3">Target</th>
              <th className="px-4 py-3">IP Address</th>
              <th className="px-4 py-3">Details</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-500/15">
            {isLoading ? (
              <tr>
                <td colSpan={6} className="px-4 py-8 text-center text-slate-400">
                  Loading audit logs...
                </td>
              </tr>
            ) : (data?.items || []).length === 0 ? (
              <tr>
                <td colSpan={6} className="px-4 py-8 text-center text-slate-400">
                  No audit events match your filter.
                </td>
              </tr>
            ) : (
              data!.items.map((row) => (
                <tr key={row.id} className="hover:bg-blue-500/5">
                  <td className="px-4 py-2.5 whitespace-nowrap">
                    {new Date(row.created_at).toLocaleString()}
                  </td>
                  <td className="px-4 py-2.5 font-bold">{row.actor_username}</td>
                  <td className="px-4 py-2.5">
                    <span className="px-2 py-0.5 rounded bg-blue-500/15 text-blue-500 font-mono font-semibold">
                      {row.action}
                    </span>
                  </td>
                  <td className="px-4 py-2.5 font-mono text-slate-400">
                    {row.target_type ? `${row.target_type}:${row.target_id.slice(0, 12)}` : "—"}
                  </td>
                  <td className="px-4 py-2.5 font-mono">{row.ip_address || "—"}</td>
                  <td className="px-4 py-2.5 font-mono text-[11px] text-slate-400 max-w-xs truncate">
                    {Object.keys(row.diff).length ? JSON.stringify(row.diff) : "—"}
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {data?.next_cursor && (
        <div className="flex justify-end">
          <button
            onClick={() => setCursor(data.next_cursor || "")}
            className="px-4 py-2 rounded-lg bg-blue-600 text-white text-xs font-bold"
          >
            Load Older Events →
          </button>
        </div>
      )}
    </div>
  );
}

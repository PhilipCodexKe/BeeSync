import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowDownToLine,
  ArrowUpFromLine,
  BarChart3,
  Download,
  Gauge,
  Search,
  TrendingDown,
  TrendingUp,
  Users,
} from "lucide-react";
import { apiRequest } from "@/api/client";
import type { DataUsageSummary, RouterItem } from "@/api/types";

type Period = "daily" | "weekly" | "monthly";
type SortMode = "highest" | "download" | "upload" | "lowest" | "username";

function formatBytes(bytes: number): string {
  if (!bytes || bytes <= 0) return "0 B";
  const units = ["B", "KB", "MB", "GB", "TB"];
  let val = bytes;
  let i = 0;
  while (val >= 1024 && i < units.length - 1) {
    val /= 1024;
    i += 1;
  }
  return `${val >= 100 || i === 0 ? val.toFixed(0) : val.toFixed(2)} ${units[i]}`;
}

export function DataUsagePage() {
  const [period, setPeriod] = useState<Period>("daily");
  const [dateStr, setDateStr] = useState(() => new Date().toISOString().slice(0, 10));
  const [routerId, setRouterId] = useState("");
  const [serviceType, setServiceType] = useState("");
  const [search, setSearch] = useState("");
  const [sort, setSort] = useState<SortMode>("highest");

  const qs = new URLSearchParams({
    period,
    date_str: dateStr,
    router_id: routerId,
    service_type: serviceType,
    search: search.trim(),
    sort,
  }).toString();

  const { data, isLoading } = useQuery<DataUsageSummary>({
    queryKey: ["billing-data-usage", qs],
    queryFn: () => apiRequest<DataUsageSummary>(`/billing/data-usage?${qs}`),
  });

  const { data: routers = [] } = useQuery<RouterItem[]>({
    queryKey: ["network-routers"],
    queryFn: () => apiRequest<RouterItem[]>("/network/routers"),
  });

  const totalBytes = data?.total_bytes ?? 0;
  const uploadBytes = data?.total_upload_bytes ?? 0;
  const downloadBytes = data?.total_download_bytes ?? 0;
  const dlPct = totalBytes > 0 ? Math.round((downloadBytes / totalBytes) * 100) : 0;
  const ulPct = totalBytes > 0 ? 100 - dlPct : 0;
  const topUsers = data?.top_users ?? [];
  const maxTop = topUsers[0]?.total_bytes || 1;
  const rows = data?.rows ?? [];

  const comparisonLabel =
    period === "daily" ? "vs yesterday" : period === "weekly" ? "vs prev 7d" : "vs prev month";

  return (
    <div className="space-y-4">
      {/* Header + Period Switcher */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold flex items-center gap-2">
            <BarChart3 className="w-6 h-6 text-blue-500" /> Data Usage
          </h1>
          <p className="text-xs text-slate-500">
            Subscriber bandwidth analytics &bull; Top heavy users &bull; FUP monitoring
            {data ? ` (${data.start_date} → ${data.end_date})` : ""}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <div className="inline-flex rounded-lg surface-card p-1 font-bold">
            {(["daily", "weekly", "monthly"] as const).map((p) => (
              <button
                key={p}
                onClick={() => setPeriod(p)}
                className={`px-3 py-1.5 rounded-md capitalize transition ${
                  period === p ? "bg-blue-600 text-white" : "hover:bg-slate-500/10"
                }`}
              >
                {p}
              </button>
            ))}
          </div>
          <input
            type="date"
            value={dateStr}
            onChange={(e) => setDateStr(e.target.value)}
            className="surface-input rounded-lg px-2.5 py-1.5 font-mono"
          />
          <a
            href={`/api/billing/data-usage/export-csv?${qs}`}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white font-bold"
          >
            <Download className="w-3.5 h-3.5" /> CSV
          </a>
        </div>
      </div>

      {/* 5 Minimalist KPI Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-5 gap-3 text-xs">
        <div className="surface-card rounded-xl p-4">
          <div className="flex items-center justify-between text-slate-400 font-semibold">
            <span>Total Usage</span>
            <Gauge className="w-4 h-4 text-blue-500" />
          </div>
          <div className="text-xl font-extrabold font-mono mt-1.5">{formatBytes(totalBytes)}</div>
          {data?.delta_pct !== null && data?.delta_pct !== undefined && (
            <div
              className={`mt-1 inline-flex items-center gap-1 text-[11px] font-bold ${
                data.delta_pct >= 0 ? "text-emerald-400" : "text-amber-400"
              }`}
            >
              {data.delta_pct >= 0 ? <TrendingUp className="w-3 h-3" /> : <TrendingDown className="w-3 h-3" />}
              {data.delta_pct >= 0 ? `+${data.delta_pct}%` : `${data.delta_pct}%`} {comparisonLabel}
            </div>
          )}
        </div>

        <div className="surface-card rounded-xl p-4">
          <div className="flex items-center justify-between text-slate-400 font-semibold">
            <span>Download</span>
            <ArrowDownToLine className="w-4 h-4 text-emerald-500" />
          </div>
          <div className="text-xl font-extrabold font-mono mt-1.5 text-emerald-400">
            {formatBytes(downloadBytes)}
          </div>
          <div className="text-[11px] text-slate-500 mt-1">{dlPct}% of traffic</div>
        </div>

        <div className="surface-card rounded-xl p-4">
          <div className="flex items-center justify-between text-slate-400 font-semibold">
            <span>Upload</span>
            <ArrowUpFromLine className="w-4 h-4 text-indigo-400" />
          </div>
          <div className="text-xl font-extrabold font-mono mt-1.5 text-indigo-400">
            {formatBytes(uploadBytes)}
          </div>
          <div className="text-[11px] text-slate-500 mt-1">{ulPct}% of traffic</div>
        </div>

        <div className="surface-card rounded-xl p-4">
          <div className="flex items-center justify-between text-slate-400 font-semibold">
            <span>Active Users</span>
            <Users className="w-4 h-4 text-sky-400" />
          </div>
          <div className="text-xl font-extrabold font-mono mt-1.5">{data?.active_users ?? 0}</div>
          <div className="text-[11px] text-slate-500 mt-1">With traffic in period</div>
        </div>

        <div className="surface-card rounded-xl p-4 col-span-2 lg:col-span-1">
          <div className="flex items-center justify-between text-slate-400 font-semibold">
            <span>Avg / User</span>
            <BarChart3 className="w-4 h-4 text-amber-400" />
          </div>
          <div className="text-xl font-extrabold font-mono mt-1.5">
            {formatBytes(data?.avg_bytes_per_user ?? 0)}
          </div>
          <div className="text-[11px] text-slate-500 mt-1">Mean consumption</div>
        </div>
      </div>

      {/* Visual Panel: Top 10 Heavy Users + Upload/Download Ratio */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className="lg:col-span-8 surface-card rounded-xl p-4 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-extrabold">Top 10 Heavy Users</h2>
            <span className="text-[11px] text-slate-400">Ranked by total data</span>
          </div>
          {topUsers.length === 0 ? (
            <div className="py-8 text-center text-xs text-slate-400">
              No bandwidth accounting records for this period yet. Usage populates automatically as router/RADIUS accounting reports arrive.
            </div>
          ) : (
            <div className="space-y-2 text-xs">
              {topUsers.map((u, idx) => {
                const pct = Math.max(4, Math.round((u.total_bytes / maxTop) * 100));
                return (
                  <div key={u.customer_id} className="space-y-1">
                    <div className="flex items-center justify-between">
                      <span className="font-bold truncate">
                        <span className="text-slate-400 mr-1.5">#{idx + 1}</span>
                        {u.username}{" "}
                        <span className="text-slate-400 font-normal">({u.full_name})</span>
                      </span>
                      <span className="font-mono font-bold text-blue-400 shrink-0 ml-2">
                        {formatBytes(u.total_bytes)}
                      </span>
                    </div>
                    <div className="h-2 rounded-full bg-slate-500/15 overflow-hidden">
                      <div
                        className={`h-full rounded-full ${u.fup_triggered ? "bg-amber-500" : "bg-blue-600"}`}
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        <div className="lg:col-span-4 surface-card rounded-xl p-4 flex flex-col justify-between space-y-4">
          <div>
            <h2 className="text-sm font-extrabold">Download vs Upload Split</h2>
            <p className="text-[11px] text-slate-400 mt-0.5">
              Healthy ISP traffic is typically 75–90% download. Unusually high upload can indicate P2P or compromised CPEs.
            </p>
          </div>
          <div className="space-y-3 text-xs">
            <div className="h-4 rounded-full bg-slate-500/15 overflow-hidden flex">
              <div className="bg-emerald-500 h-full" style={{ width: `${dlPct}%` }} />
              <div className="bg-indigo-500 h-full" style={{ width: `${ulPct}%` }} />
            </div>
            <div className="flex items-center justify-between">
              <span className="inline-flex items-center gap-1.5 font-bold text-emerald-400">
                <span className="w-2.5 h-2.5 rounded-full bg-emerald-500" />
                Download: {dlPct}% ({formatBytes(downloadBytes)})
              </span>
            </div>
            <div className="flex items-center justify-between">
              <span className="inline-flex items-center gap-1.5 font-bold text-indigo-400">
                <span className="w-2.5 h-2.5 rounded-full bg-indigo-500" />
                Upload: {ulPct}% ({formatBytes(uploadBytes)})
              </span>
            </div>
          </div>
        </div>
      </div>

      {/* Filters & Sort Pills */}
      <div className="surface-card rounded-xl p-3 flex flex-wrap items-center gap-2 text-xs">
        <div className="flex items-center gap-1.5 flex-1 min-w-[200px] surface-input rounded-lg px-2.5 py-1.5">
          <Search className="w-3.5 h-3.5 text-slate-400" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search username, full name, or phone..."
            className="bg-transparent flex-1 focus:outline-none"
          />
        </div>

        <select
          value={routerId}
          onChange={(e) => setRouterId(e.target.value)}
          className="surface-input rounded-lg px-2.5 py-1.5"
        >
          <option value="">All Routers</option>
          {routers.map((r) => (
            <option key={r.id} value={r.id}>
              {r.name}
            </option>
          ))}
        </select>

        <select
          value={serviceType}
          onChange={(e) => setServiceType(e.target.value)}
          className="surface-input rounded-lg px-2.5 py-1.5"
        >
          <option value="">All Types</option>
          <option value="pppoe">PPPoE</option>
          <option value="hotspot">Hotspot</option>
          <option value="static">Static IP</option>
        </select>

        <div className="flex flex-wrap gap-1">
          {[
            { key: "highest" as const, label: "Highest" },
            { key: "download" as const, label: "Top DL" },
            { key: "upload" as const, label: "Top UL" },
            { key: "lowest" as const, label: "Lowest" },
            { key: "username" as const, label: "A–Z" },
          ].map((s) => (
            <button
              key={s.key}
              onClick={() => setSort(s.key)}
              className={`px-2.5 py-1.5 rounded-lg font-bold transition ${
                sort === s.key ? "bg-blue-600 text-white" : "surface-input hover:border-blue-500"
              }`}
            >
              {s.label}
            </button>
          ))}
        </div>
      </div>

      {/* Subscriber Usage Table */}
      <div className="surface-card rounded-xl overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-blue-600 text-white uppercase tracking-wider">
            <tr>
              <th className="px-4 py-3">#</th>
              <th className="px-4 py-3">User</th>
              <th className="px-4 py-3">Router / Type</th>
              <th className="px-4 py-3">Plan</th>
              <th className="px-4 py-3 text-right">Upload</th>
              <th className="px-4 py-3 text-right">Download</th>
              <th className="px-4 py-3 text-right">Total</th>
              <th className="px-4 py-3">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-500/15">
            {isLoading ? (
              <tr>
                <td colSpan={8} className="px-4 py-8 text-center text-slate-400">
                  Loading usage analytics...
                </td>
              </tr>
            ) : rows.length === 0 ? (
              <tr>
                <td colSpan={8} className="px-4 py-10 text-center text-slate-400">
                  No data usage recorded for this filter.
                </td>
              </tr>
            ) : (
              rows.map((r, i) => (
                <tr key={r.customer_id} className="hover:bg-blue-500/5">
                  <td className="px-4 py-2.5 font-mono text-slate-400">{i + 1}</td>
                  <td className="px-4 py-2.5">
                    <div className="font-bold">{r.username}</div>
                    <div className="text-[11px] text-slate-400">{r.full_name}</div>
                  </td>
                  <td className="px-4 py-2.5">
                    <div>{r.router_name || "—"}</div>
                    <div className="text-[10px] uppercase font-bold text-slate-400">{r.service_type}</div>
                  </td>
                  <td className="px-4 py-2.5">{r.plan_name || "—"}</td>
                  <td className="px-4 py-2.5 text-right font-mono text-indigo-400">
                    {formatBytes(r.upload_bytes)}
                  </td>
                  <td className="px-4 py-2.5 text-right font-mono text-emerald-400">
                    {formatBytes(r.download_bytes)}
                  </td>
                  <td className="px-4 py-2.5 text-right font-mono font-extrabold">
                    {formatBytes(r.total_bytes)}
                  </td>
                  <td className="px-4 py-2.5 space-x-1">
                    <span
                      className={`px-2 py-0.5 rounded-full text-[10px] font-bold uppercase ${
                        r.is_online
                          ? "bg-emerald-500/15 text-emerald-400"
                          : r.status === "expired"
                            ? "bg-red-500/15 text-red-400"
                            : "bg-blue-500/15 text-blue-400"
                      }`}
                    >
                      {r.is_online ? "Online" : r.status}
                    </span>
                    {r.fup_triggered && (
                      <span className="px-2 py-0.5 rounded-full text-[10px] font-bold uppercase bg-amber-500/15 text-amber-400">
                        FUP
                      </span>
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

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, RefreshCw, Trash2 } from "lucide-react";
import { ApiError, apiRequest } from "@/api/client";
import type { IpPoolItem, RouterItem } from "@/api/types";

export function IpPoolsPage() {
  const qc = useQueryClient();
  const [routerId, setRouterId] = useState("");
  const [name, setName] = useState("");
  const [rangeIp, setRangeIp] = useState("");
  const [poolType, setPoolType] = useState("pppoe_active");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const { data: routers = [] } = useQuery<RouterItem[]>({
    queryKey: ["network-routers"],
    queryFn: () => apiRequest<RouterItem[]>("/network/routers"),
  });

  const { data: pools = [], isLoading } = useQuery<IpPoolItem[]>({
    queryKey: ["network-pools"],
    queryFn: () => apiRequest<IpPoolItem[]>("/network/pools"),
  });

  const createPool = useMutation({
    mutationFn: () =>
      apiRequest<IpPoolItem>("/network/pools", {
        method: "POST",
        body: JSON.stringify({ router_id: routerId, name, range_ip: rangeIp, pool_type: poolType }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["network-pools"] });
      setName("");
      setRangeIp("");
      setError(null);
      setNotice("IP Pool saved and sync job queued.");
    },
    onError: (err) => setError(err instanceof ApiError ? err.message : "Failed to add pool."),
  });

  const syncAll = useMutation({
    mutationFn: () => apiRequest<{ detail: string }>("/network/pools/sync-all", { method: "POST" }),
    onSuccess: (res) => {
      setNotice(res.detail);
      qc.invalidateQueries({ queryKey: ["network-pools"] });
    },
  });

  const syncOne = useMutation({
    mutationFn: (id: string) => apiRequest<{ detail: string }>(`/network/pools/${id}/sync`, { method: "POST" }),
    onSuccess: (res) => {
      setNotice(res.detail);
      qc.invalidateQueries({ queryKey: ["network-pools"] });
    },
  });

  const delPool = useMutation({
    mutationFn: (id: string) => apiRequest(`/network/pools/${id}`, { method: "DELETE" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["network-pools"] }),
  });

  return (
    <div className="space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold">IP Pools</h1>
          <p className="text-xs text-slate-500">
            Manage MikroTik Hotspot, PPPoE Active, Expired Captive (<code>192.168.178.5-192.168.178.254</code>), and Static IP pools.
          </p>
        </div>
        <button
          onClick={() => syncAll.mutate()}
          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-bold"
        >
          <RefreshCw className="w-3.5 h-3.5" /> Sync All Pools
        </button>
      </div>

      {notice && <div className="rounded-lg bg-blue-500/15 text-blue-500 px-4 py-2 text-xs font-semibold">{notice}</div>}
      {error && <div className="rounded-lg bg-red-500/15 text-red-400 px-4 py-2 text-xs font-semibold">{error}</div>}

      {/* Inline Add Pool Form */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          createPool.mutate();
        }}
        className="surface-card rounded-xl p-4 grid grid-cols-1 sm:grid-cols-5 gap-3 text-xs items-end"
      >
        <div>
          <label className="block font-bold mb-1">Router *</label>
          <select
            required
            value={routerId}
            onChange={(e) => setRouterId(e.target.value)}
            className="w-full surface-input rounded-lg px-3 py-2"
          >
            <option value="">Select Router</option>
            {routers.map((r) => (
              <option key={r.id} value={r.id}>
                {r.name}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label className="block font-bold mb-1">Pool Name *</label>
          <input
            type="text"
            required
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="pppoe_pool_1"
            className="w-full surface-input rounded-lg px-3 py-2"
          />
        </div>
        <div>
          <label className="block font-bold mb-1">IP Range *</label>
          <input
            type="text"
            required
            value={rangeIp}
            onChange={(e) => setRangeIp(e.target.value)}
            placeholder="192.168.88.2-192.168.88.254"
            className="w-full surface-input rounded-lg px-3 py-2 font-mono"
          />
        </div>
        <div>
          <label className="block font-bold mb-1">Pool Type</label>
          <select
            value={poolType}
            onChange={(e) => setPoolType(e.target.value)}
            className="w-full surface-input rounded-lg px-3 py-2"
          >
            <option value="pppoe_active">PPPoE Active</option>
            <option value="pppoe_expired">PPPoE Expired Captive</option>
            <option value="hotspot">Hotspot</option>
            <option value="static">Static IP</option>
          </select>
        </div>
        <button
          type="submit"
          disabled={createPool.isPending}
          className="inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white font-bold"
        >
          <Plus className="w-4 h-4" /> Add Pool
        </button>
      </form>

      {/* Pools Table */}
      <div className="surface-card rounded-xl overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-blue-600 text-white uppercase tracking-wider">
            <tr>
              <th className="px-4 py-3">Pool Name</th>
              <th className="px-4 py-3">Range IP</th>
              <th className="px-4 py-3">Type</th>
              <th className="px-4 py-3">Router</th>
              <th className="px-4 py-3">Sync Status</th>
              <th className="px-4 py-3 text-right">Manage</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-500/15">
            {isLoading ? (
              <tr>
                <td colSpan={6} className="px-4 py-8 text-center text-slate-400">
                  Loading pools...
                </td>
              </tr>
            ) : pools.length === 0 ? (
              <tr>
                <td colSpan={6} className="px-4 py-8 text-center text-slate-400">
                  No IP pools configured yet.
                </td>
              </tr>
            ) : (
              pools.map((p) => (
                <tr key={p.id} className="hover:bg-blue-500/5">
                  <td className="px-4 py-3 font-bold">{p.name}</td>
                  <td className="px-4 py-3 font-mono">{p.range_ip}</td>
                  <td className="px-4 py-3 uppercase text-[11px]">{p.pool_type.replace("_", " ")}</td>
                  <td className="px-4 py-3">{p.router_name}</td>
                  <td className="px-4 py-3">
                    <span
                      className={`px-2 py-0.5 rounded-full font-bold uppercase text-[10px] ${
                        p.sync_status === "synced"
                          ? "bg-emerald-500/15 text-emerald-500"
                          : p.sync_status === "failed"
                          ? "bg-red-500/15 text-red-500"
                          : "bg-amber-500/15 text-amber-500"
                      }`}
                    >
                      {p.sync_status}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-right space-x-2">
                    <button
                      onClick={() => syncOne.mutate(p.id)}
                      className="px-2 py-1 rounded bg-blue-600/15 text-blue-500 font-semibold"
                    >
                      Sync
                    </button>
                    <button
                      onClick={() => delPool.mutate(p.id)}
                      className="p-1.5 rounded bg-red-500/15 text-red-500 align-middle"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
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

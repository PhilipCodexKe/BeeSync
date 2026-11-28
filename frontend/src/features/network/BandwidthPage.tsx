import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Gauge, Plus, Trash2 } from "lucide-react";
import { ApiError, apiRequest } from "@/api/client";
import type { BandwidthProfileItem, PcqPoolItem } from "@/api/types";

export function BandwidthPage() {
  const qc = useQueryClient();
  const [tab, setTab] = useState<"standard" | "pcq">("standard");
  const [error, setError] = useState<string | null>(null);

  // Standard bandwidth form
  const [bwName, setBwName] = useState("");
  const [down, setDown] = useState(10);
  const [up, setUp] = useState(10);
  const [priority, setPriority] = useState(8);
  const [burstEnabled, setBurstEnabled] = useState(false);
  const [burstDown, setBurstDown] = useState("");
  const [burstUp, setBurstUp] = useState("");

  // PCQ pool form
  const [pcqName, setPcqName] = useState("");
  const [pcqDown, setPcqDown] = useState(100);
  const [pcqUp, setPcqUp] = useState(100);

  const { data: profiles = [] } = useQuery<BandwidthProfileItem[]>({
    queryKey: ["network-bw"],
    queryFn: () => apiRequest<BandwidthProfileItem[]>("/network/bandwidth"),
  });

  const { data: pcqPools = [] } = useQuery<PcqPoolItem[]>({
    queryKey: ["network-pcq"],
    queryFn: () => apiRequest<PcqPoolItem[]>("/network/pcq-pools"),
  });

  const addBw = useMutation({
    mutationFn: () =>
      apiRequest<BandwidthProfileItem>("/network/bandwidth", {
        method: "POST",
        body: JSON.stringify({
          name: bwName,
          rate_download: down,
          rate_download_unit: "Mbps",
          rate_upload: up,
          rate_upload_unit: "Mbps",
          priority,
          burst_enabled: burstEnabled,
          burst_limit_down: burstDown,
          burst_limit_up: burstUp,
        }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["network-bw"] });
      setBwName("");
      setError(null);
    },
    onError: (err) => setError(err instanceof ApiError ? err.message : "Failed to create profile."),
  });

  const delBw = useMutation({
    mutationFn: (id: string) => apiRequest(`/network/bandwidth/${id}`, { method: "DELETE" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["network-bw"] }),
  });

  const addPcq = useMutation({
    mutationFn: () =>
      apiRequest<PcqPoolItem>("/network/pcq-pools", {
        method: "POST",
        body: JSON.stringify({
          name: pcqName,
          shared_download: pcqDown,
          shared_download_unit: "Mbps",
          shared_upload: pcqUp,
          shared_upload_unit: "Mbps",
        }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["network-pcq"] });
      setPcqName("");
      setError(null);
    },
    onError: (err) => setError(err instanceof ApiError ? err.message : "Failed to create PCQ pool."),
  });

  const delPcq = useMutation({
    mutationFn: (id: string) => apiRequest(`/network/pcq-pools/${id}`, { method: "DELETE" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["network-pcq"] }),
  });

  return (
    <div className="space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold flex items-center gap-2">
            <Gauge className="w-6 h-6 text-blue-500" /> Bandwidth &amp; PCQ Fair Sharing
          </h1>
          <p className="text-xs text-slate-500">
            Define per-user download/upload rate limits, burst thresholds, QoS priority (1–8), and shared PCQ pools.
          </p>
        </div>
        <div className="flex rounded-lg surface-card p-1 text-xs font-bold">
          <button
            onClick={() => setTab("standard")}
            className={`px-3 py-1.5 rounded-md ${tab === "standard" ? "bg-blue-600 text-white" : ""}`}
          >
            Bandwidth Plans ({profiles.length})
          </button>
          <button
            onClick={() => setTab("pcq")}
            className={`px-3 py-1.5 rounded-md ${tab === "pcq" ? "bg-blue-600 text-white" : ""}`}
          >
            Advanced PCQ ({pcqPools.length})
          </button>
        </div>
      </div>

      {error && <div className="rounded-lg bg-red-500/15 text-red-400 px-4 py-2 text-xs font-semibold">{error}</div>}

      {tab === "standard" ? (
        <>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              addBw.mutate();
            }}
            className="surface-card rounded-xl p-4 space-y-3 text-xs"
          >
            <div className="grid grid-cols-1 sm:grid-cols-5 gap-3 items-end">
              <div>
                <label className="block font-bold mb-1">Profile Name *</label>
                <input
                  type="text"
                  required
                  value={bwName}
                  onChange={(e) => setBwName(e.target.value)}
                  placeholder="Home-15M"
                  className="w-full surface-input rounded-lg px-3 py-2"
                />
              </div>
              <div>
                <label className="block font-bold mb-1">Download (Mbps)</label>
                <input
                  type="number"
                  min={1}
                  value={down}
                  onChange={(e) => setDown(Number(e.target.value))}
                  className="w-full surface-input rounded-lg px-3 py-2 font-mono"
                />
              </div>
              <div>
                <label className="block font-bold mb-1">Upload (Mbps)</label>
                <input
                  type="number"
                  min={1}
                  value={up}
                  onChange={(e) => setUp(Number(e.target.value))}
                  className="w-full surface-input rounded-lg px-3 py-2 font-mono"
                />
              </div>
              <div>
                <label className="block font-bold mb-1">QoS Priority (1–8)</label>
                <input
                  type="number"
                  min={1}
                  max={8}
                  value={priority}
                  onChange={(e) => setPriority(Number(e.target.value))}
                  className="w-full surface-input rounded-lg px-3 py-2 font-mono"
                />
              </div>
              <button
                type="submit"
                className="inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-lg bg-blue-600 text-white font-bold"
              >
                <Plus className="w-4 h-4" /> Add Profile
              </button>
            </div>
            <label className="inline-flex items-center gap-2 cursor-pointer font-semibold">
              <input
                type="checkbox"
                checked={burstEnabled}
                onChange={(e) => setBurstEnabled(e.target.checked)}
              />
              Enable MikroTik Burst (optional)
            </label>
            {burstEnabled && (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1">
                <input
                  type="text"
                  value={burstDown}
                  onChange={(e) => setBurstDown(e.target.value)}
                  placeholder="Burst Limit Down (e.g. 25M)"
                  className="surface-input rounded-lg px-3 py-2 font-mono"
                />
                <input
                  type="text"
                  value={burstUp}
                  onChange={(e) => setBurstUp(e.target.value)}
                  placeholder="Burst Limit Up (e.g. 15M)"
                  className="surface-input rounded-lg px-3 py-2 font-mono"
                />
              </div>
            )}
          </form>

          <div className="surface-card rounded-xl overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-blue-600 text-white uppercase tracking-wider">
                <tr>
                  <th className="px-4 py-3">Name</th>
                  <th className="px-4 py-3">Rate (Down / Up)</th>
                  <th className="px-4 py-3">Burst</th>
                  <th className="px-4 py-3">QoS Priority</th>
                  <th className="px-4 py-3 text-right">Manage</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-500/15">
                {profiles.map((b) => (
                  <tr key={b.id} className="hover:bg-blue-500/5">
                    <td className="px-4 py-3 font-bold">{b.name}</td>
                    <td className="px-4 py-3 font-mono">
                      {b.rate_download} {b.rate_download_unit} / {b.rate_upload} {b.rate_upload_unit}
                    </td>
                    <td className="px-4 py-3 font-mono text-slate-400">
                      {b.burst_enabled ? `${b.burst_limit_down || "—"} / ${b.burst_limit_up || "—"}` : "Off"}
                    </td>
                    <td className="px-4 py-3">P{b.priority}</td>
                    <td className="px-4 py-3 text-right">
                      <button
                        onClick={() => delBw.mutate(b.id)}
                        className="p-1.5 rounded bg-red-500/15 text-red-500"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      ) : (
        <>
          <div className="rounded-xl bg-amber-500/10 border border-amber-500/30 p-3.5 text-xs flex items-start gap-2.5 text-amber-500">
            <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
            <span>
              <strong>Hardware Advisory:</strong> PCQ fair-sharing pools are designed for high-density routers (100+ concurrent users). Avoid enabling PCQ on low-CPU boards such as <code>hAP lite</code>, <code>RB951</code>, or <code>RB2011</code>.
            </span>
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              addPcq.mutate();
            }}
            className="surface-card rounded-xl p-4 grid grid-cols-1 sm:grid-cols-4 gap-3 text-xs items-end"
          >
            <div>
              <label className="block font-bold mb-1">PCQ Pool Name *</label>
              <input
                type="text"
                required
                value={pcqName}
                onChange={(e) => setPcqName(e.target.value)}
                placeholder="Premium-100M-Pool"
                className="w-full surface-input rounded-lg px-3 py-2"
              />
            </div>
            <div>
              <label className="block font-bold mb-1">Shared Download (Mbps)</label>
              <input
                type="number"
                min={1}
                value={pcqDown}
                onChange={(e) => setPcqDown(Number(e.target.value))}
                className="w-full surface-input rounded-lg px-3 py-2 font-mono"
              />
            </div>
            <div>
              <label className="block font-bold mb-1">Shared Upload (Mbps)</label>
              <input
                type="number"
                min={1}
                value={pcqUp}
                onChange={(e) => setPcqUp(Number(e.target.value))}
                className="w-full surface-input rounded-lg px-3 py-2 font-mono"
              />
            </div>
            <button
              type="submit"
              className="inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-lg bg-blue-600 text-white font-bold"
            >
              <Plus className="w-4 h-4" /> Add PCQ Pool
            </button>
          </form>

          <div className="surface-card rounded-xl overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-blue-600 text-white uppercase tracking-wider">
                <tr>
                  <th className="px-4 py-3">Pool Name</th>
                  <th className="px-4 py-3">Shared Capacity (Down / Up)</th>
                  <th className="px-4 py-3 text-right">Manage</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-500/15">
                {pcqPools.map((p) => (
                  <tr key={p.id} className="hover:bg-blue-500/5">
                    <td className="px-4 py-3 font-bold">{p.name}</td>
                    <td className="px-4 py-3 font-mono">
                      {p.shared_download} {p.shared_download_unit} / {p.shared_upload} {p.shared_upload_unit}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <button
                        onClick={() => delPcq.mutate(p.id)}
                        className="p-1.5 rounded bg-red-500/15 text-red-500"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Link2, Plus, Trash2, Tv, XCircle } from "lucide-react";
import { ApiError, apiRequest } from "@/api/client";
import type { DiagnosticCheckItem, IpBindingItem, RouterItem } from "@/api/types";

export function BindingsPage() {
  const qc = useQueryClient();
  const [routerId, setRouterId] = useState("");
  const [deviceName, setDeviceName] = useState("");
  const [mac, setMac] = useState("");
  const [downRate, setDownRate] = useState("2M");
  const [upRate, setUpRate] = useState("2M");
  const [error, setError] = useState<string | null>(null);

  const [trRouterId, setTrRouterId] = useState("");
  const [trMac, setTrMac] = useState("");
  const [checks, setChecks] = useState<DiagnosticCheckItem[]>([]);

  const { data: routers = [] } = useQuery<RouterItem[]>({
    queryKey: ["network-routers"],
    queryFn: () => apiRequest<RouterItem[]>("/network/routers"),
  });

  const { data: bindings = [] } = useQuery<IpBindingItem[]>({
    queryKey: ["growth-bindings"],
    queryFn: () => apiRequest<IpBindingItem[]>("/growth/bindings"),
  });

  const addBind = useMutation({
    mutationFn: () =>
      apiRequest("/growth/bindings", {
        method: "POST",
        body: JSON.stringify({
          router_id: routerId,
          device_name: deviceName,
          mac_address: mac,
          download_rate: downRate,
          upload_rate: upRate,
        }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["growth-bindings"] });
      setDeviceName("");
      setMac("");
      setError(null);
    },
    onError: (err) => setError(err instanceof ApiError ? err.message : "Failed to bind device."),
  });

  const delBind = useMutation({
    mutationFn: (id: string) => apiRequest(`/growth/bindings/${id}`, { method: "DELETE" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["growth-bindings"] }),
  });

  const troubleshoot = useMutation({
    mutationFn: () =>
      apiRequest<DiagnosticCheckItem[]>("/growth/bindings/troubleshoot", {
        method: "POST",
        body: JSON.stringify({ router_id: trRouterId, mac_address: trMac }),
      }),
    onSuccess: (res) => setChecks(res),
  });

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-extrabold flex items-center gap-2">
          <Link2 className="w-6 h-6 text-blue-500" /> Hotspot IP &amp; Smart TV Binding
        </h1>
        <p className="text-xs text-slate-500">
          Bypass Hotspot login screens for Smart TVs, consoles &amp; IoT devices with Simple Queue speed limits + 4-Check Troubleshooter.
        </p>
      </div>

      {error && <div className="rounded-lg bg-red-500/15 text-red-400 px-4 py-2 text-xs font-semibold">{error}</div>}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 text-xs">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            addBind.mutate();
          }}
          className="surface-card rounded-xl p-4 space-y-3"
        >
          <div className="font-bold text-sm">Bind a Device / Smart TV</div>
          <div className="grid grid-cols-2 gap-2.5">
            <select required value={routerId} onChange={(e) => setRouterId(e.target.value)} className="surface-input rounded-lg px-3 py-2">
              <option value="">Select Router *</option>
              {routers.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
            </select>
            <input value={deviceName} onChange={(e) => setDeviceName(e.target.value)} placeholder="Device Name (e.g. Living Room TV)" className="surface-input rounded-lg px-3 py-2" />
            <input required value={mac} onChange={(e) => setMac(e.target.value)} placeholder="MAC AA:BB:CC:DD:EE:FF *" className="col-span-2 surface-input rounded-lg px-3 py-2 font-mono" />
            <input value={downRate} onChange={(e) => setDownRate(e.target.value)} placeholder="Download (e.g. 2M)" className="surface-input rounded-lg px-3 py-2 font-mono" />
            <input value={upRate} onChange={(e) => setUpRate(e.target.value)} placeholder="Upload (e.g. 2M)" className="surface-input rounded-lg px-3 py-2 font-mono" />
          </div>
          <button type="submit" className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-blue-600 text-white font-bold">
            <Plus className="w-4 h-4" /> Add IP Binding
          </button>
        </form>

        {/* 4-Check Troubleshooter */}
        <div className="surface-card rounded-xl p-4 space-y-3">
          <div className="font-bold text-sm flex items-center gap-2">
            <Tv className="w-4 h-4 text-purple-500" /> 4-Check TV Binding Troubleshooter
          </div>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              troubleshoot.mutate();
            }}
            className="flex gap-2"
          >
            <select required value={trRouterId} onChange={(e) => setTrRouterId(e.target.value)} className="surface-input rounded-lg px-2.5 py-2">
              <option value="">Router</option>
              {routers.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
            </select>
            <input required value={trMac} onChange={(e) => setTrMac(e.target.value)} placeholder="MAC Address" className="flex-1 surface-input rounded-lg px-3 py-2 font-mono" />
            <button type="submit" className="px-4 py-2 rounded-lg bg-purple-600 text-white font-bold">Check</button>
          </form>
          {checks.length > 0 && (
            <div className="space-y-1.5 pt-1">
              {checks.map((c) => (
                <div key={c.step} className="flex items-start gap-2 rounded-lg bg-slate-500/10 p-2">
                  {c.passed ? <CheckCircle2 className="w-4 h-4 text-emerald-500 shrink-0" /> : <XCircle className="w-4 h-4 text-red-500 shrink-0" />}
                  <div>
                    <div className="font-bold">{c.step}</div>
                    <div className="text-slate-400">{c.detail}</div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      <div className="surface-card rounded-xl overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-blue-600 text-white uppercase tracking-wider">
            <tr>
              <th className="px-4 py-3">Device</th>
              <th className="px-4 py-3">MAC Address</th>
              <th className="px-4 py-3">Router</th>
              <th className="px-4 py-3">Speed Limit</th>
              <th className="px-4 py-3">Type</th>
              <th className="px-4 py-3 text-right">Manage</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-500/15">
            {bindings.map((b) => (
              <tr key={b.id}>
                <td className="px-4 py-2.5 font-bold">{b.device_name || "Bound Device"}</td>
                <td className="px-4 py-2.5 font-mono">{b.mac_address}</td>
                <td className="px-4 py-2.5">{b.router_name}</td>
                <td className="px-4 py-2.5 font-mono">{b.download_rate} / {b.upload_rate}</td>
                <td className="px-4 py-2.5 uppercase font-bold text-[10px]">{b.binding_type}</td>
                <td className="px-4 py-2.5 text-right">
                  <button onClick={() => delBind.mutate(b.id)} className="p-1.5 rounded bg-red-500/15 text-red-500">
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

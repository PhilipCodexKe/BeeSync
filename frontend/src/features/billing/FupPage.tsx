import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Sliders, Trash2 } from "lucide-react";
import { ApiError, apiRequest } from "@/api/client";
import type { FupItem, PlanItem, RouterItem } from "@/api/types";

export function FupPage() {
  const qc = useQueryClient();
  const [name, setName] = useState("");
  const [routerId, setRouterId] = useState("");
  const [serviceType, setServiceType] = useState("pppoe");
  const [targetPlanId, setTargetPlanId] = useState("");
  const [fallbackPlanId, setFallbackPlanId] = useState("");
  const [limitVal, setLimitVal] = useState(50);
  const [limitUnit, setLimitUnit] = useState("GB");
  const [period, setPeriod] = useState("daily");
  const [error, setError] = useState<string | null>(null);

  const { data: fups = [] } = useQuery<FupItem[]>({
    queryKey: ["billing-fup"],
    queryFn: () => apiRequest<FupItem[]>("/billing/fup-profiles"),
  });
  const { data: routers = [] } = useQuery<RouterItem[]>({
    queryKey: ["network-routers"],
    queryFn: () => apiRequest<RouterItem[]>("/network/routers"),
  });
  const { data: plans = [] } = useQuery<PlanItem[]>({
    queryKey: ["billing-plans-all"],
    queryFn: () => apiRequest<PlanItem[]>("/billing/plans"),
  });

  const addFup = useMutation({
    mutationFn: () =>
      apiRequest<FupItem>("/billing/fup-profiles", {
        method: "POST",
        body: JSON.stringify({
          name,
          router_id: routerId,
          service_type: serviceType,
          target_plan_id: targetPlanId,
          fallback_plan_id: fallbackPlanId,
          data_limit_value: limitVal,
          data_limit_unit: limitUnit,
          limit_period: period,
        }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["billing-fup"] });
      setName("");
      setError(null);
    },
    onError: (err) => setError(err instanceof ApiError ? err.message : "Failed to save FUP rule."),
  });

  const delFup = useMutation({
    mutationFn: (id: string) => apiRequest(`/billing/fup-profiles/${id}`, { method: "DELETE" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["billing-fup"] }),
  });

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-extrabold flex items-center gap-2">
          <Sliders className="w-6 h-6 text-blue-500" /> Fair Usage Policy (FUP)
        </h1>
        <p className="text-xs text-slate-500">
          Automatically throttle subscribers to a lower-speed fallback plan once they exceed their daily, 7-day, or 30-day cap.
        </p>
      </div>

      {error && <div className="rounded-lg bg-red-500/15 text-red-400 px-4 py-2 text-xs font-semibold">{error}</div>}

      <form
        onSubmit={(e) => {
          e.preventDefault();
          addFup.mutate();
        }}
        className="surface-card rounded-xl p-4 grid grid-cols-1 sm:grid-cols-4 gap-3 text-xs items-end"
      >
        <div>
          <label className="block font-bold mb-1">FUP Rule Name *</label>
          <input required value={name} onChange={(e) => setName(e.target.value)} placeholder="Daily 50GB Cap" className="w-full surface-input rounded-lg px-3 py-2" />
        </div>
        <div>
          <label className="block font-bold mb-1">Router *</label>
          <select required value={routerId} onChange={(e) => setRouterId(e.target.value)} className="w-full surface-input rounded-lg px-3 py-2">
            <option value="">Select Router</option>
            {routers.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
          </select>
        </div>
        <div>
          <label className="block font-bold mb-1">Plan Under FUP *</label>
          <select required value={targetPlanId} onChange={(e) => setTargetPlanId(e.target.value)} className="w-full surface-input rounded-lg px-3 py-2">
            <option value="">Select Plan</option>
            {plans.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
          </select>
        </div>
        <div>
          <label className="block font-bold mb-1">Switch To Fallback Plan *</label>
          <select required value={fallbackPlanId} onChange={(e) => setFallbackPlanId(e.target.value)} className="w-full surface-input rounded-lg px-3 py-2">
            <option value="">Select Throttled Plan</option>
            {plans.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
          </select>
        </div>
        <div>
          <label className="block font-bold mb-1">Data Cap *</label>
          <div className="flex gap-1.5">
            <input type="number" min={1} value={limitVal} onChange={(e) => setLimitVal(Number(e.target.value))} className="w-20 surface-input rounded-lg px-2 py-2 font-mono" />
            <select value={limitUnit} onChange={(e) => setLimitUnit(e.target.value)} className="flex-1 surface-input rounded-lg px-2 py-2">
              <option value="MB">MB</option>
              <option value="GB">GB</option>
              <option value="TB">TB</option>
            </select>
          </div>
        </div>
        <div>
          <label className="block font-bold mb-1">Limit Period</label>
          <select value={period} onChange={(e) => setPeriod(e.target.value)} className="w-full surface-input rounded-lg px-3 py-2">
            <option value="daily">Per Day (resets midnight)</option>
            <option value="7d">Per 7 Days</option>
            <option value="30d">Per 30 Days</option>
          </select>
        </div>
        <div>
          <label className="block font-bold mb-1">Service Type</label>
          <select value={serviceType} onChange={(e) => setServiceType(e.target.value)} className="w-full surface-input rounded-lg px-3 py-2">
            <option value="pppoe">PPPoE</option>
            <option value="hotspot">Hotspot</option>
            <option value="static">Static</option>
          </select>
        </div>
        <button type="submit" className="inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-lg bg-blue-600 text-white font-bold">
          <Plus className="w-4 h-4" /> Add FUP Profile
        </button>
      </form>

      <div className="surface-card rounded-xl overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-blue-600 text-white uppercase tracking-wider">
            <tr>
              <th className="px-4 py-3">Rule Name</th>
              <th className="px-4 py-3">Plan Under FUP</th>
              <th className="px-4 py-3">Switch To</th>
              <th className="px-4 py-3">Limit / Period</th>
              <th className="px-4 py-3">Router</th>
              <th className="px-4 py-3 text-right">Manage</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-500/15">
            {fups.map((f) => (
              <tr key={f.id} className="hover:bg-blue-500/5">
                <td className="px-4 py-3 font-bold">{f.name}</td>
                <td className="px-4 py-3">{f.target_plan_name}</td>
                <td className="px-4 py-3 text-amber-500 font-semibold">{f.fallback_plan_name}</td>
                <td className="px-4 py-3 font-mono">{f.data_limit_value} {f.data_limit_unit} / {f.limit_period}</td>
                <td className="px-4 py-3">{f.router_name}</td>
                <td className="px-4 py-3 text-right">
                  <button onClick={() => delFup.mutate(f.id)} className="p-1.5 rounded bg-red-500/15 text-red-500">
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

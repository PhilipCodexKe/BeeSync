import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Gift, Plus } from "lucide-react";
import { apiRequest } from "@/api/client";
import type { LoyaltyConfigItem, LoyaltyReportRow, LoyaltyRewardItem, PlanItem, RouterItem } from "@/api/types";
import { useAuth } from "@/contexts/AuthContext";

export function LoyaltyPage() {
  const { tenant } = useAuth();
  const qc = useQueryClient();
  const currency = tenant?.currency_code || "Ksh.";

  const [enabled, setEnabled] = useState(false);
  const [spendPerPt, setSpendPerPt] = useState("100.00");
  const [routerId, setRouterId] = useState("");
  const [planId, setPlanId] = useState("");
  const [threshold, setThreshold] = useState(10);
  const [notice, setNotice] = useState<string | null>(null);

  const { data: cfg } = useQuery<LoyaltyConfigItem>({
    queryKey: ["loyalty-config"],
    queryFn: () => apiRequest<LoyaltyConfigItem>("/growth/loyalty/config"),
  });
  const { data: rewards = [] } = useQuery<LoyaltyRewardItem[]>({
    queryKey: ["loyalty-rewards"],
    queryFn: () => apiRequest<LoyaltyRewardItem[]>("/growth/loyalty/rewards"),
  });
  const { data: report = [] } = useQuery<LoyaltyReportRow[]>({
    queryKey: ["loyalty-report"],
    queryFn: () => apiRequest<LoyaltyReportRow[]>("/growth/loyalty/report"),
  });
  const { data: routers = [] } = useQuery<RouterItem[]>({
    queryKey: ["network-routers"],
    queryFn: () => apiRequest<RouterItem[]>("/network/routers"),
  });
  const { data: plans = [] } = useQuery<PlanItem[]>({
    queryKey: ["billing-plans-all"],
    queryFn: () => apiRequest<PlanItem[]>("/billing/plans?service_type=hotspot"),
  });

  useEffect(() => {
    if (cfg) {
      setEnabled(cfg.is_enabled);
      setSpendPerPt(cfg.spend_per_point);
    }
  }, [cfg]);

  const saveCfg = useMutation({
    mutationFn: () =>
      apiRequest("/growth/loyalty/config", {
        method: "PUT",
        body: JSON.stringify({ is_enabled: enabled, spend_per_point: spendPerPt }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["loyalty-config"] });
      setNotice("Loyalty settings updated.");
    },
  });

  const addReward = useMutation({
    mutationFn: () =>
      apiRequest("/growth/loyalty/rewards", {
        method: "POST",
        body: JSON.stringify({ router_id: routerId, plan_id: planId, threshold_points: threshold }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["loyalty-rewards"] });
      setNotice("Loyalty reward created.");
    },
  });

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-extrabold flex items-center gap-2">
          <Gift className="w-6 h-6 text-blue-500" /> Loyalty Points (Bonga Points)
        </h1>
        <p className="text-xs text-slate-500">
          Reward repeat Hotspot customers with redeemable points converted automatically into Hotspot vouchers.
        </p>
      </div>

      {notice && <div className="rounded-lg bg-emerald-500/15 text-emerald-500 px-4 py-2 text-xs font-semibold">{notice}</div>}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 text-xs">
        <div className="surface-card rounded-xl p-5 space-y-3">
          <div className="font-bold text-sm">Master Loyalty Settings</div>
          <label className="flex items-center gap-2 font-bold cursor-pointer">
            <input type="checkbox" checked={enabled} onChange={(e) => setEnabled(e.target.checked)} />
            Enable Loyalty Points Accrual &amp; Captive Portal Panel
          </label>
          <div>
            <label className="block font-bold mb-1">Spend per 1 Point ({currency})</label>
            <input type="number" step="0.01" value={spendPerPt} onChange={(e) => setSpendPerPt(e.target.value)} className="w-full surface-input rounded-lg px-3 py-2 font-mono" />
          </div>
          <button onClick={() => saveCfg.mutate()} className="px-4 py-2 rounded-lg bg-blue-600 text-white font-bold">
            Save Settings
          </button>
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            addReward.mutate();
          }}
          className="surface-card rounded-xl p-5 space-y-3"
        >
          <div className="font-bold text-sm">Add Reward per Router</div>
          <select required value={routerId} onChange={(e) => setRouterId(e.target.value)} className="w-full surface-input rounded-lg px-3 py-2">
            <option value="">Select Router *</option>
            {routers.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
          </select>
          <select required value={planId} onChange={(e) => setPlanId(e.target.value)} className="w-full surface-input rounded-lg px-3 py-2">
            <option value="">Select Hotspot Plan *</option>
            {plans.map((p) => <option key={p.id} value={p.id}>{p.name} ({currency} {p.price})</option>)}
          </select>
          <input type="number" min={1} value={threshold} onChange={(e) => setThreshold(Number(e.target.value))} placeholder="Threshold Points" className="w-full surface-input rounded-lg px-3 py-2 font-mono" />
          <button type="submit" className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-emerald-600 text-white font-bold">
            <Plus className="w-4 h-4" /> Add Reward
          </button>
        </form>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 text-xs">
        <div className="surface-card rounded-xl overflow-hidden">
          <div className="bg-blue-600 text-white px-4 py-2.5 font-bold">Configured Rewards ({rewards.length})</div>
          <div className="divide-y divide-slate-500/15">
            {rewards.map((r) => (
              <div key={r.id} className="px-4 py-2.5 flex justify-between">
                <span><strong>{r.plan_name}</strong> ({r.router_name})</span>
                <span className="font-mono font-bold text-blue-500">{r.threshold_points} pts</span>
              </div>
            ))}
          </div>
        </div>

        <div className="surface-card rounded-xl overflow-hidden">
          <div className="bg-blue-600 text-white px-4 py-2.5 font-bold">Points Activity Report</div>
          <div className="divide-y divide-slate-500/15">
            {report.length === 0 ? (
              <div className="p-6 text-center text-slate-400">No points earned yet.</div>
            ) : (
              report.map((row) => (
                <div key={row.customer_id} className="px-4 py-2.5 flex justify-between">
                  <div>
                    <div className="font-bold">{row.username}</div>
                    <div className="text-[11px] text-slate-400">Spent: {currency} {row.total_spent}</div>
                  </div>
                  <div className="font-mono font-bold text-emerald-500">{row.available_points} pts avail</div>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

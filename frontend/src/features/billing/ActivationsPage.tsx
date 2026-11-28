import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { RefreshCw, ShieldAlert, Zap } from "lucide-react";
import { ApiError, apiRequest } from "@/api/client";
import type { CustomerItem, PlanItem, SubscriptionItem } from "@/api/types";
import { useAuth } from "@/contexts/AuthContext";

const VIEWS = [
  { key: "all", label: "All Prepaid" },
  { key: "active", label: "Active" },
  { key: "expired", label: "Expired" },
  { key: "online", label: "Online" },
  { key: "offline", label: "Offline" },
  { key: "grace", label: "Grace Period" },
  { key: "fup", label: "FUP" },
];

export function ActivationsPage({ defaultView = "all" }: { defaultView?: string }) {
  const { tenant } = useAuth();
  const qc = useQueryClient();
  const currency = tenant?.currency_code || "Ksh.";

  const [view, setView] = useState(defaultView);
  const [customerId, setCustomerId] = useState("");
  const [planId, setPlanId] = useState("");
  const [payFromBalance, setPayFromBalance] = useState(false);
  const [expiryMidnight, setExpiryMidnight] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const { data: subs = [], isLoading } = useQuery<SubscriptionItem[]>({
    queryKey: ["billing-subs", view],
    queryFn: () => apiRequest<SubscriptionItem[]>(`/billing/subscriptions?view=${view}`),
  });

  const { data: customers = [] } = useQuery<CustomerItem[]>({
    queryKey: ["billing-customers-all"],
    queryFn: () => apiRequest<CustomerItem[]>("/billing/customers"),
  });

  const { data: plans = [] } = useQuery<PlanItem[]>({
    queryKey: ["billing-plans-all"],
    queryFn: () => apiRequest<PlanItem[]>("/billing/plans"),
  });

  const activate = useMutation({
    mutationFn: () =>
      apiRequest<SubscriptionItem>("/billing/subscriptions/activate", {
        method: "POST",
        body: JSON.stringify({
          customer_id: customerId,
          plan_id: planId,
          payment_method: payFromBalance ? "balance" : "manual",
          pay_from_balance: payFromBalance,
          expiry_at_midnight: expiryMidnight,
        }),
      }),
    onSuccess: (s) => {
      qc.invalidateQueries({ queryKey: ["billing-subs"] });
      qc.invalidateQueries({ queryKey: ["billing-customers"] });
      qc.invalidateQueries({ queryKey: ["dashboard-metrics"] });
      setError(null);
      setNotice(`Activated '${s.username}' on '${s.plan_name}' (Invoice ${s.invoice_no}) — queued on CRITICAL router lane!`);
    },
    onError: (err) => setError(err instanceof ApiError ? err.message : "Activation failed."),
  });

  const syncAll = useMutation({
    mutationFn: () => apiRequest<{ detail: string }>("/billing/subscriptions/sync-all", { method: "POST" }),
    onSuccess: (res) => setNotice(res.detail),
  });

  const sweepExpired = useMutation({
    mutationFn: () => apiRequest<{ detail: string }>("/billing/subscriptions/sweep-expired?grace_days=0", { method: "POST" }),
    onSuccess: (res) => {
      setNotice(res.detail);
      qc.invalidateQueries({ queryKey: ["billing-subs"] });
    },
  });

  return (
    <div className="space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold flex items-center gap-2">
            <Zap className="w-6 h-6 text-blue-500" /> Activation &amp; Prepaid Users
          </h1>
          <p className="text-xs text-slate-500">
            Save-first activations dispatched on the CRITICAL priority lane • Blocklist-checked • Grace-period aware
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => syncAll.mutate()}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-emerald-600 text-white text-xs font-bold"
          >
            <RefreshCw className="w-3.5 h-3.5" /> Sync All
          </button>
          <button
            onClick={() => sweepExpired.mutate()}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-amber-600 text-white text-xs font-bold"
          >
            <ShieldAlert className="w-3.5 h-3.5" /> Sweep Expired
          </button>
        </div>
      </div>

      {notice && <div className="rounded-lg bg-emerald-500/15 text-emerald-500 px-4 py-2 text-xs font-semibold">{notice}</div>}
      {error && <div className="rounded-lg bg-red-500/15 text-red-400 px-4 py-2 text-xs font-semibold">{error}</div>}

      {/* Quick Activate / Recharge Form */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          activate.mutate();
        }}
        className="surface-card rounded-xl p-4 space-y-3 text-xs"
      >
        <div className="font-bold text-sm">Recharge / Activate Account</div>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <select required value={customerId} onChange={(e) => setCustomerId(e.target.value)} className="surface-input rounded-lg px-3 py-2">
            <option value="">Select Customer...</option>
            {customers.map((c) => (
              <option key={c.id} value={c.id}>
                {c.username} — {c.full_name} (Bal: {currency} {c.balance})
              </option>
            ))}
          </select>
          <select required value={planId} onChange={(e) => setPlanId(e.target.value)} className="surface-input rounded-lg px-3 py-2">
            <option value="">Select Plan...</option>
            {plans.map((p) => (
              <option key={p.id} value={p.id}>
                [{p.service_type.toUpperCase()}] {p.name} — {currency} {p.price} ({p.router_name})
              </option>
            ))}
          </select>
          <button
            type="submit"
            disabled={activate.isPending}
            className="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white font-bold"
          >
            {activate.isPending ? "Activating..." : "Activate / Recharge Now"}
          </button>
        </div>
        <div className="flex flex-wrap gap-4">
          <label className="inline-flex items-center gap-2 cursor-pointer font-semibold">
            <input type="checkbox" checked={payFromBalance} onChange={(e) => setPayFromBalance(e.target.checked)} />
            Pay from Customer Balance (atomic wallet debit)
          </label>
          <label className="inline-flex items-center gap-2 cursor-pointer font-semibold">
            <input type="checkbox" checked={expiryMidnight} onChange={(e) => setExpiryMidnight(e.target.checked)} />
            Expire at Midnight (23:59)
          </label>
        </div>
      </form>

      {/* Filter Tabs */}
      <div className="flex flex-wrap gap-1.5">
        {VIEWS.map((v) => (
          <button
            key={v.key}
            onClick={() => setView(v.key)}
            className={`px-3 py-1.5 rounded-lg text-xs font-bold ${
              view === v.key ? "bg-blue-600 text-white" : "surface-card"
            }`}
          >
            {v.label}
          </button>
        ))}
      </div>

      {/* Subscriptions Table */}
      <div className="surface-card rounded-xl overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-blue-600 text-white uppercase tracking-wider">
            <tr>
              <th className="px-4 py-3">Username / Invoice</th>
              <th className="px-4 py-3">Plan / Type</th>
              <th className="px-4 py-3">Router</th>
              <th className="px-4 py-3">Created → Expires</th>
              <th className="px-4 py-3">Method / Paid</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3">Router Sync</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-500/15">
            {isLoading ? (
              <tr>
                <td colSpan={7} className="px-4 py-8 text-center text-slate-400">Loading subscriptions...</td>
              </tr>
            ) : subs.length === 0 ? (
              <tr>
                <td colSpan={7} className="px-4 py-10 text-center text-slate-400">No subscriptions in this view.</td>
              </tr>
            ) : (
              subs.map((s) => (
                <tr key={s.id} className="hover:bg-blue-500/5">
                  <td className="px-4 py-3">
                    <div className="font-bold">{s.username}</div>
                    <div className="text-[11px] font-mono text-slate-400">{s.invoice_no}</div>
                  </td>
                  <td className="px-4 py-3">
                    <div className="font-semibold">{s.plan_name}</div>
                    <div className="text-[11px] uppercase text-slate-400">{s.service_type}</div>
                  </td>
                  <td className="px-4 py-3">{s.router_name}</td>
                  <td className="px-4 py-3 text-[11px]">
                    <div>{new Date(s.created_on).toLocaleString()}</div>
                    <div className="text-amber-500 font-semibold">→ {new Date(s.expires_on).toLocaleString()}</div>
                  </td>
                  <td className="px-4 py-3 font-mono">
                    <div>{currency} {s.amount_paid}</div>
                    <div className="text-[11px] uppercase text-slate-400">{s.payment_method}</div>
                  </td>
                  <td className="px-4 py-3">
                    <span className="px-2 py-0.5 rounded-full uppercase font-bold text-[10px] bg-blue-500/15 text-blue-500">
                      {s.status}
                    </span>
                  </td>
                  <td className="px-4 py-3">
                    <span
                      className={`px-2 py-0.5 rounded-full uppercase font-bold text-[10px] ${
                        s.sync_status === "synced"
                          ? "bg-emerald-500/15 text-emerald-500"
                          : s.sync_status === "failed"
                          ? "bg-red-500/15 text-red-500"
                          : "bg-amber-500/15 text-amber-500"
                      }`}
                    >
                      {s.sync_status}
                    </span>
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

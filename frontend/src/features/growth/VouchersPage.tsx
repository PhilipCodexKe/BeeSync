import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Printer, Ticket, Wallet } from "lucide-react";
import { ApiError, apiRequest } from "@/api/client";
import type { AgentWalletItem, PlanItem, VoucherItem } from "@/api/types";
import { useAuth } from "@/contexts/AuthContext";

export function VouchersPage({ defaultTab = "vouchers" }: { defaultTab?: "vouchers" | "agents" }) {
  const { tenant } = useAuth();
  const qc = useQueryClient();
  const currency = tenant?.currency_code || "Ksh.";

  const [tab, setTab] = useState<"vouchers" | "agents">(defaultTab);
  const [statusFilter, setStatusFilter] = useState("");
  const [planId, setPlanId] = useState("");
  const [quantity, setQuantity] = useState(10);
  const [format, setFormat] = useState("numbers");
  const [prefix, setPrefix] = useState("BS-");
  const [agentId, setAgentId] = useState("");
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const { data: vouchers = [] } = useQuery<VoucherItem[]>({
    queryKey: ["growth-vouchers", statusFilter],
    queryFn: () => apiRequest<VoucherItem[]>(`/growth/vouchers?status=${statusFilter}`),
  });

  const { data: agents = [] } = useQuery<AgentWalletItem[]>({
    queryKey: ["growth-agents"],
    queryFn: () => apiRequest<AgentWalletItem[]>("/growth/agents"),
  });

  const { data: plans = [] } = useQuery<PlanItem[]>({
    queryKey: ["billing-plans-all"],
    queryFn: () => apiRequest<PlanItem[]>("/billing/plans"),
  });

  const genMutation = useMutation({
    mutationFn: () =>
      apiRequest<VoucherItem[]>("/growth/vouchers/generate", {
        method: "POST",
        body: JSON.stringify({
          plan_id: planId,
          quantity,
          voucher_format: format,
          prefix,
          code_length: 8,
          agent_user_id: agentId || null,
        }),
      }),
    onSuccess: (res) => {
      qc.invalidateQueries({ queryKey: ["growth-vouchers"] });
      qc.invalidateQueries({ queryKey: ["growth-agents"] });
      setNotice(`Generated ${res.length} voucher(s) successfully!`);
      setError(null);
    },
    onError: (err) => setError(err instanceof ApiError ? err.message : "Failed to generate vouchers."),
  });

  const topUpAgent = useMutation({
    mutationFn: ({ id, amount }: { id: string; amount: string }) =>
      apiRequest(`/growth/agents/${id}/top-up`, {
        method: "POST",
        body: JSON.stringify({ amount }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["growth-agents"] });
      setNotice("Agent float credited.");
    },
  });

  return (
    <div className="space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold flex items-center gap-2">
            <Ticket className="w-6 h-6 text-blue-500" /> Hotspot Vouchers &amp; Reseller Agents
          </h1>
          <p className="text-xs text-slate-500">
            Batch voucher generator, printable card sheets (3/4/5 per row), and float-backed reseller agents.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <div className="flex rounded-lg surface-card p-1 text-xs font-bold">
            <button onClick={() => setTab("vouchers")} className={`px-3 py-1.5 rounded-md ${tab === "vouchers" ? "bg-blue-600 text-white" : ""}`}>
              Vouchers ({vouchers.length})
            </button>
            <button onClick={() => setTab("agents")} className={`px-3 py-1.5 rounded-md ${tab === "agents" ? "bg-blue-600 text-white" : ""}`}>
              Voucher Agents ({agents.length})
            </button>
          </div>
          <a
            href="/api/growth/vouchers/print-html?per_line=3&limit=24"
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-emerald-600 text-white text-xs font-bold"
          >
            <Printer className="w-3.5 h-3.5" /> Print Sheet
          </a>
        </div>
      </div>

      {notice && <div className="rounded-lg bg-emerald-500/15 text-emerald-500 px-4 py-2 text-xs font-semibold">{notice}</div>}
      {error && <div className="rounded-lg bg-red-500/15 text-red-400 px-4 py-2 text-xs font-semibold">{error}</div>}

      {tab === "vouchers" ? (
        <>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              genMutation.mutate();
            }}
            className="surface-card rounded-xl p-4 grid grid-cols-1 sm:grid-cols-6 gap-3 text-xs items-end"
          >
            <div className="sm:col-span-2">
              <label className="block font-bold mb-1">Service Plan *</label>
              <select required value={planId} onChange={(e) => setPlanId(e.target.value)} className="w-full surface-input rounded-lg px-3 py-2">
                <option value="">Select Plan...</option>
                {plans.map((p) => (
                  <option key={p.id} value={p.id}>{p.name} ({currency} {p.price} — {p.router_name})</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block font-bold mb-1">Quantity</label>
              <input type="number" min={1} max={500} value={quantity} onChange={(e) => setQuantity(Number(e.target.value))} className="w-full surface-input rounded-lg px-3 py-2 font-mono" />
            </div>
            <div>
              <label className="block font-bold mb-1">Format / Prefix</label>
              <div className="flex gap-1">
                <input value={prefix} onChange={(e) => setPrefix(e.target.value)} className="w-14 surface-input rounded-lg px-2 py-2 font-mono" />
                <select value={format} onChange={(e) => setFormat(e.target.value)} className="flex-1 surface-input rounded-lg px-2 py-2">
                  <option value="numbers">123</option>
                  <option value="uppercase">ABC</option>
                  <option value="lowercase">abc</option>
                  <option value="random">Mix</option>
                </select>
              </div>
            </div>
            <div>
              <label className="block font-bold mb-1">Agent (optional)</label>
              <select value={agentId} onChange={(e) => setAgentId(e.target.value)} className="w-full surface-input rounded-lg px-3 py-2">
                <option value="">Direct Admin</option>
                {agents.map((a) => <option key={a.user_id} value={a.user_id}>{a.username} ({currency} {a.float_balance})</option>)}
              </select>
            </div>
            <button type="submit" disabled={genMutation.isPending} className="inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-lg bg-blue-600 text-white font-bold">
              <Plus className="w-4 h-4" /> Generate
            </button>
          </form>

          <div className="flex gap-1.5 text-xs font-bold">
            {[{ k: "", l: "All" }, { k: "unused", l: "Unused" }, { k: "used", l: "Used" }].map((t) => (
              <button key={t.k} onClick={() => setStatusFilter(t.k)} className={`px-3 py-1.5 rounded-lg ${statusFilter === t.k ? "bg-blue-600 text-white" : "surface-card"}`}>
                {t.l}
              </button>
            ))}
          </div>

          <div className="surface-card rounded-xl overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-blue-600 text-white uppercase tracking-wider">
                <tr>
                  <th className="px-4 py-3">Voucher Code</th>
                  <th className="px-4 py-3">Batch</th>
                  <th className="px-4 py-3">Plan / Router</th>
                  <th className="px-4 py-3">Value</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Used By</th>
                  <th className="px-4 py-3">Issued By</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-500/15">
                {vouchers.map((v) => (
                  <tr key={v.id} className="hover:bg-blue-500/5">
                    <td className="px-4 py-2.5 font-mono font-bold text-blue-500">{v.code}</td>
                    <td className="px-4 py-2.5 font-mono text-slate-400">{v.batch_code}</td>
                    <td className="px-4 py-2.5">{v.plan_name} <span className="text-slate-400">({v.router_name})</span></td>
                    <td className="px-4 py-2.5 font-mono">{currency} {v.face_value}</td>
                    <td className="px-4 py-2.5 uppercase font-bold text-[10px]">
                      <span className={`px-2 py-0.5 rounded-full ${v.status === "unused" ? "bg-emerald-500/15 text-emerald-500" : "bg-slate-500/15 text-slate-400"}`}>
                        {v.status}
                      </span>
                    </td>
                    <td className="px-4 py-2.5">{v.used_by_username || "—"}</td>
                    <td className="px-4 py-2.5 text-slate-400">{v.generated_by}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      ) : (
        <div className="surface-card rounded-xl overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-blue-600 text-white uppercase tracking-wider">
              <tr>
                <th className="px-4 py-3">Agent</th>
                <th className="px-4 py-3">Float Balance</th>
                <th className="px-4 py-3">Commission %</th>
                <th className="px-4 py-3">Sold / Issued</th>
                <th className="px-4 py-3">Commission Earned</th>
                <th className="px-4 py-3 text-right">Top Up Float</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-500/15">
              {agents.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-8 text-center text-slate-400">
                    No agents yet. Create a staff user with role <strong>Agent</strong> under Settings → Administrator Users.
                  </td>
                </tr>
              ) : (
                agents.map((a) => (
                  <tr key={a.user_id}>
                    <td className="px-4 py-3">
                      <div className="font-bold">{a.full_name}</div>
                      <div className="text-[11px] text-slate-400">{a.username} • {a.phone}</div>
                    </td>
                    <td className="px-4 py-3 font-mono font-bold text-emerald-500">{currency} {a.float_balance}</td>
                    <td className="px-4 py-3 font-mono">{a.commission_pct}%</td>
                    <td className="px-4 py-3 font-mono">{a.total_vouchers_sold} / {a.total_vouchers_issued}</td>
                    <td className="px-4 py-3 font-mono">{currency} {a.total_commission_earned}</td>
                    <td className="px-4 py-3 text-right">
                      <button
                        onClick={() => {
                          const amt = window.prompt(`Enter float top-up (${currency}) for ${a.username}:`, "1000");
                          if (amt && Number(amt) > 0) topUpAgent.mutate({ id: a.user_id, amount: amt });
                        }}
                        className="inline-flex items-center gap-1 px-3 py-1 rounded bg-emerald-500/15 text-emerald-500 font-bold"
                      >
                        <Wallet className="w-3.5 h-3.5" /> + Float
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

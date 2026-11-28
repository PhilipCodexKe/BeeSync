import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, CheckCircle2, Search, Smartphone, XCircle } from "lucide-react";
import { apiRequest } from "@/api/client";
import type { PaymentTxItem, PlanItem } from "@/api/types";
import { useAuth } from "@/contexts/AuthContext";

const STAGES = [
  { key: "initiated", label: "1. Initiated" },
  { key: "sent_to_phone", label: "2. Sent to Phone" },
  { key: "customer_pin", label: "3. Customer PIN" },
  { key: "confirmed", label: "4. Confirmed" },
];

export function StkTracerPage() {
  const { tenant } = useAuth();
  const qc = useQueryClient();
  const currency = tenant?.currency_code || "Ksh.";

  const [phoneQuery, setPhoneQuery] = useState("");
  const [simPhone, setSimPhone] = useState("0712345678");
  const [simName, setSimName] = useState("JOHN KAMAU");
  const [simPlanId, setSimPlanId] = useState("");
  const [simNotice, setSimNotice] = useState<string | null>(null);

  const { data: traces = [], refetch } = useQuery<PaymentTxItem[]>({
    queryKey: ["stk-trace", phoneQuery],
    queryFn: () =>
      apiRequest<PaymentTxItem[]>(`/payments/stk/trace?phone=${encodeURIComponent(phoneQuery)}`),
  });

  const { data: plans = [] } = useQuery<PlanItem[]>({
    queryKey: ["billing-plans-all"],
    queryFn: () => apiRequest<PlanItem[]>("/billing/plans"),
  });

  const testStk = useMutation({
    mutationFn: () =>
      apiRequest<{ detail: string; checkout_request_id: string }>("/payments/stk/initiate", {
        method: "POST",
        body: JSON.stringify({ plan_id: simPlanId, phone: simPhone, mpesa_name: simName }),
      }),
    onSuccess: (res) => {
      setSimNotice(`${res.detail} (Checkout: ${res.checkout_request_id})`);
      setPhoneQuery(simPhone);
      qc.invalidateQueries({ queryKey: ["stk-trace"] });
    },
  });

  const stageIndex = (stage: string) => {
    if (stage === "confirmed") return 3;
    if (stage === "customer_pin") return 2;
    if (stage === "sent_to_phone") return 1;
    return 0;
  };

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-extrabold flex items-center gap-2">
          <Activity className="w-6 h-6 text-blue-500" /> STK Push 4-Stage Tracer
        </h1>
        <p className="text-xs text-slate-500">
          Diagnose Safaricom M-Pesa / Bank STK Push attempts by phone number across all 4 pipeline stages.
        </p>
      </div>

      {/* Trace Lookup Bar */}
      <div className="surface-card rounded-xl p-4 flex flex-col sm:flex-row gap-3 text-xs">
        <div className="flex items-center gap-2 flex-1 surface-input rounded-lg px-3 py-2">
          <span className="font-mono font-bold text-slate-400">254</span>
          <input
            value={phoneQuery}
            onChange={(e) => setPhoneQuery(e.target.value)}
            placeholder="712 345 678"
            className="bg-transparent flex-1 focus:outline-none font-mono"
          />
        </div>
        <button
          onClick={() => void refetch()}
          className="inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-lg bg-blue-600 text-white font-bold"
        >
          <Search className="w-4 h-4" /> Check Status
        </button>
      </div>

      {/* Dev / Sandbox STK Simulator */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          testStk.mutate();
        }}
        className="surface-card rounded-xl p-4 space-y-3 text-xs"
      >
        <div className="font-bold text-sm flex items-center gap-2">
          <Smartphone className="w-4 h-4 text-emerald-500" /> Test STK Push Checkout (Sandbox)
        </div>
        {simNotice && <div className="text-emerald-500 font-semibold">{simNotice}</div>}
        <div className="grid grid-cols-1 sm:grid-cols-4 gap-3">
          <select required value={simPlanId} onChange={(e) => setSimPlanId(e.target.value)} className="surface-input rounded-lg px-3 py-2">
            <option value="">Select Plan...</option>
            {plans.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name} ({currency} {p.price})
              </option>
            ))}
          </select>
          <input required value={simPhone} onChange={(e) => setSimPhone(e.target.value)} placeholder="0712345678" className="surface-input rounded-lg px-3 py-2 font-mono" />
          <input value={simName} onChange={(e) => setSimName(e.target.value)} placeholder="M-Pesa Name" className="surface-input rounded-lg px-3 py-2" />
          <button type="submit" disabled={testStk.isPending} className="px-4 py-2 rounded-lg bg-emerald-600 text-white font-bold">
            Simulate STK Prompt
          </button>
        </div>
      </form>

      {/* 4-Stage Pipeline Cards */}
      <div className="space-y-3">
        {traces.length === 0 ? (
          <div className="surface-card rounded-xl p-8 text-center text-xs text-slate-400">
            Enter a phone number above or run a sandbox STK test to trace attempts.
          </div>
        ) : (
          traces.map((t) => {
            const idx = stageIndex(t.stk_stage);
            const failed = ["failed", "cancelled", "timeout"].includes(t.stk_stage);
            return (
              <div key={t.id} className="surface-card rounded-xl p-4 space-y-3 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <span className="font-mono font-bold text-sm">{t.phone}</span>{" "}
                    <span className="text-slate-400">• {t.plan_name || "Manual"} • {currency} {t.amount}</span>
                  </div>
                  <div className="font-mono text-[11px] text-slate-400">
                    {t.external_receipt ? `Receipt: ${t.external_receipt}` : t.checkout_request_id}
                  </div>
                </div>

                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                  {STAGES.map((st, i) => {
                    const done = !failed && i <= idx;
                    return (
                      <div
                        key={st.key}
                        className={`rounded-lg border px-3 py-2 flex items-center gap-2 font-bold ${
                          done
                            ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-500"
                            : failed && i === 2
                            ? "border-red-500/40 bg-red-500/10 text-red-500"
                            : "border-slate-500/20 text-slate-400"
                        }`}
                      >
                        {done ? (
                          <CheckCircle2 className="w-4 h-4 shrink-0" />
                        ) : failed && i === 2 ? (
                          <XCircle className="w-4 h-4 shrink-0" />
                        ) : (
                          <span className="w-4 h-4 rounded-full border border-current inline-block shrink-0" />
                        )}
                        <span>{st.label}</span>
                      </div>
                    );
                  })}
                </div>

                <div className="flex justify-between text-[11px] text-slate-400">
                  <span>{t.result_desc || "Awaiting callback"}</span>
                  <span>{new Date(t.created_at).toLocaleString()}</span>
                </div>
              </div>
            );
          })
        )}
      </div>
    </div>
  );
}

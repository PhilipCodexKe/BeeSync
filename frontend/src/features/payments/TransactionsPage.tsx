import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { CreditCard, Search } from "lucide-react";
import { apiRequest } from "@/api/client";
import type { PaymentTxItem } from "@/api/types";
import { useAuth } from "@/contexts/AuthContext";

export function TransactionsPage() {
  const { tenant } = useAuth();
  const currency = tenant?.currency_code || "Ksh.";
  const [search, setSearch] = useState("");
  const [stage, setStage] = useState("");

  const { data: rows = [], isLoading } = useQuery<PaymentTxItem[]>({
    queryKey: ["payment-txs", stage, search],
    queryFn: () =>
      apiRequest<PaymentTxItem[]>(
        `/payments/transactions?stage=${encodeURIComponent(stage)}&search=${encodeURIComponent(search)}`
      ),
  });

  const confirmedTotal = rows
    .filter((r) => r.stk_stage === "confirmed")
    .reduce((acc, r) => acc + Number(r.amount || 0), 0);

  return (
    <div className="space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold flex items-center gap-2">
            <CreditCard className="w-6 h-6 text-blue-500" /> Payment Transactions
          </h1>
          <p className="text-xs text-slate-500">
            Append-only M-Pesa / Bank STK payment ledger with idempotency receipt verification &amp; recovery source tracking.
          </p>
        </div>
        <div className="surface-card rounded-xl px-4 py-2 text-xs">
          <span className="text-slate-400">Confirmed Total: </span>
          <strong className="text-emerald-500 font-mono text-sm">
            {currency} {confirmedTotal.toFixed(2)}
          </strong>
        </div>
      </div>

      <div className="surface-card rounded-xl p-3 flex flex-col sm:flex-row gap-3">
        <div className="flex items-center gap-2 flex-1">
          <Search className="w-4 h-4 text-slate-400" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search phone, M-Pesa receipt, or name..."
            className="bg-transparent text-sm flex-1 focus:outline-none"
          />
        </div>
        <select
          value={stage}
          onChange={(e) => setStage(e.target.value)}
          className="surface-input rounded-lg px-3 py-1.5 text-xs"
        >
          <option value="">All Stages</option>
          <option value="confirmed">Confirmed</option>
          <option value="sent_to_phone">Sent to Phone (Pending)</option>
          <option value="cancelled">Cancelled</option>
          <option value="failed">Failed</option>
        </select>
      </div>

      <div className="surface-card rounded-xl overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-blue-600 text-white uppercase tracking-wider">
            <tr>
              <th className="px-4 py-3">Date</th>
              <th className="px-4 py-3">Phone / Name</th>
              <th className="px-4 py-3">Receipt / Checkout</th>
              <th className="px-4 py-3">Plan / Router</th>
              <th className="px-4 py-3">Amount</th>
              <th className="px-4 py-3">Stage</th>
              <th className="px-4 py-3">Source</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-500/15">
            {isLoading ? (
              <tr>
                <td colSpan={7} className="px-4 py-8 text-center text-slate-400">Loading transactions...</td>
              </tr>
            ) : rows.length === 0 ? (
              <tr>
                <td colSpan={7} className="px-4 py-10 text-center text-slate-400">No payment transactions recorded yet.</td>
              </tr>
            ) : (
              rows.map((r) => (
                <tr key={r.id} className="hover:bg-blue-500/5">
                  <td className="px-4 py-2.5 whitespace-nowrap">{new Date(r.created_at).toLocaleString()}</td>
                  <td className="px-4 py-2.5">
                    <div className="font-mono font-bold">{r.phone}</div>
                    <div className="text-[11px] text-slate-400">{r.mpesa_name || r.customer_username || "—"}</div>
                  </td>
                  <td className="px-4 py-2.5 font-mono">
                    <div className="font-bold text-emerald-500">{r.external_receipt || "Pending"}</div>
                    <div className="text-[10px] text-slate-400">{r.checkout_request_id.slice(0, 22)}…</div>
                  </td>
                  <td className="px-4 py-2.5">
                    <div>{r.plan_name || "—"}</div>
                    <div className="text-[11px] text-slate-400">{r.router_name || "—"}</div>
                  </td>
                  <td className="px-4 py-2.5 font-mono font-bold">{currency} {r.amount}</td>
                  <td className="px-4 py-2.5">
                    <span
                      className={`px-2 py-0.5 rounded-full uppercase font-bold text-[10px] ${
                        r.stk_stage === "confirmed"
                          ? "bg-emerald-500/15 text-emerald-500"
                          : r.stk_stage === "sent_to_phone"
                          ? "bg-amber-500/15 text-amber-500"
                          : "bg-red-500/15 text-red-500"
                      }`}
                    >
                      {r.stk_stage.replace("_", " ")}
                    </span>
                  </td>
                  <td className="px-4 py-2.5 uppercase text-[10px] font-semibold text-slate-400">
                    {r.recovered_by.replace("_", " ")}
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

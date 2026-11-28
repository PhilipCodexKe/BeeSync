import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, FileText, Plus, X } from "lucide-react";
import { ApiError, apiRequest } from "@/api/client";
import type { CustomerItem, InvoiceSummary } from "@/api/types";
import { useAuth } from "@/contexts/AuthContext";

export function InvoicesPage() {
  const { tenant } = useAuth();
  const qc = useQueryClient();
  const currency = tenant?.currency_code || "Ksh.";

  const [status, setStatus] = useState("");
  const [modalOpen, setModalOpen] = useState(false);
  const [customerId, setCustomerId] = useState("");
  const [description, setDescription] = useState("");
  const [amount, setAmount] = useState("");
  const [autoPay, setAutoPay] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const { data } = useQuery<InvoiceSummary>({
    queryKey: ["payment-invoices", status],
    queryFn: () => apiRequest<InvoiceSummary>(`/payments/invoices?status=${status}`),
  });

  const { data: customers = [] } = useQuery<CustomerItem[]>({
    queryKey: ["billing-customers-all"],
    queryFn: () => apiRequest<CustomerItem[]>("/billing/customers"),
  });

  const createInv = useMutation({
    mutationFn: () =>
      apiRequest("/payments/invoices", {
        method: "POST",
        body: JSON.stringify({
          customer_id: customerId,
          description,
          amount,
          auto_pay_from_balance: autoPay,
        }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["payment-invoices"] });
      qc.invalidateQueries({ queryKey: ["billing-customers"] });
      setModalOpen(false);
      setDescription("");
      setAmount("");
      setError(null);
    },
    onError: (err) => setError(err instanceof ApiError ? err.message : "Failed to create invoice."),
  });

  const markPaid = useMutation({
    mutationFn: (id: string) => apiRequest(`/payments/invoices/${id}/mark-paid`, { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["payment-invoices"] }),
  });

  const cancelInv = useMutation({
    mutationFn: (id: string) => apiRequest(`/payments/invoices/${id}/cancel`, { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["payment-invoices"] }),
  });

  const kpis = [
    { label: "All Invoices", total: data?.all_total ?? "0.00", count: data?.all_count ?? 0, color: "text-blue-500" },
    { label: "Paid", total: data?.paid_total ?? "0.00", count: data?.paid_count ?? 0, color: "text-emerald-500" },
    { label: "Outstanding", total: data?.unpaid_total ?? "0.00", count: data?.unpaid_count ?? 0, color: "text-amber-500" },
    { label: "Canceled", total: data?.canceled_total ?? "0.00", count: data?.canceled_count ?? 0, color: "text-slate-400" },
  ];

  return (
    <div className="space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold flex items-center gap-2">
            <FileText className="w-6 h-6 text-blue-500" /> Invoices
          </h1>
          <p className="text-xs text-slate-500">
            Non-package billing (installations, routers, relocations) with optional atomic Pay-From-Balance settlement.
          </p>
        </div>
        <button
          onClick={() => setModalOpen(true)}
          className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-blue-600 text-white text-xs font-bold"
        >
          <Plus className="w-4 h-4" /> New Invoice
        </button>
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        {kpis.map((k) => (
          <div key={k.label} className="surface-card rounded-xl p-4">
            <div className="text-[11px] font-bold uppercase text-slate-400">{k.label}</div>
            <div className={`text-xl font-extrabold font-mono mt-1 ${k.color}`}>
              {currency} {k.total}
            </div>
            <div className="text-[11px] text-slate-400">{k.count} invoice(s)</div>
          </div>
        ))}
      </div>

      <div className="flex gap-1.5 text-xs font-bold">
        {[
          { k: "", l: "All" },
          { k: "unpaid", l: "Unpaid" },
          { k: "paid", l: "Paid" },
          { k: "canceled", l: "Canceled" },
        ].map((t) => (
          <button
            key={t.k}
            onClick={() => setStatus(t.k)}
            className={`px-3 py-1.5 rounded-lg ${status === t.k ? "bg-blue-600 text-white" : "surface-card"}`}
          >
            {t.l}
          </button>
        ))}
      </div>

      <div className="surface-card rounded-xl overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-blue-600 text-white uppercase tracking-wider">
            <tr>
              <th className="px-4 py-3">Invoice #</th>
              <th className="px-4 py-3">Customer</th>
              <th className="px-4 py-3">Description</th>
              <th className="px-4 py-3">Amount</th>
              <th className="px-4 py-3">Due</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3 text-right">Manage</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-500/15">
            {(data?.items || []).map((inv) => (
              <tr key={inv.id} className="hover:bg-blue-500/5">
                <td className="px-4 py-3 font-mono font-bold">{inv.invoice_no}</td>
                <td className="px-4 py-3">
                  <div className="font-bold">{inv.customer_username}</div>
                  <div className="text-[11px] text-slate-400">{inv.customer_name}</div>
                </td>
                <td className="px-4 py-3">{inv.description}</td>
                <td className="px-4 py-3 font-mono font-bold">{currency} {inv.amount}</td>
                <td className="px-4 py-3 font-mono">{inv.due_date}</td>
                <td className="px-4 py-3 uppercase font-bold text-[10px]">{inv.status}</td>
                <td className="px-4 py-3 text-right space-x-1.5">
                  {inv.status === "unpaid" && (
                    <>
                      <button
                        onClick={() => markPaid.mutate(inv.id)}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-emerald-500/15 text-emerald-500 font-bold"
                      >
                        <Check className="w-3 h-3" /> Paid
                      </button>
                      <button
                        onClick={() => cancelInv.mutate(inv.id)}
                        className="px-2.5 py-1 rounded bg-red-500/15 text-red-500 font-bold"
                      >
                        Cancel
                      </button>
                    </>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {modalOpen && (
        <div className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4">
          <div className="surface-card rounded-2xl w-full max-w-md p-6 shadow-2xl text-xs space-y-3">
            <div className="flex justify-between items-center pb-2 border-b border-slate-500/20">
              <h2 className="text-base font-extrabold">New Invoice</h2>
              <button onClick={() => setModalOpen(false)}><X className="w-4 h-4" /></button>
            </div>
            {error && <div className="text-red-400">{error}</div>}
            <form
              onSubmit={(e) => {
                e.preventDefault();
                createInv.mutate();
              }}
              className="space-y-3"
            >
              <select required value={customerId} onChange={(e) => setCustomerId(e.target.value)} className="w-full surface-input rounded-lg px-3 py-2">
                <option value="">Select Customer...</option>
                {customers.map((c) => (
                  <option key={c.id} value={c.id}>{c.username} ({c.full_name} — Bal: {currency} {c.balance})</option>
                ))}
              </select>
              <input required value={description} onChange={(e) => setDescription(e.target.value)} placeholder="e.g. Installation Fee, Router, Relocation" className="w-full surface-input rounded-lg px-3 py-2" />
              <input required type="number" step="0.01" min={1} value={amount} onChange={(e) => setAmount(e.target.value)} placeholder={`Amount (${currency})`} className="w-full surface-input rounded-lg px-3 py-2 font-mono" />
              <label className="flex items-center gap-2 cursor-pointer font-semibold">
                <input type="checkbox" checked={autoPay} onChange={(e) => setAutoPay(e.target.checked)} />
                Auto-pay immediately if customer balance covers invoice
              </label>
              <div className="flex justify-end gap-2">
                <button type="button" onClick={() => setModalOpen(false)} className="px-4 py-2 rounded-lg bg-slate-500/15 font-bold">Cancel</button>
                <button type="submit" className="px-4 py-2 rounded-lg bg-blue-600 text-white font-bold">Save Invoice</button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}

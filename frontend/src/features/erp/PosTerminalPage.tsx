import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Calculator, ShoppingCart, Trash2 } from "lucide-react";
import { ApiError, apiRequest } from "@/api/client";
import type { InventoryItemRow, ZReportItem } from "@/api/types";
import { useAuth } from "@/contexts/AuthContext";

export function PosTerminalPage() {
  const { tenant } = useAuth();
  const qc = useQueryClient();
  const currency = tenant?.currency_code || "Ksh.";

  const [tab, setTab] = useState<"pos" | "zreport">("pos");
  const [skuSearch, setSkuSearch] = useState("");
  const [cart, setCart] = useState<Array<{ item: InventoryItemRow; qty: number }>>([]);
  const [custName, setCustName] = useState("Walk-in Customer");
  const [custPhone, setCustPhone] = useState("");
  const [payMethod, setPayMethod] = useState("cash");
  const [discount, setDiscount] = useState("0");
  const [openingCash, setOpeningCash] = useState("0");
  const [countedCash, setCountedCash] = useState("0");
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const { data: items = [] } = useQuery<InventoryItemRow[]>({
    queryKey: ["erp-items"],
    queryFn: () => apiRequest<InventoryItemRow[]>("/erp/items"),
  });

  const { data: zrep } = useQuery<ZReportItem>({
    queryKey: ["erp-zreport"],
    queryFn: () => apiRequest<ZReportItem>("/erp/pos/z-report"),
  });

  const completeSale = useMutation({
    mutationFn: () =>
      apiRequest<{ sale_no: string; total: string }>("/erp/pos/sales", {
        method: "POST",
        body: JSON.stringify({
          items: cart.map((c) => ({ item_id: c.item.id, qty: c.qty })),
          customer_name: custName,
          customer_phone: custPhone,
          payment_method: payMethod,
          discount,
        }),
      }),
    onSuccess: (res) => {
      setCart([]);
      setNotice(`Sale ${res.sale_no} completed (${currency} ${res.total})! Inventory updated atomically.`);
      setError(null);
      qc.invalidateQueries({ queryKey: ["erp-items"] });
      qc.invalidateQueries({ queryKey: ["erp-zreport"] });
    },
    onError: (err) => setError(err instanceof ApiError ? err.message : "Sale failed."),
  });

  const reconcile = useMutation({
    mutationFn: () =>
      apiRequest<{ expected_cash: string; variance: string }>("/erp/pos/reconcile", {
        method: "POST",
        body: JSON.stringify({ opening_cash: openingCash, counted_cash: countedCash }),
      }),
    onSuccess: (res) => setNotice(`Cash drawer reconciled! Expected: ${currency} ${res.expected_cash} • Variance: ${currency} ${res.variance}`),
  });

  const addToCart = (item: InventoryItemRow) => {
    setCart((prev) => {
      const idx = prev.findIndex((c) => c.item.id === item.id);
      if (idx >= 0) {
        return prev.map((c, i) => (i === idx ? { ...c, qty: c.qty + 1 } : c));
      }
      return [...prev, { item, qty: 1 }];
    });
  };

  const subtotal = cart.reduce((s, c) => s + Number(c.item.selling_price) * c.qty, 0);
  const total = Math.max(0, subtotal - Number(discount || 0));
  const filteredItems = items.filter(
    (i) => i.name.toLowerCase().includes(skuSearch.toLowerCase()) || i.sku.toLowerCase().includes(skuSearch.toLowerCase())
  );

  return (
    <div className="space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold flex items-center gap-2">
            <ShoppingCart className="w-6 h-6 text-blue-500" /> Retail POS Terminal &amp; Z-Report
          </h1>
          <p className="text-xs text-slate-500">
            Today: <strong>{zrep?.transactions ?? 0} sales</strong> • <strong>{currency} {zrep?.total_sales ?? "0.00"}</strong>
          </p>
        </div>
        <div className="flex rounded-lg surface-card p-1 text-xs font-bold">
          <button onClick={() => setTab("pos")} className={`px-3 py-1.5 rounded-md ${tab === "pos" ? "bg-blue-600 text-white" : ""}`}>POS Till</button>
          <button onClick={() => setTab("zreport")} className={`px-3 py-1.5 rounded-md ${tab === "zreport" ? "bg-blue-600 text-white" : ""}`}>Z-Report &amp; Cash Drawer</button>
        </div>
      </div>

      {notice && <div className="rounded-lg bg-emerald-500/15 text-emerald-500 px-4 py-2 text-xs font-semibold">{notice}</div>}
      {error && <div className="rounded-lg bg-red-500/15 text-red-400 px-4 py-2 text-xs font-semibold">{error}</div>}

      {tab === "pos" ? (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 text-xs">
          <div className="lg:col-span-2 surface-card rounded-xl p-4 space-y-3">
            <input
              value={skuSearch}
              onChange={(e) => setSkuSearch(e.target.value)}
              placeholder="Scan barcode / SKU or search product..."
              className="w-full surface-input rounded-lg px-3 py-2"
            />
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5">
              {filteredItems.map((it) => (
                <button
                  key={it.id}
                  disabled={it.quantity <= 0}
                  onClick={() => addToCart(it)}
                  className="text-left rounded-xl border border-slate-500/20 p-3 hover:border-blue-500 disabled:opacity-40 transition"
                >
                  <div className="font-bold truncate">{it.name}</div>
                  <div className="font-mono text-[10px] text-slate-400">{it.sku} • Stock: {it.quantity}</div>
                  <div className="font-mono font-extrabold text-blue-500 mt-1">{currency} {it.selling_price}</div>
                </button>
              ))}
            </div>
          </div>

          <div className="surface-card rounded-xl p-4 space-y-3">
            <div className="font-bold text-sm">Current Sale ({cart.length})</div>
            <div className="divide-y divide-slate-500/15 max-h-52 overflow-y-auto">
              {cart.map((c) => (
                <div key={c.item.id} className="py-2 flex items-center justify-between">
                  <div>
                    <div className="font-bold">{c.item.name}</div>
                    <div className="font-mono text-[11px] text-slate-400">{c.qty} × {currency} {c.item.selling_price}</div>
                  </div>
                  <button onClick={() => setCart((p) => p.filter((x) => x.item.id !== c.item.id))} className="text-red-500">
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              ))}
            </div>

            <div className="space-y-2 border-t border-slate-500/20 pt-2">
              <input value={custName} onChange={(e) => setCustName(e.target.value)} placeholder="Customer Name" className="w-full surface-input rounded-lg px-3 py-1.5" />
              <input value={custPhone} onChange={(e) => setCustPhone(e.target.value)} placeholder="Phone (optional)" className="w-full surface-input rounded-lg px-3 py-1.5 font-mono" />
              <div className="grid grid-cols-2 gap-2">
                <select value={payMethod} onChange={(e) => setPayMethod(e.target.value)} className="surface-input rounded-lg px-2 py-1.5">
                  <option value="cash">Cash</option>
                  <option value="mpesa">M-Pesa</option>
                  <option value="split">Split Cash+Mobile</option>
                </select>
                <input type="number" min={0} value={discount} onChange={(e) => setDiscount(e.target.value)} placeholder="Discount" className="surface-input rounded-lg px-2 py-1.5 font-mono" />
              </div>
              <div className="flex justify-between text-sm font-extrabold pt-1">
                <span>TOTAL</span>
                <span className="font-mono text-emerald-500">{currency} {total.toFixed(2)}</span>
              </div>
              <button
                disabled={cart.length === 0 || completeSale.isPending}
                onClick={() => completeSale.mutate()}
                className="w-full py-2.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-white font-bold"
              >
                Complete Sale
              </button>
            </div>
          </div>
        </div>
      ) : (
        <div className="space-y-4 text-xs">
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            {[
              { l: "Total Sales", v: `${currency} ${zrep?.total_sales ?? "0.00"}` },
              { l: "Cash Sales", v: `${currency} ${zrep?.cash_sales ?? "0.00"}` },
              { l: "Mobile Money", v: `${currency} ${zrep?.mobile_sales ?? "0.00"}` },
              { l: "Cash Expenses", v: `${currency} ${zrep?.cash_expenses ?? "0.00"}` },
            ].map((k) => (
              <div key={k.l} className="surface-card rounded-xl p-4">
                <div className="text-[10px] uppercase font-bold text-slate-400">{k.l}</div>
                <div className="text-lg font-extrabold font-mono mt-1">{k.v}</div>
              </div>
            ))}
          </div>

          <div className="surface-card rounded-xl p-5 max-w-lg space-y-3">
            <div className="font-bold text-sm flex items-center gap-2">
              <Calculator className="w-4 h-4 text-blue-500" /> Cash Drawer Reconciliation
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block font-bold mb-1">Opening Cash Float</label>
                <input type="number" value={openingCash} onChange={(e) => setOpeningCash(e.target.value)} className="w-full surface-input rounded-lg px-3 py-2 font-mono" />
              </div>
              <div>
                <label className="block font-bold mb-1">Counted Cash (Actual)</label>
                <input type="number" value={countedCash} onChange={(e) => setCountedCash(e.target.value)} className="w-full surface-input rounded-lg px-3 py-2 font-mono" />
              </div>
            </div>
            <button onClick={() => reconcile.mutate()} className="px-4 py-2 rounded-lg bg-blue-600 text-white font-bold">
              Save Reconciliation
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Boxes, Plus } from "lucide-react";
import { apiRequest } from "@/api/client";
import type { ExpenseRow, InventoryItemRow } from "@/api/types";
import { useAuth } from "@/contexts/AuthContext";

export function InventoryPage({ defaultTab = "items" }: { defaultTab?: "items" | "expenses" }) {
  const { tenant } = useAuth();
  const qc = useQueryClient();
  const currency = tenant?.currency_code || "Ksh.";
  const [tab, setTab] = useState<"items" | "expenses">(defaultTab);

  // Item form
  const [name, setName] = useState("");
  const [sku, setSku] = useState("");
  const [qty, setQty] = useState(5);
  const [cost, setCost] = useState("0");
  const [sell, setSell] = useState("0");

  // Expense form
  const [expTitle, setExpTitle] = useState("");
  const [expCat, setExpCat] = useState("Operations");
  const [expAmt, setExpAmt] = useState("");

  const { data: items = [] } = useQuery<InventoryItemRow[]>({
    queryKey: ["erp-items"],
    queryFn: () => apiRequest<InventoryItemRow[]>("/erp/items"),
  });
  const { data: expenses = [] } = useQuery<ExpenseRow[]>({
    queryKey: ["erp-expenses"],
    queryFn: () => apiRequest<ExpenseRow[]>("/erp/expenses"),
  });

  const addItem = useMutation({
    mutationFn: () =>
      apiRequest("/erp/items", {
        method: "POST",
        body: JSON.stringify({ name, sku, quantity: qty, unit_cost: cost, selling_price: sell }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["erp-items"] });
      setName("");
      setSku("");
    },
  });

  const addExp = useMutation({
    mutationFn: () =>
      apiRequest("/erp/expenses", {
        method: "POST",
        body: JSON.stringify({ title: expTitle, category: expCat, amount: expAmt }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["erp-expenses"] });
      setExpTitle("");
      setExpAmt("");
    },
  });

  return (
    <div className="space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <h1 className="text-2xl font-extrabold flex items-center gap-2">
          <Boxes className="w-6 h-6 text-blue-500" /> Inventory &amp; Expenses
        </h1>
        <div className="flex rounded-lg surface-card p-1 text-xs font-bold">
          <button onClick={() => setTab("items")} className={`px-3 py-1.5 rounded-md ${tab === "items" ? "bg-blue-600 text-white" : ""}`}>Items ({items.length})</button>
          <button onClick={() => setTab("expenses")} className={`px-3 py-1.5 rounded-md ${tab === "expenses" ? "bg-blue-600 text-white" : ""}`}>Expenses ({expenses.length})</button>
        </div>
      </div>

      {tab === "items" ? (
        <>
          <form onSubmit={(e) => { e.preventDefault(); addItem.mutate(); }} className="surface-card rounded-xl p-4 grid grid-cols-1 sm:grid-cols-7 gap-2.5 text-xs items-end">
            <input required value={name} onChange={(e) => setName(e.target.value)} placeholder="Item Name *" className="sm:col-span-2 surface-input rounded-lg px-3 py-2" />
            <input required value={sku} onChange={(e) => setSku(e.target.value)} placeholder="SKU *" className="surface-input rounded-lg px-3 py-2 font-mono" />
            <input type="number" min={0} value={qty} onChange={(e) => setQty(Number(e.target.value))} placeholder="Qty" className="surface-input rounded-lg px-3 py-2 font-mono" />
            <input type="number" step="0.01" value={cost} onChange={(e) => setCost(e.target.value)} placeholder={`Cost (${currency})`} className="surface-input rounded-lg px-3 py-2 font-mono" />
            <input type="number" step="0.01" value={sell} onChange={(e) => setSell(e.target.value)} placeholder={`Sell (${currency})`} className="surface-input rounded-lg px-3 py-2 font-mono" />
            <button type="submit" className="inline-flex items-center justify-center gap-1 px-4 py-2 rounded-lg bg-blue-600 text-white font-bold">
              <Plus className="w-4 h-4" /> Add Item
            </button>
          </form>

          <div className="surface-card rounded-xl overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-blue-600 text-white uppercase">
                <tr>
                  <th className="px-4 py-3">Item</th>
                  <th className="px-4 py-3">SKU</th>
                  <th className="px-4 py-3">Qty</th>
                  <th className="px-4 py-3">Selling Price</th>
                  <th className="px-4 py-3">Location</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-500/15">
                {items.map((i) => (
                  <tr key={i.id}>
                    <td className="px-4 py-2.5 font-bold">{i.name}</td>
                    <td className="px-4 py-2.5 font-mono">{i.sku}</td>
                    <td className={`px-4 py-2.5 font-mono font-bold ${i.is_low_stock ? "text-red-500" : "text-emerald-500"}`}>
                      {i.quantity} {i.is_low_stock ? "(Low)" : ""}
                    </td>
                    <td className="px-4 py-2.5 font-mono">{currency} {i.selling_price}</td>
                    <td className="px-4 py-2.5">{i.location}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      ) : (
        <>
          <form onSubmit={(e) => { e.preventDefault(); addExp.mutate(); }} className="surface-card rounded-xl p-4 grid grid-cols-1 sm:grid-cols-4 gap-2.5 text-xs">
            <input required value={expTitle} onChange={(e) => setExpTitle(e.target.value)} placeholder="Expense Title (e.g. Tower Rent)" className="surface-input rounded-lg px-3 py-2" />
            <input value={expCat} onChange={(e) => setExpCat(e.target.value)} placeholder="Category" className="surface-input rounded-lg px-3 py-2" />
            <input required type="number" step="0.01" value={expAmt} onChange={(e) => setExpAmt(e.target.value)} placeholder={`Amount (${currency})`} className="surface-input rounded-lg px-3 py-2 font-mono" />
            <button type="submit" className="px-4 py-2 rounded-lg bg-blue-600 text-white font-bold">Record Expense</button>
          </form>

          <div className="surface-card rounded-xl overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-blue-600 text-white uppercase">
                <tr>
                  <th className="px-4 py-3">Date</th>
                  <th className="px-4 py-3">Title</th>
                  <th className="px-4 py-3">Category</th>
                  <th className="px-4 py-3">Amount</th>
                  <th className="px-4 py-3">Method</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-500/15">
                {expenses.map((e) => (
                  <tr key={e.id}>
                    <td className="px-4 py-2.5 font-mono">{e.expense_date}</td>
                    <td className="px-4 py-2.5 font-bold">{e.title}</td>
                    <td className="px-4 py-2.5">{e.category}</td>
                    <td className="px-4 py-2.5 font-mono font-bold text-red-400">{currency} {e.amount}</td>
                    <td className="px-4 py-2.5 uppercase">{e.payment_method}</td>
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

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Download, MapPin, Plus, Search, Trash2, Users, Wallet, X } from "lucide-react";
import { ApiError, apiRequest } from "@/api/client";
import type { CustomerItem, PlanItem, RouterItem } from "@/api/types";
import { useAuth } from "@/contexts/AuthContext";

const TABS = [
  { key: "all", label: "All Users" },
  { key: "active", label: "Active" },
  { key: "expired", label: "Expired" },
  { key: "hotspot", label: "Hotspot" },
  { key: "pppoe", label: "PPPoE" },
  { key: "static", label: "Static" },
  { key: "new", label: "New" },
];

export function CustomersPage({ openAddOnMount = false }: { openAddOnMount?: boolean }) {
  const { tenant } = useAuth();
  const qc = useQueryClient();
  const currency = tenant?.currency_code || "Ksh.";

  const [tab, setTab] = useState("all");
  const [search, setSearch] = useState("");
  const [modalOpen, setModalOpen] = useState(openAddOnMount);
  const [walletTarget, setWalletTarget] = useState<CustomerItem | null>(null);
  const [depositAmt, setDepositAmt] = useState("500");
  const [depositNote, setDepositNote] = useState("");
  const [error, setError] = useState<string | null>(null);

  // Add customer form
  const [username, setUsername] = useState("");
  const [fullName, setFullName] = useState("");
  const [phone, setPhone] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [serviceType, setServiceType] = useState("hotspot");
  const [routerId, setRouterId] = useState("");
  const [mac, setMac] = useState("");
  const [address, setAddress] = useState("");
  const [latitude, setLatitude] = useState("");
  const [longitude, setLongitude] = useState("");
  const [activatePlanId, setActivatePlanId] = useState("");
  const [attrKey, setAttrKey] = useState("");
  const [attrVal, setAttrVal] = useState("");
  const [customAttrs, setCustomAttrs] = useState<Record<string, string>>({});

  const { data: customers = [], isLoading } = useQuery<CustomerItem[]>({
    queryKey: ["billing-customers", tab, search],
    queryFn: () =>
      apiRequest<CustomerItem[]>(
        `/billing/customers?tab=${tab}&search=${encodeURIComponent(search)}`
      ),
  });

  const { data: routers = [] } = useQuery<RouterItem[]>({
    queryKey: ["network-routers"],
    queryFn: () => apiRequest<RouterItem[]>("/network/routers"),
  });

  const { data: plans = [] } = useQuery<PlanItem[]>({
    queryKey: ["billing-plans-all"],
    queryFn: () => apiRequest<PlanItem[]>("/billing/plans"),
  });

  const createCustomer = useMutation({
    mutationFn: () =>
      apiRequest<CustomerItem>("/billing/customers", {
        method: "POST",
        body: JSON.stringify({
          username,
          full_name: fullName,
          phone,
          email,
          password,
          service_type: serviceType,
          router_id: routerId || null,
          mac_address: mac,
          address,
          latitude: latitude.trim() ? latitude.trim() : null,
          longitude: longitude.trim() ? longitude.trim() : null,
          custom_attributes: customAttrs,
          activate_plan_id: activatePlanId || null,
        }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["billing-customers"] });
      qc.invalidateQueries({ queryKey: ["customers-map"] });
      qc.invalidateQueries({ queryKey: ["dashboard-metrics"] });
      setModalOpen(false);
      setUsername("");
      setFullName("");
      setPassword("");
      setAddress("");
      setLatitude("");
      setLongitude("");
      setCustomAttrs({});
      setError(null);
    },
    onError: (err) => setError(err instanceof ApiError ? err.message : "Failed to save customer."),
  });

  const depositMutation = useMutation({
    mutationFn: () =>
      apiRequest(`/billing/customers/${walletTarget!.id}/wallet-adjust`, {
        method: "POST",
        body: JSON.stringify({ amount: depositAmt, entry_type: "deposit", note: depositNote }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["billing-customers"] });
      setWalletTarget(null);
      setDepositNote("");
    },
  });

  const deleteCustomer = useMutation({
    mutationFn: (id: string) => apiRequest(`/billing/customers/${id}`, { method: "DELETE" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["billing-customers"] }),
  });

  return (
    <div className="space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold flex items-center gap-2">
            <Users className="w-6 h-6 text-blue-500" /> Customers Directory
          </h1>
          <p className="text-xs text-slate-500">
            Encrypted subscriber credentials • Atomic wallet balances • Custom attributes (ONU serial, ID, house #)
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Link
            to="/customers/map"
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg surface-card text-xs font-bold hover:border-blue-500"
          >
            <MapPin className="w-3.5 h-3.5 text-blue-500" /> Location Map
          </Link>
          <a
            href="/api/billing/customers/export-csv"
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg surface-card text-xs font-bold hover:border-blue-500"
          >
            <Download className="w-3.5 h-3.5" /> CSV
          </a>
          <button
            onClick={() => {
              setError(null);
              setModalOpen(true);
            }}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-xs font-bold"
          >
            <Plus className="w-4 h-4" /> Add New User
          </button>
        </div>
      </div>

      {/* 7 Sub-Tabs */}
      <div className="flex flex-wrap gap-1.5">
        {TABS.map((t) => (
          <button
            key={t.key}
            onClick={() => setTab(t.key)}
            className={`px-3 py-1.5 rounded-lg text-xs font-bold transition ${
              tab === t.key ? "bg-blue-600 text-white" : "surface-card hover:border-blue-500"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      <div className="surface-card rounded-xl p-3 flex items-center gap-2">
        <Search className="w-4 h-4 text-slate-400" />
        <input
          type="text"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search by username, name, phone, email, IP, or MAC..."
          className="bg-transparent text-sm flex-1 focus:outline-none"
        />
      </div>

      <div className="surface-card rounded-xl overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-blue-600 text-white uppercase tracking-wider">
            <tr>
              <th className="px-4 py-3">Username / Name</th>
              <th className="px-4 py-3">Phone</th>
              <th className="px-4 py-3">Balance</th>
              <th className="px-4 py-3">Package / Status</th>
              <th className="px-4 py-3">Service / Router</th>
              <th className="px-4 py-3">IP / MAC</th>
              <th className="px-4 py-3 text-right">Manage</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-500/15">
            {isLoading ? (
              <tr>
                <td colSpan={7} className="px-4 py-8 text-center text-slate-400">
                  Loading customers...
                </td>
              </tr>
            ) : customers.length === 0 ? (
              <tr>
                <td colSpan={7} className="px-4 py-10 text-center text-slate-400">
                  No customers found in this tab.
                </td>
              </tr>
            ) : (
              customers.map((c) => (
                <tr key={c.id} className="hover:bg-blue-500/5">
                  <td className="px-4 py-3">
                    <div className="font-bold">{c.username}</div>
                    <div className="text-[11px] text-slate-400">{c.full_name}</div>
                  </td>
                  <td className="px-4 py-3 font-mono">{c.phone || "—"}</td>
                  <td className="px-4 py-3 font-mono font-bold text-emerald-500">
                    {currency} {c.balance}
                  </td>
                  <td className="px-4 py-3">
                    <div>{c.current_plan_name || "No plan yet"}</div>
                    <span className="text-[10px] uppercase font-bold px-2 py-0.5 rounded-full bg-blue-500/15 text-blue-500">
                      {c.current_status}
                    </span>
                  </td>
                  <td className="px-4 py-3">
                    <div className="uppercase font-semibold">{c.service_type}</div>
                    <div className="text-[11px] text-slate-400">{c.router_name || "—"}</div>
                  </td>
                  <td className="px-4 py-3 font-mono text-[11px]">
                    <div>{c.ip_address || "—"}</div>
                    <div className="text-slate-400">{c.mac_address || "—"}</div>
                  </td>
                  <td className="px-4 py-3 text-right space-x-1.5 whitespace-nowrap">
                    <button
                      onClick={() => setWalletTarget(c)}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-emerald-500/15 text-emerald-500 font-bold"
                      title="Deposit to customer wallet"
                    >
                      <Wallet className="w-3 h-3" /> Top Up
                    </button>
                    <button
                      onClick={() => {
                        if (window.confirm(`Move customer '${c.username}' to Recycle Bin?`)) {
                          deleteCustomer.mutate(c.id);
                        }
                      }}
                      className="p-1.5 rounded bg-red-500/15 text-red-500 align-middle"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {/* Add Customer Modal */}
      {modalOpen && (
        <div className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4">
          <div className="surface-card rounded-2xl w-full max-w-2xl p-6 shadow-2xl max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between pb-3 border-b border-slate-500/20">
              <h2 className="text-base font-extrabold">Add New Customer</h2>
              <button onClick={() => setModalOpen(false)} className="p-1 rounded hover:bg-slate-500/15">
                <X className="w-4 h-4" />
              </button>
            </div>

            {error && <div className="mt-3 rounded-lg bg-red-500/15 p-2.5 text-xs text-red-400">{error}</div>}

            <form
              onSubmit={(e) => {
                e.preventDefault();
                createCustomer.mutate();
              }}
              className="mt-4 space-y-3 text-xs"
            >
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block font-bold mb-1">Username *</label>
                  <input required value={username} onChange={(e) => setUsername(e.target.value)} className="w-full surface-input rounded-lg px-3 py-2" />
                </div>
                <div>
                  <label className="block font-bold mb-1">Full Name *</label>
                  <input required value={fullName} onChange={(e) => setFullName(e.target.value)} className="w-full surface-input rounded-lg px-3 py-2" />
                </div>
                <div>
                  <label className="block font-bold mb-1">Phone Number</label>
                  <input value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="0712345678" className="w-full surface-input rounded-lg px-3 py-2 font-mono" />
                </div>
                <div>
                  <label className="block font-bold mb-1">Password *</label>
                  <input type="password" required minLength={4} value={password} onChange={(e) => setPassword(e.target.value)} className="w-full surface-input rounded-lg px-3 py-2" />
                </div>
                <div>
                  <label className="block font-bold mb-1">Service Type</label>
                  <select value={serviceType} onChange={(e) => setServiceType(e.target.value)} className="w-full surface-input rounded-lg px-3 py-2">
                    <option value="hotspot">Hotspot</option>
                    <option value="pppoe">PPPoE</option>
                    <option value="static">Static</option>
                    <option value="others">Others</option>
                  </select>
                </div>
                <div>
                  <label className="block font-bold mb-1">Router</label>
                  <select value={routerId} onChange={(e) => setRouterId(e.target.value)} className="w-full surface-input rounded-lg px-3 py-2">
                    <option value="">Select Router</option>
                    {routers.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
                  </select>
                </div>
                <div>
                  <label className="block font-bold mb-1">Email (optional)</label>
                  <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} className="w-full surface-input rounded-lg px-3 py-2" />
                </div>
                <div>
                  <label className="block font-bold mb-1">MAC Address (optional)</label>
                  <input value={mac} onChange={(e) => setMac(e.target.value)} placeholder="AA:BB:CC:DD:EE:FF" className="w-full surface-input rounded-lg px-3 py-2 font-mono" />
                </div>
                <div className="sm:col-span-2">
                  <label className="block font-bold mb-1">Location / Physical Address (optional)</label>
                  <input value={address} onChange={(e) => setAddress(e.target.value)} placeholder="Estate, Road, Building, House #" className="w-full surface-input rounded-lg px-3 py-2" />
                </div>
                <div>
                  <label className="block font-bold mb-1">Latitude (optional)</label>
                  <input value={latitude} onChange={(e) => setLatitude(e.target.value)} placeholder="-1.286389" className="w-full surface-input rounded-lg px-3 py-2 font-mono" />
                </div>
                <div>
                  <label className="block font-bold mb-1">Longitude (optional)</label>
                  <input value={longitude} onChange={(e) => setLongitude(e.target.value)} placeholder="36.817223" className="w-full surface-input rounded-lg px-3 py-2 font-mono" />
                </div>
              </div>

              <div>
                <label className="block font-bold mb-1">Activate Immediately on Plan (optional)</label>
                <select value={activatePlanId} onChange={(e) => setActivatePlanId(e.target.value)} className="w-full surface-input rounded-lg px-3 py-2">
                  <option value="">Do not activate yet</option>
                  {plans.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name} ({currency} {p.price} — {p.router_name})
                    </option>
                  ))}
                </select>
              </div>

              {/* Custom Attributes Builder */}
              <div className="rounded-xl border border-slate-500/20 p-3 space-y-2">
                <div className="font-bold">Custom Attributes (ID No, ONU Serial, Contract #)</div>
                <div className="flex gap-2">
                  <input value={attrKey} onChange={(e) => setAttrKey(e.target.value)} placeholder="Key (e.g. onu_serial)" className="flex-1 surface-input rounded-lg px-2.5 py-1.5" />
                  <input value={attrVal} onChange={(e) => setAttrVal(e.target.value)} placeholder="Value" className="flex-1 surface-input rounded-lg px-2.5 py-1.5" />
                  <button
                    type="button"
                    onClick={() => {
                      if (!attrKey.trim()) return;
                      setCustomAttrs((prev) => ({ ...prev, [attrKey.trim()]: attrVal.trim() }));
                      setAttrKey("");
                      setAttrVal("");
                    }}
                    className="px-3 py-1.5 rounded-lg bg-blue-600/15 text-blue-500 font-bold"
                  >
                    + Add
                  </button>
                </div>
                {Object.entries(customAttrs).length > 0 && (
                  <div className="flex flex-wrap gap-1.5">
                    {Object.entries(customAttrs).map(([k, v]) => (
                      <span key={k} className="px-2 py-0.5 rounded bg-slate-500/15 font-mono">
                        {k}: {v}
                      </span>
                    ))}
                  </div>
                )}
              </div>

              <div className="flex justify-end gap-2 pt-2">
                <button type="button" onClick={() => setModalOpen(false)} className="px-4 py-2 rounded-lg bg-slate-500/15 font-bold">
                  Cancel
                </button>
                <button type="submit" disabled={createCustomer.isPending} className="px-4 py-2 rounded-lg bg-blue-600 text-white font-bold">
                  {createCustomer.isPending ? "Saving..." : "Save Customer"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Atomic Wallet Deposit Modal */}
      {walletTarget && (
        <div className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4">
          <div className="surface-card rounded-2xl w-full max-w-md p-6 shadow-2xl text-xs space-y-3">
            <h2 className="text-base font-extrabold">
              Top Up Wallet: {walletTarget.username}
            </h2>
            <p className="text-slate-400">
              Current Balance: <strong className="text-emerald-500">{currency} {walletTarget.balance}</strong>
            </p>
            <input
              type="number"
              min={1}
              step="0.01"
              value={depositAmt}
              onChange={(e) => setDepositAmt(e.target.value)}
              placeholder="Amount"
              className="w-full surface-input rounded-lg px-3 py-2 font-mono"
            />
            <input
              type="text"
              value={depositNote}
              onChange={(e) => setDepositNote(e.target.value)}
              placeholder="Reference / note (e.g. M-Pesa Paybill)"
              className="w-full surface-input rounded-lg px-3 py-2"
            />
            <div className="flex justify-end gap-2">
              <button onClick={() => setWalletTarget(null)} className="px-4 py-2 rounded-lg bg-slate-500/15 font-bold">
                Cancel
              </button>
              <button
                onClick={() => depositMutation.mutate()}
                className="px-4 py-2 rounded-lg bg-emerald-600 text-white font-bold"
              >
                Credit Wallet
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

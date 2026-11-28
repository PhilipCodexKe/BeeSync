import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Package, Plus, Search, Star, Trash2, Tv, X } from "lucide-react";
import { ApiError, apiRequest } from "@/api/client";
import type { BandwidthProfileItem, IpPoolItem, PcqPoolItem, PlanItem, RouterItem } from "@/api/types";
import { useAuth } from "@/contexts/AuthContext";

export function PlansPage({ defaultType = "hotspot" }: { defaultType?: "hotspot" | "pppoe" | "static" }) {
  const { tenant } = useAuth();
  const qc = useQueryClient();
  const currency = tenant?.currency_code || "Ksh.";

  const [serviceType, setServiceType] = useState<"hotspot" | "pppoe" | "static">(defaultType);
  const [search, setSearch] = useState("");
  const [modalOpen, setModalOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Form fields
  const [name, setName] = useState("");
  const [planType, setPlanType] = useState("unlimited");
  const [price, setPrice] = useState("100");
  const [validityVal, setValidityVal] = useState(30);
  const [validityUnit, setValidityUnit] = useState("days");
  const [sharedUsers, setSharedUsers] = useState(1);
  const [routerId, setRouterId] = useState("");
  const [bandwidthId, setBandwidthId] = useState("");
  const [pcqId, setPcqId] = useState("");
  const [activePoolId, setActivePoolId] = useState("");
  const [expiredPoolId, setExpiredPoolId] = useState("");
  const [isPopular, setIsPopular] = useState(false);
  const [isCombo, setIsCombo] = useState(false);

  const { data: plans = [], isLoading } = useQuery<PlanItem[]>({
    queryKey: ["billing-plans", serviceType, search],
    queryFn: () =>
      apiRequest<PlanItem[]>(
        `/billing/plans?service_type=${serviceType}&search=${encodeURIComponent(search)}`
      ),
  });

  const { data: routers = [] } = useQuery<RouterItem[]>({
    queryKey: ["network-routers"],
    queryFn: () => apiRequest<RouterItem[]>("/network/routers"),
  });

  const { data: bandwidths = [] } = useQuery<BandwidthProfileItem[]>({
    queryKey: ["network-bw"],
    queryFn: () => apiRequest<BandwidthProfileItem[]>("/network/bandwidth"),
  });

  const { data: pcqPools = [] } = useQuery<PcqPoolItem[]>({
    queryKey: ["network-pcq"],
    queryFn: () => apiRequest<PcqPoolItem[]>("/network/pcq-pools"),
  });

  const { data: pools = [] } = useQuery<IpPoolItem[]>({
    queryKey: ["network-pools"],
    queryFn: () => apiRequest<IpPoolItem[]>("/network/pools"),
  });

  const routerPools = pools.filter((p) => !routerId || p.router_id === routerId);

  const createPlan = useMutation({
    mutationFn: () =>
      apiRequest<PlanItem>("/billing/plans", {
        method: "POST",
        body: JSON.stringify({
          name,
          service_type: serviceType,
          plan_type: planType,
          price,
          validity_value: validityVal,
          validity_unit: validityUnit,
          shared_users: sharedUsers,
          router_id: routerId,
          bandwidth_id: bandwidthId || null,
          pcq_pool_id: pcqId || null,
          active_pool_id: activePoolId || null,
          expired_pool_id: expiredPoolId || null,
          is_popular: isPopular,
          is_tv_phone_combo: isCombo,
        }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["billing-plans"] });
      qc.invalidateQueries({ queryKey: ["dashboard-metrics"] });
      setModalOpen(false);
      setName("");
      setError(null);
    },
    onError: (err) => setError(err instanceof ApiError ? err.message : "Failed to save plan."),
  });

  const deletePlan = useMutation({
    mutationFn: (id: string) => apiRequest(`/billing/plans/${id}`, { method: "DELETE" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["billing-plans"] }),
  });

  return (
    <div className="space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold flex items-center gap-2">
            <Package className="w-6 h-6 text-blue-500" /> Service Plans
          </h1>
          <p className="text-xs text-slate-500">
            Configure Hotspot, PPPoE, and Static IP packages with Bandwidth, PCQ fair-sharing, Popular badges &amp; TV+Phone combos.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <div className="flex rounded-lg surface-card p-1 text-xs font-bold">
            {(["hotspot", "pppoe", "static"] as const).map((t) => (
              <button
                key={t}
                onClick={() => setServiceType(t)}
                className={`px-3 py-1.5 rounded-md uppercase ${
                  serviceType === t ? "bg-blue-600 text-white" : ""
                }`}
              >
                {t}
              </button>
            ))}
          </div>
          <button
            onClick={() => {
              setError(null);
              setModalOpen(true);
            }}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-xs font-bold"
          >
            <Plus className="w-4 h-4" /> New Plan
          </button>
        </div>
      </div>

      <div className="surface-card rounded-xl p-3 flex items-center gap-2">
        <Search className="w-4 h-4 text-slate-400" />
        <input
          type="text"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search plan by name..."
          className="bg-transparent text-sm flex-1 focus:outline-none"
        />
      </div>

      <div className="surface-card rounded-xl overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-blue-600 text-white uppercase tracking-wider">
            <tr>
              <th className="px-4 py-3">Plan Name</th>
              <th className="px-4 py-3">Price</th>
              <th className="px-4 py-3">Validity</th>
              <th className="px-4 py-3">Bandwidth / PCQ</th>
              <th className="px-4 py-3">Router / Pools</th>
              <th className="px-4 py-3">Flags</th>
              <th className="px-4 py-3 text-right">Manage</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-500/15">
            {isLoading ? (
              <tr>
                <td colSpan={7} className="px-4 py-8 text-center text-slate-400">
                  Loading plans...
                </td>
              </tr>
            ) : plans.length === 0 ? (
              <tr>
                <td colSpan={7} className="px-4 py-10 text-center text-slate-400">
                  No {serviceType.toUpperCase()} plans configured yet.
                </td>
              </tr>
            ) : (
              plans.map((p) => (
                <tr key={p.id} className="hover:bg-blue-500/5">
                  <td className="px-4 py-3">
                    <div className="font-bold">{p.name}</div>
                    <div className="text-[11px] text-slate-400">
                      {p.plan_type} • Shared: {p.shared_users}
                    </div>
                  </td>
                  <td className="px-4 py-3 font-mono font-bold">
                    {currency} {p.price}
                  </td>
                  <td className="px-4 py-3">
                    {p.validity_value} {p.validity_unit}
                  </td>
                  <td className="px-4 py-3">
                    <div>{p.bandwidth_name || "Default"}</div>
                    {p.pcq_pool_name && (
                      <div className="text-[11px] text-blue-500">PCQ: {p.pcq_pool_name}</div>
                    )}
                  </td>
                  <td className="px-4 py-3">
                    <div className="font-semibold">{p.router_name}</div>
                    {p.active_pool_name && (
                      <div className="text-[11px] text-slate-400">
                        Active: {p.active_pool_name}
                        {p.expired_pool_name ? ` • Exp: ${p.expired_pool_name}` : ""}
                      </div>
                    )}
                  </td>
                  <td className="px-4 py-3 space-x-1">
                    {p.is_popular && (
                      <span className="inline-flex items-center gap-0.5 px-2 py-0.5 rounded-full bg-amber-500/15 text-amber-500 font-bold text-[10px]">
                        <Star className="w-3 h-3" /> Popular
                      </span>
                    )}
                    {p.is_tv_phone_combo && (
                      <span className="inline-flex items-center gap-0.5 px-2 py-0.5 rounded-full bg-purple-500/15 text-purple-500 font-bold text-[10px]">
                        <Tv className="w-3 h-3" /> TV+Phone
                      </span>
                    )}
                  </td>
                  <td className="px-4 py-3 text-right">
                    <button
                      onClick={() => {
                        if (window.confirm(`Move plan '${p.name}' to Recycle Bin?`)) {
                          deletePlan.mutate(p.id);
                        }
                      }}
                      className="p-1.5 rounded bg-red-500/15 text-red-500 hover:bg-red-500/25"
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

      {/* Add Plan Modal */}
      {modalOpen && (
        <div className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4">
          <div className="surface-card rounded-2xl w-full max-w-xl p-6 shadow-2xl max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between pb-3 border-b border-slate-500/20">
              <h2 className="text-base font-extrabold">
                New {serviceType.toUpperCase()} Service Plan
              </h2>
              <button onClick={() => setModalOpen(false)} className="p-1 rounded hover:bg-slate-500/15">
                <X className="w-4 h-4" />
              </button>
            </div>

            {error && <div className="mt-3 rounded-lg bg-red-500/15 p-2.5 text-xs text-red-400">{error}</div>}

            <form
              onSubmit={(e) => {
                e.preventDefault();
                createPlan.mutate();
              }}
              className="mt-4 space-y-3 text-xs"
            >
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block font-bold mb-1">Plan Name *</label>
                  <input
                    type="text"
                    required
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="e.g. 24Hr Unlimited / Home 15M"
                    className="w-full surface-input rounded-lg px-3 py-2"
                  />
                </div>
                <div>
                  <label className="block font-bold mb-1">Router *</label>
                  <select
                    required
                    value={routerId}
                    onChange={(e) => setRouterId(e.target.value)}
                    className="w-full surface-input rounded-lg px-3 py-2"
                  >
                    <option value="">Select Router</option>
                    {routers.map((r) => (
                      <option key={r.id} value={r.id}>
                        {r.name}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block font-bold mb-1">Price ({currency}) *</label>
                  <input
                    type="number"
                    step="0.01"
                    min={0}
                    required
                    value={price}
                    onChange={(e) => setPrice(e.target.value)}
                    className="w-full surface-input rounded-lg px-3 py-2 font-mono"
                  />
                </div>
                <div>
                  <label className="block font-bold mb-1">Validity *</label>
                  <div className="flex gap-2">
                    <input
                      type="number"
                      min={1}
                      value={validityVal}
                      onChange={(e) => setValidityVal(Number(e.target.value))}
                      className="w-24 surface-input rounded-lg px-3 py-2 font-mono"
                    />
                    <select
                      value={validityUnit}
                      onChange={(e) => setValidityUnit(e.target.value)}
                      className="flex-1 surface-input rounded-lg px-3 py-2"
                    >
                      <option value="mins">Mins</option>
                      <option value="hrs">Hrs</option>
                      <option value="days">Days</option>
                      <option value="months">Months</option>
                    </select>
                  </div>
                </div>
                <div>
                  <label className="block font-bold mb-1">Bandwidth Profile</label>
                  <select
                    value={bandwidthId}
                    onChange={(e) => setBandwidthId(e.target.value)}
                    className="w-full surface-input rounded-lg px-3 py-2"
                  >
                    <option value="">Default / None</option>
                    {bandwidths.map((b) => (
                      <option key={b.id} value={b.id}>
                        {b.name} ({b.rate_download}/{b.rate_upload} {b.rate_download_unit})
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block font-bold mb-1">Advanced PCQ Pool</label>
                  <select
                    value={pcqId}
                    onChange={(e) => setPcqId(e.target.value)}
                    className="w-full surface-input rounded-lg px-3 py-2"
                  >
                    <option value="">None (Standard Queue)</option>
                    {pcqPools.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.name} ({p.shared_download}M)
                      </option>
                    ))}
                  </select>
                </div>

                {serviceType === "hotspot" ? (
                  <>
                    <div>
                      <label className="block font-bold mb-1">Plan Type</label>
                      <select
                        value={planType}
                        onChange={(e) => setPlanType(e.target.value)}
                        className="w-full surface-input rounded-lg px-3 py-2"
                      >
                        <option value="unlimited">Unlimited</option>
                        <option value="limited">Limited (Time/Data)</option>
                      </select>
                    </div>
                    <div>
                      <label className="block font-bold mb-1">Shared Users (Devices)</label>
                      <input
                        type="number"
                        min={1}
                        value={sharedUsers}
                        onChange={(e) => setSharedUsers(Number(e.target.value))}
                        className="w-full surface-input rounded-lg px-3 py-2 font-mono"
                      />
                    </div>
                  </>
                ) : (
                  <>
                    <div>
                      <label className="block font-bold mb-1">Active IP Pool</label>
                      <select
                        value={activePoolId}
                        onChange={(e) => setActivePoolId(e.target.value)}
                        className="w-full surface-input rounded-lg px-3 py-2"
                      >
                        <option value="">Select Active Pool</option>
                        {routerPools.map((p) => (
                          <option key={p.id} value={p.id}>
                            {p.name} ({p.range_ip})
                          </option>
                        ))}
                      </select>
                    </div>
                    {serviceType === "pppoe" && (
                      <div>
                        <label className="block font-bold mb-1">Expired Captive IP Pool</label>
                        <select
                          value={expiredPoolId}
                          onChange={(e) => setExpiredPoolId(e.target.value)}
                          className="w-full surface-input rounded-lg px-3 py-2"
                        >
                          <option value="">Select Expired Pool</option>
                          {routerPools.map((p) => (
                            <option key={p.id} value={p.id}>
                              {p.name} ({p.range_ip})
                            </option>
                          ))}
                        </select>
                      </div>
                    )}
                  </>
                )}
              </div>

              {serviceType === "hotspot" && (
                <div className="flex flex-wrap gap-4 pt-1">
                  <label className="inline-flex items-center gap-2 cursor-pointer font-semibold">
                    <input type="checkbox" checked={isPopular} onChange={(e) => setIsPopular(e.target.checked)} />
                    Popular Ribbon on Captive Portal
                  </label>
                  <label className="inline-flex items-center gap-2 cursor-pointer font-semibold">
                    <input type="checkbox" checked={isCombo} onChange={(e) => setIsCombo(e.target.checked)} />
                    TV + Phone Combo Package
                  </label>
                </div>
              )}

              <div className="flex justify-end gap-2 pt-2">
                <button type="button" onClick={() => setModalOpen(false)} className="px-4 py-2 rounded-lg bg-slate-500/15 font-bold">
                  Cancel
                </button>
                <button type="submit" disabled={createPlan.isPending} className="px-4 py-2 rounded-lg bg-blue-600 text-white font-bold">
                  {createPlan.isPending ? "Saving..." : "Save Plan"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}

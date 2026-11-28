import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  BarChart2,
  CheckCircle2,
  Circle,
  Eye,
  EyeOff,
  Radio,
  RefreshCw,
  Server,
  ShoppingBag,
  Users,
  Wifi,
} from "lucide-react";
import { apiRequest } from "@/api/client";
import type { DashboardMetrics, RouterItem } from "@/api/types";
import { useAuth } from "@/contexts/AuthContext";

export function DashboardPage() {
  const { tenant } = useAuth();
  const [hideIncome, setHideIncome] = useState(false);
  const [routerFilter, setRouterFilter] = useState("");

  const { data: routers = [] } = useQuery<RouterItem[]>({
    queryKey: ["network-routers"],
    queryFn: () => apiRequest<RouterItem[]>("/network/routers"),
  });

  const { data: metrics, refetch, isFetching } = useQuery<DashboardMetrics>({
    queryKey: ["dashboard-metrics", routerFilter],
    queryFn: () =>
      apiRequest<DashboardMetrics>(
        `/billing/dashboard/metrics${routerFilter ? `?router_id=${routerFilter}` : ""}`
      ),
  });

  const currency = tenant?.currency_code || "Ksh.";
  const hasRouters = (metrics?.total_routers ?? 0) > 0;
  const hasPlans = (metrics?.total_plans ?? 0) > 0;
  const completedSteps = 1 + (hasRouters ? 1 : 0) + (hasPlans ? 1 : 0);

  const kpiCards = [
    {
      label: "INCOME TODAY",
      value: hideIncome ? `${currency} ••••` : `${currency} ${metrics?.income_today ?? "0.00"}`,
      bg: "bg-slate-600",
      icon: ShoppingBag,
      privacy: true,
      link: "/transactions/daily",
      linkText: "View Reports",
    },
    {
      label: "INCOME THIS MONTH",
      value: hideIncome ? `${currency} ••••` : `${currency} ${metrics?.income_month ?? "0.00"}`,
      bg: "bg-emerald-700",
      icon: BarChart2,
      privacy: true,
      link: "/transactions/period",
      linkText: "View Reports",
    },
    {
      label: "ACTIVE / EXPIRED",
      value: `${metrics?.active_subscriptions ?? 0} / ${metrics?.expired_subscriptions ?? 0}`,
      bg: "bg-amber-700",
      icon: Users,
      link: "/activation/prepaid",
      linkText: "View All",
    },
    {
      label: "TOTAL USERS",
      value: String(metrics?.total_customers ?? 0),
      bg: "bg-rose-800",
      icon: Users,
      link: "/customers",
      linkText: "View All",
    },
    {
      label: "HOTSPOT ONLINE",
      value: String(metrics?.hotspot_online ?? 0),
      bg: "bg-teal-700",
      icon: Wifi,
      link: "/activation/online",
      linkText: "View All",
    },
    {
      label: "PPPOE ONLINE",
      value: String(metrics?.pppoe_online ?? 0),
      bg: "bg-indigo-700",
      icon: Activity,
      link: "/activation/online",
      linkText: "View All",
    },
    {
      label: "STATIC ONLINE",
      value: String(metrics?.static_online ?? 0),
      bg: "bg-green-800",
      icon: Radio,
      link: "/activation/online",
      linkText: "View All",
    },
    {
      label: "TOTAL ONLINE",
      value: String(metrics?.total_online ?? 0),
      bg: "bg-orange-800",
      icon: Users,
      link: "/activation/online",
      linkText: "View All",
    },
  ];

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold">Dashboard</h1>
          <p className="text-xs text-slate-500">
            Workspace: <span className="font-bold">{tenant?.name}</span> • {metrics?.online_routers ?? 0} /{" "}
            {metrics?.total_routers ?? 0} Routers Online
          </p>
        </div>

        <div className="flex items-center gap-2">
          <div className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-blue-600 text-white text-xs font-semibold">
            <Server className="w-4 h-4" />
            <select
              value={routerFilter}
              onChange={(e) => setRouterFilter(e.target.value)}
              className="bg-transparent focus:outline-none cursor-pointer"
            >
              <option value="" className="text-slate-900">
                All Routers — System Wide
              </option>
              {routers.map((r) => (
                <option key={r.id} value={r.id} className="text-slate-900">
                  {r.name}
                </option>
              ))}
            </select>
          </div>
          <button
            onClick={() => void refetch()}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg surface-card text-xs font-semibold hover:border-blue-500 transition"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${isFetching ? "animate-spin" : ""}`} /> Refresh
          </button>
        </div>
      </div>

      {/* Onboarding Checklist */}
      <div className="surface-card rounded-xl p-4">
        <div className="flex items-center justify-between mb-3">
          <h2 className="font-bold text-sm">Finish setting up your BeeSync workspace</h2>
          <span className="text-xs font-bold px-2.5 py-0.5 rounded-full bg-blue-600/15 text-blue-500">
            {completedSteps} / 4 Complete
          </span>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-4 gap-3 text-xs">
          <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/5 p-3 flex items-start gap-2.5">
            <CheckCircle2 className="w-4 h-4 text-emerald-500 shrink-0 mt-0.5" />
            <div>
              <div className="font-bold">1. Security &amp; RBAC Ready</div>
              <Link to="/iam/users" className="inline-block mt-1 text-blue-500 font-semibold hover:underline">
                Manage Staff →
              </Link>
            </div>
          </div>
          <div className={`rounded-lg border p-3 flex items-start gap-2.5 ${hasRouters ? "border-emerald-500/30 bg-emerald-500/5" : "border-slate-500/20"}`}>
            {hasRouters ? <CheckCircle2 className="w-4 h-4 text-emerald-500 shrink-0 mt-0.5" /> : <Circle className="w-4 h-4 text-slate-400 shrink-0 mt-0.5" />}
            <div>
              <div className="font-bold">2. Add Your Router</div>
              <Link to="/network/routers" className="inline-block mt-1 text-blue-500 font-semibold hover:underline">
                {hasRouters ? `${metrics?.total_routers} Router(s) →` : "Add Router →"}
              </Link>
            </div>
          </div>
          <div className={`rounded-lg border p-3 flex items-start gap-2.5 ${hasPlans ? "border-emerald-500/30 bg-emerald-500/5" : "border-slate-500/20"}`}>
            {hasPlans ? <CheckCircle2 className="w-4 h-4 text-emerald-500 shrink-0 mt-0.5" /> : <Circle className="w-4 h-4 text-slate-400 shrink-0 mt-0.5" />}
            <div>
              <div className="font-bold">3. Add Packages / Plans</div>
              <Link to="/plans/hotspot" className="inline-block mt-1 text-blue-500 font-semibold hover:underline">
                {hasPlans ? `${metrics?.total_plans} Plan(s) →` : "Create Plan →"}
              </Link>
            </div>
          </div>
          <div className="rounded-lg border border-slate-500/20 p-3 flex items-start gap-2.5">
            <Circle className="w-4 h-4 text-slate-400 shrink-0 mt-0.5" />
            <div>
              <div className="font-bold">4. Connect M-Pesa / Bank STK</div>
              <p className="text-slate-500 mt-0.5">Coming in Step 4.</p>
            </div>
          </div>
        </div>
      </div>

      {/* 4x2 KPI Stat Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {kpiCards.map((card) => {
          const Icon = card.icon;
          return (
            <div key={card.label} className={`${card.bg} relative overflow-hidden rounded-xl text-white shadow-sm`}>
              <Icon className="w-16 h-16 absolute -right-2 top-2 opacity-15" />
              <div className="p-4">
                <div className="flex items-center justify-between">
                  <span className="text-[11px] font-bold tracking-wider uppercase opacity-90">{card.label}</span>
                  {card.privacy && (
                    <button onClick={() => setHideIncome((h) => !h)} className="p-1 rounded hover:bg-white/15">
                      {hideIncome ? <Eye className="w-4 h-4" /> : <EyeOff className="w-4 h-4" />}
                    </button>
                  )}
                </div>
                <div className="mt-2 text-2xl font-extrabold">{card.value}</div>
              </div>
              <Link to={card.link} className="block px-4 py-2 text-xs font-semibold bg-black/15 border-t border-white/15 hover:bg-black/25">
                {card.linkText} →
              </Link>
            </div>
          );
        })}
      </div>

      {/* Live Operational Widgets (2-Column ISP Ledger Layout) */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 text-xs">
        {/* Left: Users Expiring Today + Best Selling Packages */}
        <div className="lg:col-span-2 space-y-4">
          <div className="surface-card rounded-xl overflow-hidden">
            <div className="bg-blue-600 text-white px-4 py-2.5 font-bold text-sm">Users Expiring Today</div>
            <table className="w-full text-left">
              <thead className="border-b border-slate-500/15 text-[11px] uppercase text-slate-400">
                <tr>
                  <th className="px-4 py-2">Username</th>
                  <th className="px-4 py-2">Plan</th>
                  <th className="px-4 py-2">Expires On</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-500/15">
                {(metrics?.expiring_today || []).length === 0 ? (
                  <tr>
                    <td colSpan={3} className="px-4 py-6 text-center text-slate-400">No users expiring today.</td>
                  </tr>
                ) : (
                  metrics!.expiring_today.map((r) => (
                    <tr key={`${r.username}-${r.expires_on}`}>
                      <td className="px-4 py-2.5 font-bold">{r.username}</td>
                      <td className="px-4 py-2.5">{r.plan_name}</td>
                      <td className="px-4 py-2.5 font-mono text-amber-500">{new Date(r.expires_on).toLocaleTimeString()}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>

          <div className="surface-card rounded-xl overflow-hidden">
            <div className="bg-blue-600 text-white px-4 py-2.5 font-bold text-sm">Best Selling Packages (This Month)</div>
            <table className="w-full text-left">
              <thead className="border-b border-slate-500/15 text-[11px] uppercase text-slate-400">
                <tr>
                  <th className="px-4 py-2">Package</th>
                  <th className="px-4 py-2">Price</th>
                  <th className="px-4 py-2">Sales</th>
                  <th className="px-4 py-2 text-right">Revenue</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-500/15">
                {(metrics?.best_selling_plans || []).length === 0 ? (
                  <tr>
                    <td colSpan={4} className="px-4 py-6 text-center text-slate-400">No activations recorded this month.</td>
                  </tr>
                ) : (
                  metrics!.best_selling_plans.map((p) => (
                    <tr key={p.plan_name}>
                      <td className="px-4 py-2.5 font-bold">{p.plan_name}</td>
                      <td className="px-4 py-2.5 font-mono">{currency} {p.price}</td>
                      <td className="px-4 py-2.5 font-bold">{p.sales}</td>
                      <td className="px-4 py-2.5 text-right font-mono font-bold text-emerald-500">{currency} {p.revenue}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>

        {/* Right: Last 5 Activations & Users by Service Type */}
        <div className="space-y-4">
          <div className="surface-card rounded-xl overflow-hidden">
            <div className="bg-blue-600 text-white px-4 py-2.5 font-bold text-sm">Last 5 Activations</div>
            <div className="divide-y divide-slate-500/15">
              {(metrics?.recent_activations || []).length === 0 ? (
                <div className="p-6 text-center text-slate-400">No activations yet.</div>
              ) : (
                metrics!.recent_activations.map((a) => (
                  <div key={`${a.username}-${a.created_on}`} className="px-4 py-2.5 flex items-center justify-between">
                    <div>
                      <div className="font-bold">{a.username}</div>
                      <div className="text-[11px] text-slate-400">{a.plan_name} • {a.method}</div>
                    </div>
                    <div className="font-mono font-bold text-emerald-500">{currency} {a.amount}</div>
                  </div>
                ))
              )}
            </div>
          </div>

          <div className="surface-card rounded-xl overflow-hidden">
            <div className="bg-blue-600 text-white px-4 py-2.5 font-bold text-sm">Users by Service Type</div>
            <div className="p-4 space-y-2.5">
              {(metrics?.users_by_service_type || []).length === 0 ? (
                <div className="text-center text-slate-400 py-2">No customers yet.</div>
              ) : (
                metrics!.users_by_service_type.map((row) => (
                  <div key={row.service_type} className="space-y-1">
                    <div className="flex justify-between font-bold uppercase text-[11px]">
                      <span>{row.service_type}</span>
                      <span>{row.users} ({row.percentage}%)</span>
                    </div>
                    <div className="h-2 rounded-full bg-slate-500/15 overflow-hidden">
                      <div className="h-full bg-blue-600" style={{ width: `${row.percentage}%` }} />
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

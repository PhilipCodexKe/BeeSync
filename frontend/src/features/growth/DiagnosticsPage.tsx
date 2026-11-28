import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { CheckCircle2, Wrench, XCircle } from "lucide-react";
import { apiRequest } from "@/api/client";
import type { DiagnosticRunOut, RouterItem } from "@/api/types";

const TOOLS = [
  { key: "hotspot_tunneling", group: "Fix Hotspot", label: "Trojans / Anti-Tunneling Hardening", desc: "Blocks SNI/injector bypass tunnels on MikroTik Hotspot." },
  { key: "hotspot_sync_scheduler", group: "Fix Hotspot", label: "Sync Users Scheduler", desc: "Installs resilient RouterOS scheduler for local user sync." },
  { key: "dns_resolve", group: "Fix Hotspot", label: "DNS Not Resolving (.spot)", desc: "Fixes public DNS cache flood & sets .spot Hotspot DNS name." },
  { key: "hotspot_login_page_fix", group: "Fix Hotspot", label: "Default MikroTik Login Page Fix", desc: "Verifies flash/hotspot HTML directory & captive portal files." },
  { key: "pppoe_expired_pool_audit", group: "Fix PPPoE", label: "Expired User Getting Internet", desc: "Audits 192.168.178.0/24 expired pool & firewall bypass blocks." },
  { key: "pppoe_credentials_lookup", group: "Fix PPPoE", label: "Invalid Username or Password Lookup", desc: "Verifies exact case-sensitive subscriber PPPoE credentials." },
];

export function DiagnosticsPage() {
  const [routerId, setRouterId] = useState("");
  const [toolKey, setToolKey] = useState("hotspot_tunneling");
  const [username, setUsername] = useState("");
  const [result, setResult] = useState<DiagnosticRunOut | null>(null);

  const { data: routers = [] } = useQuery<RouterItem[]>({
    queryKey: ["network-routers"],
    queryFn: () => apiRequest<RouterItem[]>("/network/routers"),
  });

  const runDiag = useMutation({
    mutationFn: (applyFix: boolean) =>
      apiRequest<DiagnosticRunOut>("/growth/diagnostics/run", {
        method: "POST",
        body: JSON.stringify({ router_id: routerId, tool_key: toolKey, username, apply_fix: applyFix }),
      }),
    onSuccess: (res) => setResult(res),
  });

  const activeTool = TOOLS.find((t) => t.key === toolKey)!;

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-extrabold flex items-center gap-2">
          <Wrench className="w-6 h-6 text-blue-500" /> 1-Click Fix Hotspot &amp; Fix PPPoE
        </h1>
        <p className="text-xs text-slate-500">
          Circuit-Breaker guarded RouterOS diagnostic scanner &amp; idempotent 1-click remediation runner.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 text-xs">
        <div className="surface-card rounded-xl p-3 space-y-1.5">
          {TOOLS.map((t) => (
            <button
              key={t.key}
              onClick={() => {
                setToolKey(t.key);
                setResult(null);
              }}
              className={`w-full text-left px-3 py-2.5 rounded-lg transition ${
                toolKey === t.key ? "bg-blue-600 text-white" : "hover:bg-blue-500/10"
              }`}
            >
              <div className="text-[10px] uppercase font-bold opacity-75">{t.group}</div>
              <div className="font-bold">{t.label}</div>
            </button>
          ))}
        </div>

        <div className="lg:col-span-2 surface-card rounded-xl p-5 space-y-4">
          <div>
            <div className="text-base font-extrabold">{activeTool.label}</div>
            <p className="text-slate-400 mt-0.5">{activeTool.desc}</p>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <select value={routerId} onChange={(e) => setRouterId(e.target.value)} className="surface-input rounded-lg px-3 py-2">
              <option value="">Select Target Router *</option>
              {routers.map((r) => <option key={r.id} value={r.id}>{r.name} ({r.status})</option>)}
            </select>
            {toolKey === "pppoe_credentials_lookup" && (
              <input value={username} onChange={(e) => setUsername(e.target.value)} placeholder="Customer PPPoE username" className="surface-input rounded-lg px-3 py-2" />
            )}
          </div>

          <div className="flex gap-2">
            <button
              disabled={!routerId || runDiag.isPending}
              onClick={() => runDiag.mutate(false)}
              className="px-4 py-2 rounded-lg bg-slate-600 text-white font-bold disabled:opacity-50"
            >
              Scan Router (Read-Only)
            </button>
            <button
              disabled={!routerId || runDiag.isPending}
              onClick={() => runDiag.mutate(true)}
              className="px-4 py-2 rounded-lg bg-blue-600 text-white font-bold disabled:opacity-50"
            >
              Apply 1-Click Fix
            </button>
          </div>

          {result && (
            <div className="space-y-2 pt-2 border-t border-slate-500/20">
              <div className={`font-bold ${result.overall_ok ? "text-emerald-500" : "text-amber-500"}`}>
                {result.summary}
              </div>
              {result.checks.map((c) => (
                <div key={c.step} className="flex items-start gap-2 rounded-lg bg-slate-500/10 p-2.5">
                  {c.passed ? <CheckCircle2 className="w-4 h-4 text-emerald-500 shrink-0" /> : <XCircle className="w-4 h-4 text-red-500 shrink-0" />}
                  <div>
                    <div className="font-bold">{c.step}</div>
                    <div className="text-slate-400">{c.detail}</div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

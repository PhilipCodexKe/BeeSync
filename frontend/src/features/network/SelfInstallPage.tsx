import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Check, Copy, Download, Shield, Terminal } from "lucide-react";
import { ApiError, apiRequest } from "@/api/client";
import type { OnboardingScriptOut, RouterItem } from "@/api/types";
import { StepUpModal } from "@/components/StepUpModal";

export function SelfInstallPage() {
  const [selectedId, setSelectedId] = useState("");
  const [scriptData, setScriptData] = useState<OnboardingScriptOut | null>(null);
  const [copied, setCopied] = useState(false);
  const [stepUpOpen, setStepUpOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const { data: routers = [] } = useQuery<RouterItem[]>({
    queryKey: ["network-routers"],
    queryFn: () => apiRequest<RouterItem[]>("/network/routers"),
  });

  const genMutation = useMutation({
    mutationFn: (id: string) =>
      apiRequest<OnboardingScriptOut>(`/network/routers/${id}/onboarding-script`, {
        method: "POST",
      }),
    onSuccess: (data) => {
      setScriptData(data);
      setError(null);
    },
    onError: (err) => {
      if (err instanceof ApiError && err.status === 403 && err.message.toLowerCase().includes("step-up")) {
        setStepUpOpen(true);
        return;
      }
      setError(err instanceof ApiError ? err.message : "Failed to generate script.");
    },
  });

  const handleCopy = () => {
    if (!scriptData) return;
    void navigator.clipboard.writeText(scriptData.script_rsc);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const handleDownload = () => {
    if (!scriptData) return;
    const blob = new Blob([scriptData.script_rsc], { type: "text/plain" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `beesync-${scriptData.router_name.toLowerCase().replace(/\s+/g, "-")}.rsc`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-4 max-w-4xl">
      <div>
        <h1 className="text-2xl font-extrabold flex items-center gap-2">
          <Terminal className="w-6 h-6 text-blue-500" /> WireGuard &amp; OpenVPN Self Install
        </h1>
        <p className="text-xs text-slate-500">
          Zero-touch MikroTik onboarding with per-router Curve25519 keys, isolated /32 tunnel IPs, and firewall lock-down.
        </p>
      </div>

      <div className="surface-card rounded-xl p-5 space-y-4 text-xs">
        <div className="flex flex-col sm:flex-row gap-3">
          <select
            value={selectedId}
            onChange={(e) => setSelectedId(e.target.value)}
            className="flex-1 surface-input rounded-lg px-3 py-2"
          >
            <option value="">-- Select a Router --</option>
            {routers.map((r) => (
              <option key={r.id} value={r.id}>
                {r.name} ({r.tunnel_type.toUpperCase()} • {r.wg_assigned_ip || r.ip_address})
              </option>
            ))}
          </select>
          <button
            disabled={!selectedId || genMutation.isPending}
            onClick={() => genMutation.mutate(selectedId)}
            className="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white font-bold inline-flex items-center gap-2"
          >
            <Shield className="w-4 h-4" />
            {genMutation.isPending ? "Generating..." : "Generate .RSC Onboarding Script"}
          </button>
        </div>

        {error && <div className="text-red-400 font-semibold">{error}</div>}

        {scriptData && (
          <div className="space-y-3 pt-2">
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <div className="rounded-lg bg-slate-500/10 p-3">
                <div className="text-[10px] uppercase text-slate-400 font-bold">Tunnel Mode</div>
                <div className="font-bold uppercase mt-0.5">{scriptData.tunnel_type}</div>
              </div>
              <div className="rounded-lg bg-slate-500/10 p-3">
                <div className="text-[10px] uppercase text-slate-400 font-bold">Isolated /32 IP</div>
                <div className="font-mono font-bold mt-0.5">{scriptData.wg_assigned_ip || "Dynamic"}</div>
              </div>
              <div className="rounded-lg bg-slate-500/10 p-3">
                <div className="text-[10px] uppercase text-slate-400 font-bold">WireGuard Public Key</div>
                <div className="font-mono truncate mt-0.5" title={scriptData.wg_public_key}>
                  {scriptData.wg_public_key}
                </div>
              </div>
            </div>

            <div className="flex items-center justify-between">
              <span className="font-bold">Paste directly into MikroTik WinBox → New Terminal:</span>
              <div className="space-x-2">
                <button
                  onClick={handleCopy}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded bg-blue-600/15 text-blue-500 font-bold"
                >
                  {copied ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
                  {copied ? "Copied!" : "Copy Script"}
                </button>
                <button
                  onClick={handleDownload}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded bg-emerald-500/15 text-emerald-500 font-bold"
                >
                  <Download className="w-3.5 h-3.5" /> Download .rsc
                </button>
              </div>
            </div>

            <pre className="rounded-xl bg-slate-950 text-emerald-300 p-4 overflow-x-auto text-[11px] leading-relaxed font-mono">
              {scriptData.script_rsc}
            </pre>
          </div>
        )}
      </div>

      <StepUpModal
        open={stepUpOpen}
        onClose={() => setStepUpOpen(false)}
        title="Unlock Onboarding Script"
        onVerified={() => {
          setStepUpOpen(false);
          if (selectedId) genMutation.mutate(selectedId);
        }}
      />
    </div>
  );
}

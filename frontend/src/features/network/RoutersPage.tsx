import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  GitBranch,
  Plus,
  RefreshCw,
  Router as RouterIcon,
  Search,
  Shield,
  Terminal,
  Trash2,
  X,
} from "lucide-react";
import { ApiError, apiRequest } from "@/api/client";
import type { RouterItem } from "@/api/types";
import { StepUpModal } from "@/components/StepUpModal";

export function RoutersPage() {
  const qc = useQueryClient();
  const [search, setSearch] = useState("");
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<RouterItem | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Step-up modal state
  const [stepUpOpen, setStepUpOpen] = useState(false);
  const [pendingAction, setPendingAction] = useState<(() => void) | null>(null);

  // Form fields
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [ipAddress, setIpAddress] = useState("");
  const [apiPort, setApiPort] = useState(8728);
  const [restPort, setRestPort] = useState(443);
  const [transportMode, setTransportMode] = useState("rest_v7");
  const [tunnelType, setTunnelType] = useState("wireguard");
  const [apiUsername, setApiUsername] = useState("beesync");
  const [apiPassword, setApiPassword] = useState("");

  const { data: routers = [], isLoading } = useQuery<RouterItem[]>({
    queryKey: ["network-routers", search],
    queryFn: () => apiRequest<RouterItem[]>(`/network/routers?search=${encodeURIComponent(search)}`),
  });

  const openCreate = () => {
    setEditing(null);
    setName("");
    setDescription("");
    setIpAddress("");
    setApiPort(8728);
    setRestPort(443);
    setTransportMode("rest_v7");
    setTunnelType("wireguard");
    setApiUsername("beesync");
    setApiPassword("");
    setFormError(null);
    setModalOpen(true);
  };

  const openEdit = (r: RouterItem) => {
    setEditing(r);
    setName(r.name);
    setDescription(r.description);
    setIpAddress(r.ip_address);
    setApiPort(r.api_port);
    setRestPort(r.rest_port);
    setTransportMode(r.transport_mode);
    setTunnelType(r.tunnel_type);
    setApiUsername(r.api_username);
    setApiPassword("");
    setFormError(null);
    setModalOpen(true);
  };

  const saveMutation = useMutation({
    mutationFn: async () => {
      if (editing) {
        const body: Record<string, unknown> = {
          name,
          description,
          ip_address: ipAddress,
          api_port: apiPort,
          rest_port: restPort,
          transport_mode: transportMode,
          tunnel_type: tunnelType,
          api_username: apiUsername,
        };
        if (apiPassword.trim()) body.api_password = apiPassword;
        return apiRequest<RouterItem>(`/network/routers/${editing.id}`, {
          method: "PATCH",
          body: JSON.stringify(body),
        });
      }
      return apiRequest<RouterItem>("/network/routers", {
        method: "POST",
        body: JSON.stringify({
          name,
          description,
          ip_address: ipAddress,
          api_port: apiPort,
          rest_port: restPort,
          transport_mode: transportMode,
          tunnel_type: tunnelType,
          api_username: apiUsername,
          api_password: apiPassword,
        }),
      });
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["network-routers"] });
      qc.invalidateQueries({ queryKey: ["network-summary"] });
      setModalOpen(false);
      setNotice("Router saved with AES-256-GCM encrypted credentials.");
    },
    onError: (err) => {
      if (err instanceof ApiError && err.status === 403 && err.message.toLowerCase().includes("step-up")) {
        setPendingAction(() => () => saveMutation.mutate());
        setStepUpOpen(true);
        return;
      }
      setFormError(err instanceof ApiError ? err.message : "Failed to save router.");
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => apiRequest(`/network/routers/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["network-routers"] });
      qc.invalidateQueries({ queryKey: ["network-summary"] });
    },
    onError: (err, id) => {
      if (err instanceof ApiError && err.status === 403 && err.message.toLowerCase().includes("step-up")) {
        setPendingAction(() => () => deleteMutation.mutate(id));
        setStepUpOpen(true);
      }
    },
  });

  const pollMutation = useMutation({
    mutationFn: (id: string) =>
      apiRequest<{ detail: string }>(`/network/routers/${id}/poll-health`, { method: "POST" }),
    onSuccess: (res) => {
      setNotice(res.detail);
      setTimeout(() => qc.invalidateQueries({ queryKey: ["network-routers"] }), 800);
    },
  });

  const statusColor = (status: string) => {
    if (status === "online") return "bg-emerald-500/15 text-emerald-500";
    if (status === "offline") return "bg-red-500/15 text-red-500";
    return "bg-amber-500/15 text-amber-500";
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold flex items-center gap-2">
            <RouterIcon className="w-6 h-6 text-blue-500" /> Network Routers
          </h1>
          <p className="text-xs text-slate-500">
            Cache-first telemetry • AES-256-GCM credentials • Step-Up Auth protected • Circuit Breaker guarded
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Link
            to="/network/topology"
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg surface-card text-xs font-bold hover:border-blue-500"
          >
            <GitBranch className="w-4 h-4 text-blue-500" /> Router Tree
          </Link>
          <Link
            to="/network/self-install"
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg surface-card text-xs font-bold hover:border-blue-500"
          >
            <Terminal className="w-4 h-4 text-blue-500" /> WireGuard Self Install
          </Link>
          <button
            onClick={openCreate}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-xs font-bold"
          >
            <Plus className="w-4 h-4" /> Add Router
          </button>
        </div>
      </div>

      {notice && (
        <div className="rounded-lg bg-blue-500/15 border border-blue-500/30 px-4 py-2.5 text-xs text-blue-500 font-semibold flex justify-between">
          <span>{notice}</span>
          <button onClick={() => setNotice(null)}>×</button>
        </div>
      )}

      <div className="surface-card rounded-xl p-3 flex items-center gap-2">
        <Search className="w-4 h-4 text-slate-400" />
        <input
          type="text"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search router name or IP..."
          className="bg-transparent text-sm flex-1 focus:outline-none"
        />
      </div>

      <div className="surface-card rounded-xl overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-blue-600 text-white uppercase tracking-wider">
            <tr>
              <th className="px-4 py-3">Router</th>
              <th className="px-4 py-3">Tunnel / IP</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3">Cached Health</th>
              <th className="px-4 py-3">Online (HS / PPP / St)</th>
              <th className="px-4 py-3">Credentials</th>
              <th className="px-4 py-3 text-right">Manage</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-500/15">
            {isLoading ? (
              <tr>
                <td colSpan={7} className="px-4 py-8 text-center text-slate-400">
                  Loading routers...
                </td>
              </tr>
            ) : routers.length === 0 ? (
              <tr>
                <td colSpan={7} className="px-4 py-10 text-center text-slate-400">
                  No routers added yet. Click <strong>Add Router</strong> (use{" "}
                  <code>Simulated Router (Dev/Test)</code> to test health polling &amp; backups right now!).
                </td>
              </tr>
            ) : (
              routers.map((r) => (
                <tr key={r.id} className="hover:bg-blue-500/5">
                  <td className="px-4 py-3">
                    <div className="font-bold">{r.name}</div>
                    <div className="text-[11px] text-slate-400">{r.routeros_version || r.transport_mode}</div>
                  </td>
                  <td className="px-4 py-3 font-mono">
                    <div>{r.wg_assigned_ip || r.ip_address}</div>
                    <div className="text-[11px] text-slate-400 uppercase">{r.tunnel_type}</div>
                  </td>
                  <td className="px-4 py-3">
                    <span className={`px-2 py-0.5 rounded-full font-bold uppercase text-[10px] ${statusColor(r.status)}`}>
                      {r.status}
                    </span>
                    {r.last_error && (
                      <div className="text-[10px] text-red-400 max-w-[160px] truncate mt-0.5" title={r.last_error}>
                        {r.last_error}
                      </div>
                    )}
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex items-center gap-2">
                      <Activity className="w-3.5 h-3.5 text-blue-500" />
                      <span>
                        CPU {r.cpu_load}% • RAM {r.memory_used_pct}%
                      </span>
                    </div>
                    <div className="text-[11px] text-slate-400">Uptime: {r.uptime_str || "—"}</div>
                  </td>
                  <td className="px-4 py-3 font-mono font-bold">
                    {r.active_hotspot_count} / {r.active_pppoe_count} / {r.active_static_count}
                  </td>
                  <td className="px-4 py-3 font-mono text-[11px]">
                    <div>{r.api_username}</div>
                    <div className="text-slate-400">{r.api_password_hint}</div>
                  </td>
                  <td className="px-4 py-3 text-right space-x-1.5 whitespace-nowrap">
                    <button
                      onClick={() => pollMutation.mutate(r.id)}
                      className="inline-flex items-center gap-1 px-2 py-1 rounded bg-emerald-500/15 text-emerald-500 font-semibold hover:bg-emerald-500/25"
                      title="Queue background health poll"
                    >
                      <RefreshCw className="w-3 h-3" /> Poll
                    </button>
                    <button
                      onClick={() => openEdit(r)}
                      className="px-2.5 py-1 rounded bg-blue-600/15 text-blue-500 font-semibold hover:bg-blue-600/25"
                    >
                      Edit
                    </button>
                    <button
                      onClick={() => {
                        if (window.confirm(`Move router '${r.name}' to Recycle Bin?`)) {
                          deleteMutation.mutate(r.id);
                        }
                      }}
                      className="p-1.5 rounded bg-red-500/15 text-red-500 hover:bg-red-500/25 align-middle"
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

      {/* Add / Edit Router Modal */}
      {modalOpen && (
        <div className="fixed inset-0 z-40 bg-black/60 flex items-center justify-center p-4">
          <div className="surface-card rounded-2xl w-full max-w-xl p-6 shadow-2xl">
            <div className="flex items-center justify-between pb-3 border-b border-slate-500/20">
              <h2 className="text-base font-extrabold flex items-center gap-2">
                <Shield className="w-5 h-5 text-blue-500" />
                {editing ? `Edit Router: ${editing.name}` : "Add MikroTik / FreeispOS Router"}
              </h2>
              <button onClick={() => setModalOpen(false)} className="p-1 rounded hover:bg-slate-500/15">
                <X className="w-4 h-4" />
              </button>
            </div>

            {formError && (
              <div className="mt-3 rounded-lg bg-red-500/15 border border-red-500/30 p-2.5 text-xs text-red-400">
                {formError}
              </div>
            )}

            <form
              onSubmit={(e) => {
                e.preventDefault();
                saveMutation.mutate();
              }}
              className="mt-4 space-y-3 text-xs"
            >
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block font-bold mb-1">Router Name *</label>
                  <input
                    type="text"
                    required
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="e.g. Westlands-Core-01"
                    className="w-full surface-input rounded-lg px-3 py-2"
                  />
                </div>
                <div>
                  <label className="block font-bold mb-1">IP Address / Host *</label>
                  <input
                    type="text"
                    required
                    value={ipAddress}
                    onChange={(e) => setIpAddress(e.target.value)}
                    placeholder="e.g. 10.200.1.2 or public IP"
                    className="w-full surface-input rounded-lg px-3 py-2 font-mono"
                  />
                </div>
                <div>
                  <label className="block font-bold mb-1">Tunnel Type</label>
                  <select
                    value={tunnelType}
                    onChange={(e) => setTunnelType(e.target.value)}
                    className="w-full surface-input rounded-lg px-3 py-2"
                  >
                    <option value="wireguard">WireGuard (RouterOS v7+ Recommended)</option>
                    <option value="openvpn">OpenVPN (RouterOS v6 Fallback)</option>
                    <option value="direct">Direct Public IP</option>
                  </select>
                </div>
                <div>
                  <label className="block font-bold mb-1">Transport Mode</label>
                  <select
                    value={transportMode}
                    onChange={(e) => setTransportMode(e.target.value)}
                    className="w-full surface-input rounded-lg px-3 py-2"
                  >
                    <option value="rest_v7">RouterOS v7 REST API</option>
                    <option value="api_legacy">RouterOS Legacy API (8728)</option>
                    <option value="mock">Simulated Router (Dev/Test)</option>
                  </select>
                </div>
                <div>
                  <label className="block font-bold mb-1">API Username *</label>
                  <input
                    type="text"
                    required
                    value={apiUsername}
                    onChange={(e) => setApiUsername(e.target.value)}
                    className="w-full surface-input rounded-lg px-3 py-2 font-mono"
                  />
                </div>
                <div>
                  <label className="block font-bold mb-1">
                    API Password {editing ? "(leave blank to keep)" : "* (AES-256-GCM)"}
                  </label>
                  <input
                    type="password"
                    required={!editing}
                    minLength={6}
                    value={apiPassword}
                    onChange={(e) => setApiPassword(e.target.value)}
                    className="w-full surface-input rounded-lg px-3 py-2"
                  />
                </div>
                <div>
                  <label className="block font-bold mb-1">API Port</label>
                  <input
                    type="number"
                    value={apiPort}
                    onChange={(e) => setApiPort(Number(e.target.value))}
                    className="w-full surface-input rounded-lg px-3 py-2 font-mono"
                  />
                </div>
                <div>
                  <label className="block font-bold mb-1">REST Port (RoS 7)</label>
                  <input
                    type="number"
                    value={restPort}
                    onChange={(e) => setRestPort(Number(e.target.value))}
                    className="w-full surface-input rounded-lg px-3 py-2 font-mono"
                  />
                </div>
              </div>

              <div>
                <label className="block font-bold mb-1">Description / Site Notes</label>
                <input
                  type="text"
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  placeholder="Optional tower or POP notes"
                  className="w-full surface-input rounded-lg px-3 py-2"
                />
              </div>

              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setModalOpen(false)}
                  className="px-4 py-2 rounded-lg bg-slate-500/15 font-bold"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={saveMutation.isPending}
                  className="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white font-bold"
                >
                  {saveMutation.isPending ? "Saving..." : "Save Router"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      <StepUpModal
        open={stepUpOpen}
        onClose={() => {
          setStepUpOpen(false);
          setPendingAction(null);
        }}
        onVerified={() => {
          setStepUpOpen(false);
          const fn = pendingAction;
          setPendingAction(null);
          if (fn) fn();
        }}
      />
    </div>
  );
}

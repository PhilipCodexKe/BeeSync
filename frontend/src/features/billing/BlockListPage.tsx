import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Ban, Trash2 } from "lucide-react";
import { ApiError, apiRequest } from "@/api/client";
import type { BlockedEntityItem } from "@/api/types";

export function BlockListPage() {
  const qc = useQueryClient();
  const [macVal, setMacVal] = useState("");
  const [macName, setMacName] = useState("");
  const [macReason, setMacReason] = useState("");
  const [phoneVal, setPhoneVal] = useState("");
  const [phoneName, setPhoneName] = useState("");
  const [phoneReason, setPhoneReason] = useState("");
  const [error, setError] = useState<string | null>(null);

  const { data: items = [] } = useQuery<BlockedEntityItem[]>({
    queryKey: ["billing-blocked"],
    queryFn: () => apiRequest<BlockedEntityItem[]>("/billing/blocked"),
  });

  const addBlock = useMutation({
    mutationFn: (payload: { block_type: string; value: string; name: string; reason: string }) =>
      apiRequest("/billing/blocked", { method: "POST", body: JSON.stringify(payload) }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["billing-blocked"] });
      setMacVal("");
      setMacName("");
      setMacReason("");
      setPhoneVal("");
      setPhoneName("");
      setPhoneReason("");
      setError(null);
    },
    onError: (err) => setError(err instanceof ApiError ? err.message : "Failed to block."),
  });

  const removeBlock = useMutation({
    mutationFn: (id: string) => apiRequest(`/billing/blocked/${id}`, { method: "DELETE" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["billing-blocked"] }),
  });

  const macs = items.filter((i) => i.block_type === "mac");
  const phones = items.filter((i) => i.block_type === "phone");

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-extrabold flex items-center gap-2">
          <Ban className="w-6 h-6 text-red-500" /> Payment Block List
        </h1>
        <p className="text-xs text-slate-500">
          Blocks abusive devices (MAC) and phone numbers from purchasing or activating plans across Captive Portal, Customer Portal &amp; Admin recharge.
        </p>
      </div>

      {error && <div className="rounded-lg bg-red-500/15 text-red-400 px-4 py-2 text-xs font-semibold">{error}</div>}

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            addBlock.mutate({ block_type: "mac", value: macVal, name: macName, reason: macReason });
          }}
          className="surface-card rounded-xl p-4 space-y-2.5"
        >
          <div className="font-bold text-sm">Block a Device (MAC)</div>
          <input required value={macVal} onChange={(e) => setMacVal(e.target.value)} placeholder="AA:BB:CC:DD:EE:FF" className="w-full surface-input rounded-lg px-3 py-2 font-mono" />
          <input value={macName} onChange={(e) => setMacName(e.target.value)} placeholder="Device owner (optional)" className="w-full surface-input rounded-lg px-3 py-2" />
          <input value={macReason} onChange={(e) => setMacReason(e.target.value)} placeholder="Internal reason" className="w-full surface-input rounded-lg px-3 py-2" />
          <button type="submit" className="px-4 py-2 rounded-lg bg-red-600 text-white font-bold">Block Device</button>
        </form>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            addBlock.mutate({ block_type: "phone", value: phoneVal, name: phoneName, reason: phoneReason });
          }}
          className="surface-card rounded-xl p-4 space-y-2.5"
        >
          <div className="font-bold text-sm">Block a Phone Number</div>
          <input required value={phoneVal} onChange={(e) => setPhoneVal(e.target.value)} placeholder="0712345678 or 254712345678" className="w-full surface-input rounded-lg px-3 py-2 font-mono" />
          <input value={phoneName} onChange={(e) => setPhoneName(e.target.value)} placeholder="Name (optional)" className="w-full surface-input rounded-lg px-3 py-2" />
          <input value={phoneReason} onChange={(e) => setPhoneReason(e.target.value)} placeholder="Internal reason" className="w-full surface-input rounded-lg px-3 py-2" />
          <button type="submit" className="px-4 py-2 rounded-lg bg-red-600 text-white font-bold">Block Number</button>
        </form>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
        {[
          { title: `Blocked Devices (${macs.length})`, rows: macs },
          { title: `Blocked Numbers (${phones.length})`, rows: phones },
        ].map((grp) => (
          <div key={grp.title} className="surface-card rounded-xl overflow-hidden">
            <div className="bg-slate-800 text-white px-4 py-2.5 font-bold">{grp.title}</div>
            <table className="w-full text-left">
              <tbody className="divide-y divide-slate-500/15">
                {grp.rows.length === 0 ? (
                  <tr>
                    <td className="px-4 py-6 text-center text-slate-400">None blocked.</td>
                  </tr>
                ) : (
                  grp.rows.map((r) => (
                    <tr key={r.id}>
                      <td className="px-4 py-2.5 font-mono font-bold">{r.display_value}</td>
                      <td className="px-4 py-2.5 text-slate-400">{r.reason || r.name || "—"}</td>
                      <td className="px-4 py-2.5 text-right">
                        <button onClick={() => removeBlock.mutate(r.id)} className="p-1 rounded bg-red-500/15 text-red-500">
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        ))}
      </div>
    </div>
  );
}

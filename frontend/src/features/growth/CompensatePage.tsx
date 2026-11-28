import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Clock } from "lucide-react";
import { apiRequest } from "@/api/client";
import type { RouterItem } from "@/api/types";

export function CompensatePage() {
  const nowIso = new Date().toISOString().slice(0, 16);
  const hourAgoIso = new Date(Date.now() - 3600_000).toISOString().slice(0, 16);

  const [start, setStart] = useState(hourAgoIso);
  const [end, setEnd] = useState(nowIso);
  const [serviceType, setServiceType] = useState("all");
  const [routerId, setRouterId] = useState("");
  const [addMinutes, setAddMinutes] = useState(60);
  const [skipOfflineDays, setSkipOfflineDays] = useState(7);
  const [reason, setReason] = useState("ISP outage compensation");
  const [notifySms, setNotifySms] = useState(false);
  const [preview, setPreview] = useState<{ affected_count: number; skipped_offline_routers: number; sample_usernames: string[] } | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const { data: routers = [] } = useQuery<RouterItem[]>({
    queryKey: ["network-routers"],
    queryFn: () => apiRequest<RouterItem[]>("/network/routers"),
  });

  const body = () => ({
    outage_start: new Date(start).toISOString(),
    outage_end: new Date(end).toISOString(),
    service_type: serviceType,
    router_id: routerId || null,
    add_minutes: addMinutes,
    skip_offline_days: skipOfflineDays,
    reason,
    notify_sms: notifySms,
  });

  const previewMut = useMutation({
    mutationFn: () =>
      apiRequest<{ affected_count: number; skipped_offline_routers: number; sample_usernames: string[] }>(
        "/growth/compensate/preview",
        { method: "POST", body: JSON.stringify(body()) }
      ),
    onSuccess: (res) => setPreview(res),
  });

  const applyMut = useMutation({
    mutationFn: () =>
      apiRequest<{ detail: string }>("/growth/compensate/apply", {
        method: "POST",
        body: JSON.stringify(body()),
      }),
    onSuccess: (res) => setNotice(res.detail),
  });

  return (
    <div className="space-y-4 max-w-3xl">
      <div>
        <h1 className="text-2xl font-extrabold flex items-center gap-2">
          <Clock className="w-6 h-6 text-blue-500" /> Outage Compensation
        </h1>
        <p className="text-xs text-slate-500">
          Preview affected subscribers inside an outage window, skip long-offline routers, extend expiry, and optionally send apology SMS.
        </p>
      </div>

      {notice && <div className="rounded-lg bg-emerald-500/15 text-emerald-500 px-4 py-2 text-xs font-semibold">{notice}</div>}

      <div className="surface-card rounded-xl p-5 space-y-4 text-xs">
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label className="block font-bold mb-1">Outage Start *</label>
            <input type="datetime-local" value={start} onChange={(e) => setStart(e.target.value)} className="w-full surface-input rounded-lg px-3 py-2" />
          </div>
          <div>
            <label className="block font-bold mb-1">Outage End *</label>
            <input type="datetime-local" value={end} onChange={(e) => setEnd(e.target.value)} className="w-full surface-input rounded-lg px-3 py-2" />
          </div>
          <div>
            <label className="block font-bold mb-1">Service Type</label>
            <select value={serviceType} onChange={(e) => setServiceType(e.target.value)} className="w-full surface-input rounded-lg px-3 py-2">
              <option value="all">All Service Types</option>
              <option value="hotspot">Hotspot</option>
              <option value="pppoe">PPPoE</option>
              <option value="static">Static</option>
            </select>
          </div>
          <div>
            <label className="block font-bold mb-1">Router</label>
            <select value={routerId} onChange={(e) => setRouterId(e.target.value)} className="w-full surface-input rounded-lg px-3 py-2">
              <option value="">All Routers</option>
              {routers.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
            </select>
          </div>
        </div>

        <div>
          <label className="block font-bold mb-1">Add Time (minutes)</label>
          <div className="flex flex-wrap items-center gap-2">
            <input type="number" min={1} value={addMinutes} onChange={(e) => setAddMinutes(Number(e.target.value))} className="w-28 surface-input rounded-lg px-3 py-2 font-mono" />
            {[30, 60, 180, 360, 720, 1440].map((m) => (
              <button type="button" key={m} onClick={() => setAddMinutes(m)} className="px-2.5 py-1 rounded bg-slate-500/15 font-bold hover:bg-blue-600/20">
                {m < 60 ? `${m}m` : m === 1440 ? "1 day" : `${m / 60}h`}
              </button>
            ))}
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label className="block font-bold mb-1">Audit Reason / Note</label>
            <input value={reason} onChange={(e) => setReason(e.target.value)} className="w-full surface-input rounded-lg px-3 py-2" />
          </div>
          <div>
            <label className="block font-bold mb-1">Skip Routers Offline &gt; N Days</label>
            <input type="number" min={0} value={skipOfflineDays} onChange={(e) => setSkipOfflineDays(Number(e.target.value))} className="w-full surface-input rounded-lg px-3 py-2 font-mono" />
          </div>
        </div>

        <label className="inline-flex items-center gap-2 cursor-pointer font-semibold">
          <input type="checkbox" checked={notifySms} onChange={(e) => setNotifySms(e.target.checked)} />
          Notify affected customers via SMS (GSM-7 sanitized)
        </label>

        {preview && (
          <div className="rounded-lg bg-blue-500/10 border border-blue-500/30 p-3">
            <strong>{preview.affected_count} affected subscription(s)</strong> (skipped {preview.skipped_offline_routers} long-offline routers).
            {preview.sample_usernames.length > 0 && (
              <div className="text-[11px] text-slate-400 mt-1">Sample: {preview.sample_usernames.join(", ")}</div>
            )}
          </div>
        )}

        <div className="flex gap-2">
          <button onClick={() => previewMut.mutate()} className="px-4 py-2 rounded-lg bg-slate-600 text-white font-bold">
            Preview Affected Users
          </button>
          <button
            onClick={() => {
              if (window.confirm(`Extend affected users by ${addMinutes} minutes?`)) applyMut.mutate();
            }}
            className="px-4 py-2 rounded-lg bg-blue-600 text-white font-bold"
          >
            Apply Compensation
          </button>
        </div>
      </div>
    </div>
  );
}

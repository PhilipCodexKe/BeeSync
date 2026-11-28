import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, RefreshCw, Send } from "lucide-react";
import { apiRequest } from "@/api/client";
import type { CampaignItem, OutboxSummary } from "@/api/types";

export function NotificationsPage() {
  const qc = useQueryClient();
  const [name, setName] = useState("Customer Update");
  const [channel, setChannel] = useState("sms");
  const [audience, setAudience] = useState("all");
  const [message, setMessage] = useState("Hello [[name]], thank you for choosing [[company_name]]!");
  const [dryRun, setDryRun] = useState(true);
  const [notice, setNotice] = useState<string | null>(null);

  const { data: campaigns = [] } = useQuery<CampaignItem[]>({
    queryKey: ["comms-campaigns"],
    queryFn: () => apiRequest<CampaignItem[]>("/comms/campaigns"),
  });

  const { data: outbox } = useQuery<OutboxSummary>({
    queryKey: ["comms-outbox"],
    queryFn: () => apiRequest<OutboxSummary>("/comms/outbox"),
  });

  const sendCamp = useMutation({
    mutationFn: () =>
      apiRequest<CampaignItem>("/comms/campaigns", {
        method: "POST",
        body: JSON.stringify({
          name,
          channel,
          audience,
          message_template: message,
          is_dry_run: dryRun,
        }),
      }),
    onSuccess: (c) => {
      setNotice(`Campaign '${c.name}' queued for ${c.total_count} recipient(s) on the low-priority BULK lane!`);
      qc.invalidateQueries({ queryKey: ["comms-campaigns"] });
      qc.invalidateQueries({ queryKey: ["comms-outbox"] });
    },
  });

  const retryFailed = useMutation({
    mutationFn: () => apiRequest<{ detail: string }>("/comms/outbox/retry-failed", { method: "POST" }),
    onSuccess: (res) => {
      setNotice(res.detail);
      qc.invalidateQueries({ queryKey: ["comms-outbox"] });
    },
  });

  return (
    <div className="space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold flex items-center gap-2">
            <Bell className="w-6 h-6 text-blue-500" /> Notifications &amp; Bulk Messaging
          </h1>
          <p className="text-xs text-slate-500">
            Resumable chunked campaigns on the BULK lane • Automatic GSM-7 SMS sanitizer • 1-click Retry Failed (excludes WhatsApp)
          </p>
        </div>
        <button
          onClick={() => retryFailed.mutate()}
          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-amber-600 text-white text-xs font-bold"
        >
          <RefreshCw className="w-3.5 h-3.5" /> Retry Failed (Non-WA)
        </button>
      </div>

      {notice && <div className="rounded-lg bg-emerald-500/15 text-emerald-500 px-4 py-2 text-xs font-semibold">{notice}</div>}

      {/* Outbox KPIs */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <div className="surface-card rounded-xl p-3">
          <div className="text-[10px] uppercase font-bold text-slate-400">Total Messages</div>
          <div className="text-xl font-extrabold">{outbox?.total ?? 0}</div>
        </div>
        <div className="surface-card rounded-xl p-3">
          <div className="text-[10px] uppercase font-bold text-slate-400">Sent / Dry Run</div>
          <div className="text-xl font-extrabold text-emerald-500">{outbox?.sent ?? 0}</div>
        </div>
        <div className="surface-card rounded-xl p-3">
          <div className="text-[10px] uppercase font-bold text-slate-400">Pending</div>
          <div className="text-xl font-extrabold text-amber-500">{outbox?.pending ?? 0}</div>
        </div>
        <div className="surface-card rounded-xl p-3">
          <div className="text-[10px] uppercase font-bold text-slate-400">Failed</div>
          <div className="text-xl font-extrabold text-red-500">{outbox?.failed ?? 0}</div>
        </div>
      </div>

      {/* Campaign Composer */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          sendCamp.mutate();
        }}
        className="surface-card rounded-xl p-5 space-y-3 text-xs"
      >
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <div>
            <label className="block font-bold mb-1">Campaign Name</label>
            <input required value={name} onChange={(e) => setName(e.target.value)} className="w-full surface-input rounded-lg px-3 py-2" />
          </div>
          <div>
            <label className="block font-bold mb-1">Channel</label>
            <select value={channel} onChange={(e) => setChannel(e.target.value)} className="w-full surface-input rounded-lg px-3 py-2">
              <option value="sms">SMS (GSM-7 auto-sanitized)</option>
              <option value="whatsapp">WhatsApp (full UTF-8)</option>
              <option value="email">Email</option>
              <option value="app_inbox">App Inbox (Free)</option>
            </select>
          </div>
          <div>
            <label className="block font-bold mb-1">Audience Cohort</label>
            <select value={audience} onChange={(e) => setAudience(e.target.value)} className="w-full surface-input rounded-lg px-3 py-2">
              <option value="all">All Customers</option>
              <option value="active">Active Subscribers</option>
              <option value="expired">Expired Subscribers</option>
              <option value="hotspot">Hotspot Only</option>
              <option value="pppoe">PPPoE Only</option>
              <option value="static">Static Only</option>
            </select>
          </div>
        </div>

        <div>
          <label className="block font-bold mb-1">
            Message Template (Placeholders: <code>[[name]]</code>, <code>[[user_name]]</code>, <code>[[phone]]</code>, <code>[[company_name]]</code>)
          </label>
          <textarea rows={3} required value={message} onChange={(e) => setMessage(e.target.value)} className="w-full surface-input rounded-lg px-3 py-2" />
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2">
          <label className="inline-flex items-center gap-2 cursor-pointer font-semibold">
            <input type="checkbox" checked={dryRun} onChange={(e) => setDryRun(e.target.checked)} />
            Testing mode (dry run — no real SMS credits spent)
          </label>
          <button type="submit" disabled={sendCamp.isPending} className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-blue-600 text-white font-bold">
            <Send className="w-3.5 h-3.5" /> Queue Campaign
          </button>
        </div>
      </form>

      {/* Recent Campaigns & Outbox */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 text-xs">
        <div className="surface-card rounded-xl overflow-hidden">
          <div className="bg-blue-600 text-white px-4 py-2.5 font-bold">Recent Campaigns ({campaigns.length})</div>
          <div className="divide-y divide-slate-500/15">
            {campaigns.map((c) => (
              <div key={c.id} className="px-4 py-2.5 flex justify-between">
                <div>
                  <div className="font-bold">{c.name}</div>
                  <div className="text-[11px] text-slate-400 uppercase">{c.channel} • {c.audience_filter} {c.is_dry_run ? "• DRY RUN" : ""}</div>
                </div>
                <div className="text-right font-mono">
                  <div className="font-bold">{c.sent_count} / {c.total_count}</div>
                  <div className="text-[10px] uppercase text-blue-500">{c.status}</div>
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="surface-card rounded-xl overflow-hidden">
          <div className="bg-blue-600 text-white px-4 py-2.5 font-bold">Recent Outbox Deliveries</div>
          <div className="divide-y divide-slate-500/15 max-h-80 overflow-y-auto">
            {(outbox?.items || []).map((m) => (
              <div key={m.id} className="px-4 py-2.5">
                <div className="flex justify-between font-bold">
                  <span>{m.recipient_name || m.recipient}</span>
                  <span className="uppercase text-[10px] text-emerald-500">{m.status}</span>
                </div>
                <div className="text-[11px] text-slate-400 truncate">{m.rendered_body}</div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}

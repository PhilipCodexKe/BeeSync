import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, Save, Wifi } from "lucide-react";
import { apiRequest } from "@/api/client";
import type { PortalConfigItem, RouterItem } from "@/api/types";

const COLORS = ["blue", "green", "orange", "red", "brown", "black", "yellow", "pink"];

export function HotspotPortalPage() {
  const qc = useQueryClient();
  const [previewKey, setPreviewKey] = useState(0);
  const [notice, setNotice] = useState<string | null>(null);

  const [pageTitle, setPageTitle] = useState("");
  const [tagline, setTagline] = useState("");
  const [supportPhone, setSupportPhone] = useState("");
  const [colorScheme, setColorScheme] = useState("blue");
  const [routerId, setRouterId] = useState("");
  const [enableVouchers, setEnableVouchers] = useState(true);
  const [enableTvBinding, setEnableTvBinding] = useState(true);
  const [askMpesaName, setAskMpesaName] = useState(true);
  const [enableFaq, setEnableFaq] = useState(true);
  const [enableTrial, setEnableTrial] = useState(false);

  const { data: cfg } = useQuery<PortalConfigItem>({
    queryKey: ["comms-portal-config"],
    queryFn: () => apiRequest<PortalConfigItem>("/comms/portal-config"),
  });

  const { data: routers = [] } = useQuery<RouterItem[]>({
    queryKey: ["network-routers"],
    queryFn: () => apiRequest<RouterItem[]>("/network/routers"),
  });

  useEffect(() => {
    if (cfg) {
      setPageTitle(cfg.page_title);
      setTagline(cfg.tagline);
      setSupportPhone(cfg.support_phone);
      setColorScheme(cfg.color_scheme);
      setRouterId(cfg.router_id || "");
      setEnableVouchers(cfg.enable_vouchers);
      setEnableTvBinding(cfg.enable_tv_binding);
      setAskMpesaName(cfg.ask_mpesa_name);
      setEnableFaq(cfg.enable_faq);
      setEnableTrial(cfg.enable_free_trial);
    }
  }, [cfg]);

  const saveCfg = useMutation({
    mutationFn: () =>
      apiRequest<PortalConfigItem>("/comms/portal-config", {
        method: "PUT",
        body: JSON.stringify({
          router_id: routerId || null,
          page_title: pageTitle,
          tagline,
          support_phone: supportPhone,
          color_scheme: colorScheme,
          enable_vouchers: enableVouchers,
          enable_tv_binding: enableTvBinding,
          ask_mpesa_name: askMpesaName,
          enable_faq: enableFaq,
          enable_free_trial: enableTrial,
        }),
      }),
    onSuccess: (res) => {
      qc.invalidateQueries({ queryKey: ["comms-portal-config"] });
      setPreviewKey((k) => k + 1);
      setNotice(`Captive portal saved (${(res.rendered_html_bytes / 1024).toFixed(1)} KB vanilla HTML — zero framework lag!).`);
    },
  });

  return (
    <div className="space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold flex items-center gap-2">
            <Wifi className="w-6 h-6 text-blue-500" /> Hotspot Captive Portal Generator
          </h1>
          <p className="text-xs text-slate-500">
            Generates a self-contained vanilla HTML <code>login.html</code> (&lt;12 KB) for instant Android/iOS captive mini-browser loading.
          </p>
        </div>
        <a
          href="/api/comms/portal-preview?download=true"
          className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-emerald-600 text-white text-xs font-bold"
        >
          <Download className="w-4 h-4" /> Download login.html ({((cfg?.rendered_html_bytes ?? 0) / 1024).toFixed(1)} KB)
        </a>
      </div>

      {notice && <div className="rounded-lg bg-emerald-500/15 text-emerald-500 px-4 py-2 text-xs font-semibold">{notice}</div>}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            saveCfg.mutate();
          }}
          className="surface-card rounded-xl p-5 space-y-3 text-xs"
        >
          <div>
            <label className="block font-bold mb-1">Hotspot Page Title *</label>
            <input required value={pageTitle} onChange={(e) => setPageTitle(e.target.value)} className="w-full surface-input rounded-lg px-3 py-2" />
          </div>
          <div>
            <label className="block font-bold mb-1">Company Tagline *</label>
            <input required value={tagline} onChange={(e) => setTagline(e.target.value)} className="w-full surface-input rounded-lg px-3 py-2" />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block font-bold mb-1">Support Phone</label>
              <input value={supportPhone} onChange={(e) => setSupportPhone(e.target.value)} className="w-full surface-input rounded-lg px-3 py-2 font-mono" />
            </div>
            <div>
              <label className="block font-bold mb-1">Target Router</label>
              <select value={routerId} onChange={(e) => setRouterId(e.target.value)} className="w-full surface-input rounded-lg px-3 py-2">
                <option value="">All Routers</option>
                {routers.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
              </select>
            </div>
          </div>

          <div>
            <label className="block font-bold mb-1.5">Color Scheme (8 Themes)</label>
            <div className="flex flex-wrap gap-1.5">
              {COLORS.map((c) => (
                <button
                  type="button"
                  key={c}
                  onClick={() => setColorScheme(c)}
                  className={`px-3 py-1 rounded-md capitalize font-bold border ${
                    colorScheme === c ? "bg-blue-600 text-white border-blue-600" : "surface-input"
                  }`}
                >
                  {c}
                </button>
              ))}
            </div>
          </div>

          <div className="space-y-2 pt-2">
            {[
              { label: "Ask for M-Pesa Name (recommended for ISP Pay Bridge recovery)", val: askMpesaName, set: setAskMpesaName },
              { label: "Enable Vouchers & Reconnection Form", val: enableVouchers, set: setEnableVouchers },
              { label: "Enable Smart TV MAC Binding Section", val: enableTvBinding, set: setEnableTvBinding },
              { label: "Enable FAQ Accordion", val: enableFaq, set: setEnableFaq },
              { label: "Enable Free Trial Button", val: enableTrial, set: setEnableTrial },
            ].map((item) => (
              <label key={item.label} className="flex items-center gap-2 cursor-pointer font-semibold">
                <input type="checkbox" checked={item.val} onChange={(e) => item.set(e.target.checked)} />
                {item.label}
              </label>
            ))}
          </div>

          <button type="submit" disabled={saveCfg.isPending} className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-blue-600 text-white font-bold">
            <Save className="w-4 h-4" /> Save &amp; Refresh Preview
          </button>
        </form>

        {/* Live Mobile Captive Portal Frame */}
        <div className="surface-card rounded-xl p-4 flex flex-col items-center">
          <div className="text-xs font-bold uppercase tracking-wider text-slate-400 mb-3">
            Live Mobile Captive Portal Preview (375px)
          </div>
          <iframe
            key={previewKey}
            src={`/api/comms/portal-preview?v=${previewKey}`}
            title="Captive Portal Preview"
            className="w-[375px] h-[620px] rounded-2xl border-4 border-slate-800 bg-white shadow-xl"
          />
        </div>
      </div>
    </div>
  );
}

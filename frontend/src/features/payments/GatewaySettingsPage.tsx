import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Shield, Smartphone } from "lucide-react";
import { ApiError, apiRequest } from "@/api/client";
import type { BridgePhoneItem, GatewayConfigItem } from "@/api/types";
import { StepUpModal } from "@/components/StepUpModal";

export function GatewaySettingsPage() {
  const qc = useQueryClient();
  const [provider, setProvider] = useState("mpesa_paybill");
  const [displayName, setDisplayName] = useState("Primary M-Pesa Gateway");
  const [shortcode, setShortcode] = useState("");
  const [accountRef, setAccountRef] = useState("");
  const [consumerKey, setConsumerKey] = useState("");
  const [consumerSecret, setConsumerSecret] = useState("");
  const [passkey, setPasskey] = useState("");
  const [isSandbox, setIsSandbox] = useState(true);
  const [newToken, setNewToken] = useState<string | null>(null);

  const [phoneName, setPhoneName] = useState("");
  const [newBridgeKey, setNewBridgeKey] = useState<string | null>(null);

  const [stepUpOpen, setStepUpOpen] = useState(false);
  const [pendingAction, setPendingAction] = useState<(() => void) | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const { data: gw } = useQuery<GatewayConfigItem | null>({
    queryKey: ["payment-gateway"],
    queryFn: () => apiRequest<GatewayConfigItem | null>("/payments/gateway"),
  });

  const { data: phones = [] } = useQuery<BridgePhoneItem[]>({
    queryKey: ["bridge-phones"],
    queryFn: () => apiRequest<BridgePhoneItem[]>("/payments/backup-bridge/phones"),
  });

  useEffect(() => {
    if (gw) {
      setProvider(gw.provider);
      setDisplayName(gw.display_name);
      setShortcode(gw.shortcode);
      setAccountRef(gw.account_reference);
      setIsSandbox(gw.is_sandbox);
    }
  }, [gw]);

  const saveGw = useMutation({
    mutationFn: () =>
      apiRequest<GatewayConfigItem>("/payments/gateway", {
        method: "PUT",
        body: JSON.stringify({
          provider,
          display_name: displayName,
          shortcode,
          account_reference: accountRef,
          consumer_key: consumerKey,
          consumer_secret: consumerSecret,
          passkey,
          is_sandbox: isSandbox,
          rotate_webhook_token: !gw,
        }),
      }),
    onSuccess: (res) => {
      qc.invalidateQueries({ queryKey: ["payment-gateway"] });
      setConsumerKey("");
      setConsumerSecret("");
      setPasskey("");
      if (res.new_webhook_token) setNewToken(res.new_webhook_token);
      setNotice("Payment gateway saved with AES-256-GCM encrypted secrets.");
    },
    onError: (err) => {
      if (err instanceof ApiError && err.status === 403 && err.message.toLowerCase().includes("step-up")) {
        setPendingAction(() => () => saveGw.mutate());
        setStepUpOpen(true);
      }
    },
  });

  const pairPhone = useMutation({
    mutationFn: () =>
      apiRequest<BridgePhoneItem>("/payments/backup-bridge/phones", {
        method: "POST",
        body: JSON.stringify({ phone_name: phoneName }),
      }),
    onSuccess: (res) => {
      qc.invalidateQueries({ queryKey: ["bridge-phones"] });
      setPhoneName("");
      if (res.new_api_key) setNewBridgeKey(res.new_api_key);
    },
    onError: (err) => {
      if (err instanceof ApiError && err.status === 403 && err.message.toLowerCase().includes("step-up")) {
        setPendingAction(() => () => pairPhone.mutate());
        setStepUpOpen(true);
      }
    },
  });

  return (
    <div className="space-y-5 max-w-4xl">
      <div>
        <h1 className="text-2xl font-extrabold flex items-center gap-2">
          <Shield className="w-6 h-6 text-blue-500" /> Payment Gateway &amp; ISP Pay Bridge Backup
        </h1>
        <p className="text-xs text-slate-500">
          Step-Up Auth protected • AES-256-GCM write-only credentials • 20ms idempotent webhook endpoint
        </p>
      </div>

      {notice && <div className="rounded-lg bg-emerald-500/15 text-emerald-500 px-4 py-2 text-xs font-semibold">{notice}</div>}

      <form
        onSubmit={(e) => {
          e.preventDefault();
          saveGw.mutate();
        }}
        className="surface-card rounded-xl p-5 space-y-3 text-xs"
      >
        <div className="font-bold text-sm">Primary Payment Gateway</div>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label className="block font-bold mb-1">Provider</label>
            <select value={provider} onChange={(e) => setProvider(e.target.value)} className="w-full surface-input rounded-lg px-3 py-2">
              <option value="mpesa_paybill">M-Pesa Paybill (Daraja STK)</option>
              <option value="mpesa_till">M-Pesa Buy Goods Till</option>
              <option value="bank_stk">Bank STK Push (Equity / KCB / Coop)</option>
              <option value="iotec_ug">Iotec Mobile Money (UGX)</option>
              <option value="rukapay_ug">RukaPay Mobile Money (UGX)</option>
              <option value="simulated">Simulated Gateway (Dev/Test)</option>
            </select>
          </div>
          <div>
            <label className="block font-bold mb-1">Display Name</label>
            <input value={displayName} onChange={(e) => setDisplayName(e.target.value)} className="w-full surface-input rounded-lg px-3 py-2" />
          </div>
          <div>
            <label className="block font-bold mb-1">Paybill / Till Shortcode</label>
            <input value={shortcode} onChange={(e) => setShortcode(e.target.value)} placeholder="e.g. 4137989" className="w-full surface-input rounded-lg px-3 py-2 font-mono" />
          </div>
          <div>
            <label className="block font-bold mb-1">Account Reference</label>
            <input value={accountRef} onChange={(e) => setAccountRef(e.target.value)} placeholder="e.g. NEXOVA" className="w-full surface-input rounded-lg px-3 py-2 font-mono" />
          </div>
          <div>
            <label className="block font-bold mb-1">Consumer Key (write-only)</label>
            <input type="password" value={consumerKey} onChange={(e) => setConsumerKey(e.target.value)} placeholder={gw?.has_secrets ? "Saved (leave blank to keep)" : "Enter key"} className="w-full surface-input rounded-lg px-3 py-2" />
          </div>
          <div>
            <label className="block font-bold mb-1">Consumer Secret (write-only)</label>
            <input type="password" value={consumerSecret} onChange={(e) => setConsumerSecret(e.target.value)} placeholder={gw?.secret_hint || "Enter secret"} className="w-full surface-input rounded-lg px-3 py-2" />
          </div>
          <div>
            <label className="block font-bold mb-1">Daraja Passkey (write-only)</label>
            <input type="password" value={passkey} onChange={(e) => setPasskey(e.target.value)} placeholder="Optional for Bank/Simulated" className="w-full surface-input rounded-lg px-3 py-2" />
          </div>
          <label className="flex items-center gap-2 self-end pb-2 font-semibold cursor-pointer">
            <input type="checkbox" checked={isSandbox} onChange={(e) => setIsSandbox(e.target.checked)} />
            Sandbox Mode
          </label>
        </div>

        {newToken && (
          <div className="rounded-lg bg-slate-950 text-emerald-400 p-3 font-mono text-[11px]">
            Save this webhook callback URL (shown once):<br />
            <strong>/api/payments/webhooks/mpesa/{newToken}</strong>
          </div>
        )}

        <button type="submit" className="px-4 py-2 rounded-lg bg-blue-600 text-white font-bold">
          Save Gateway Configuration
        </button>
      </form>

      {/* ISP Pay Bridge Backup */}
      <div className="surface-card rounded-xl p-5 space-y-3 text-xs">
        <div className="font-bold text-sm flex items-center gap-2">
          <Smartphone className="w-4 h-4 text-amber-500" /> Payment Gateway Backup (ISP Pay Bridge SMS Recovery)
        </div>
        <p className="text-slate-400">
          Pair an Android phone receiving till/bank confirmation SMS to auto-recover waiting customers if Safaricom drops callbacks.
        </p>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            pairPhone.mutate();
          }}
          className="flex gap-2"
        >
          <input required value={phoneName} onChange={(e) => setPhoneName(e.target.value)} placeholder="Phone name (e.g. Office Till Phone)" className="flex-1 surface-input rounded-lg px-3 py-2" />
          <button type="submit" className="px-4 py-2 rounded-lg bg-amber-600 text-white font-bold">Pair Phone</button>
        </form>

        {newBridgeKey && (
          <div className="rounded-lg bg-slate-950 text-amber-300 p-3 font-mono text-[11px]">
            Bridge API Key (paste into Android SMS forwarder as X-Bridge-Key — shown once): <strong>{newBridgeKey}</strong>
          </div>
        )}

        <div className="divide-y divide-slate-500/15">
          {phones.map((p) => (
            <div key={p.id} className="py-2 flex justify-between">
              <div>
                <div className="font-bold">{p.phone_name}</div>
                <div className="font-mono text-[11px] text-slate-400">Key: {p.api_key_hint}</div>
              </div>
              <div className="text-right">
                <div className="font-bold text-emerald-500">{p.payments_recovered} recovered</div>
                <div className="text-[11px] text-slate-400">{p.messages_received} SMS processed</div>
              </div>
            </div>
          ))}
        </div>
      </div>

      <StepUpModal
        open={stepUpOpen}
        onClose={() => setStepUpOpen(false)}
        title="Verify Password for Payment Gateway"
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

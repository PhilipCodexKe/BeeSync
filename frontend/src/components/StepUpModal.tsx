import { useState } from "react";
import { Lock, ShieldCheck, X } from "lucide-react";
import { ApiError, apiRequest } from "@/api/client";
import { useAuth } from "@/contexts/AuthContext";

interface StepUpModalProps {
  open: boolean;
  onClose: () => void;
  onVerified: () => void;
  title?: string;
}

export function StepUpModal({
  open,
  onClose,
  onVerified,
  title = "Confirm Your Password",
}: StepUpModalProps) {
  const { user } = useAuth();
  const [password, setPassword] = useState("");
  const [totpCode, setTotpCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  if (!open) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const payload: Record<string, string> = { password };
      if (user?.is_2fa_enabled && totpCode.trim()) {
        payload.totp_code = totpCode.trim();
      }
      await apiRequest("/auth/step-up", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      setPassword("");
      setTotpCode("");
      onVerified();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Verification failed.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/65 flex items-center justify-center p-4">
      <div className="surface-card rounded-2xl w-full max-w-md p-6 shadow-2xl">
        <div className="flex items-center justify-between pb-3 border-b border-slate-500/20">
          <h2 className="text-base font-extrabold flex items-center gap-2">
            <ShieldCheck className="w-5 h-5 text-amber-500" /> {title}
          </h2>
          <button onClick={onClose} className="p-1 rounded hover:bg-slate-500/15">
            <X className="w-4 h-4" />
          </button>
        </div>

        <p className="text-xs text-slate-400 mt-3">
          Accessing router credentials or WireGuard private keys requires a fresh 5-minute step-up verification.
        </p>

        {error && (
          <div className="mt-3 rounded-lg bg-red-500/15 border border-red-500/30 p-2.5 text-xs text-red-400">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="mt-4 space-y-3 text-xs">
          <div>
            <label className="block font-bold mb-1">Admin Password *</label>
            <div className="relative">
              <Lock className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-2.5" />
              <input
                type="password"
                required
                autoFocus
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Enter your account password"
                className="w-full surface-input rounded-lg pl-8 pr-3 py-2"
              />
            </div>
          </div>

          {user?.is_2fa_enabled && (
            <div>
              <label className="block font-bold mb-1">2FA Authenticator Code *</label>
              <input
                type="text"
                required
                maxLength={6}
                value={totpCode}
                onChange={(e) => setTotpCode(e.target.value)}
                placeholder="6-digit code"
                className="w-full surface-input rounded-lg px-3 py-2 font-mono tracking-widest"
              />
            </div>
          )}

          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 rounded-lg bg-slate-500/15 font-bold"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={loading}
              className="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white font-bold"
            >
              {loading ? "Verifying..." : "Unlock (5 min)"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

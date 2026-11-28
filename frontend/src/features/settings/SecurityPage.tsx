import { useState } from "react";
import { KeyRound, ShieldCheck } from "lucide-react";
import { ApiError, apiRequest } from "@/api/client";
import type { TwoFactorSetupOut } from "@/api/types";
import { useAuth } from "@/contexts/AuthContext";

export function SecurityPage() {
  const { user, refreshMe } = useAuth();
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [pwMsg, setPwMsg] = useState<string | null>(null);

  const [setupData, setSetupData] = useState<TwoFactorSetupOut | null>(null);
  const [totpCode, setTotpCode] = useState("");
  const [disablePassword, setDisablePassword] = useState("");
  const [tfaMsg, setTfaMsg] = useState<string | null>(null);

  const handleChangePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setPwMsg(null);
    try {
      const res = await apiRequest<{ detail: string }>("/auth/change-password", {
        method: "POST",
        body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
      });
      setPwMsg(res.detail);
      setCurrentPassword("");
      setNewPassword("");
    } catch (err) {
      setPwMsg(err instanceof ApiError ? err.message : "Error updating password.");
    }
  };

  const start2fa = async () => {
    setTfaMsg(null);
    const data = await apiRequest<TwoFactorSetupOut>("/auth/2fa/setup", { method: "POST" });
    setSetupData(data);
  };

  const confirm2fa = async (e: React.FormEvent) => {
    e.preventDefault();
    setTfaMsg(null);
    try {
      const res = await apiRequest<{ detail: string }>("/auth/2fa/confirm", {
        method: "POST",
        body: JSON.stringify({ code: totpCode }),
      });
      setTfaMsg(res.detail);
      setSetupData(null);
      setTotpCode("");
      await refreshMe();
    } catch (err) {
      setTfaMsg(err instanceof ApiError ? err.message : "Invalid code.");
    }
  };

  const disable2fa = async (e: React.FormEvent) => {
    e.preventDefault();
    setTfaMsg(null);
    try {
      const res = await apiRequest<{ detail: string }>("/auth/2fa/disable", {
        method: "POST",
        body: JSON.stringify({ password: disablePassword }),
      });
      setTfaMsg(res.detail);
      setDisablePassword("");
      await refreshMe();
    } catch (err) {
      setTfaMsg(err instanceof ApiError ? err.message : "Failed to disable 2FA.");
    }
  };

  return (
    <div className="space-y-5 max-w-3xl">
      <div>
        <h1 className="text-2xl font-extrabold">My Account & Security</h1>
        <p className="text-xs text-slate-500">
          Protect your workspace with Argon2id passwords and AES-256-GCM encrypted TOTP 2FA.
        </p>
      </div>

      {/* Password Card */}
      <div className="surface-card rounded-xl p-5">
        <h2 className="font-bold text-sm flex items-center gap-2 mb-3">
          <KeyRound className="w-4 h-4 text-blue-500" /> Change Password
        </h2>
        {pwMsg && <div className="mb-3 text-xs text-blue-500 font-semibold">{pwMsg}</div>}
        <form onSubmit={handleChangePassword} className="space-y-3 text-xs">
          <input
            type="password"
            required
            value={currentPassword}
            onChange={(e) => setCurrentPassword(e.target.value)}
            placeholder="Current password"
            className="w-full surface-input rounded-lg px-3 py-2"
          />
          <input
            type="password"
            required
            minLength={10}
            value={newPassword}
            onChange={(e) => setNewPassword(e.target.value)}
            placeholder="New password (minimum 10 characters)"
            className="w-full surface-input rounded-lg px-3 py-2"
          />
          <button type="submit" className="px-4 py-2 rounded-lg bg-blue-600 text-white font-bold">
            Update Password
          </button>
        </form>
      </div>

      {/* 2FA Card */}
      <div className="surface-card rounded-xl p-5">
        <h2 className="font-bold text-sm flex items-center gap-2 mb-3">
          <ShieldCheck className="w-4 h-4 text-emerald-500" /> Two-Factor Authentication (TOTP)
        </h2>
        {tfaMsg && <div className="mb-3 text-xs text-blue-500 font-semibold">{tfaMsg}</div>}

        {user?.is_2fa_enabled ? (
          <form onSubmit={disable2fa} className="space-y-3 text-xs">
            <p className="text-emerald-500 font-semibold">
              2FA is currently ENABLED on your account.
            </p>
            <input
              type="password"
              required
              value={disablePassword}
              onChange={(e) => setDisablePassword(e.target.value)}
              placeholder="Confirm password to disable 2FA"
              className="w-full surface-input rounded-lg px-3 py-2"
            />
            <button type="submit" className="px-4 py-2 rounded-lg bg-red-600 text-white font-bold">
              Disable 2FA
            </button>
          </form>
        ) : setupData ? (
          <form onSubmit={confirm2fa} className="space-y-3 text-xs">
            <p className="text-slate-400">
              Add this secret key into Google Authenticator / Authy, then enter the 6-digit code:
            </p>
            <div className="p-3 rounded-lg bg-slate-900 text-emerald-400 font-mono text-sm select-all">
              {setupData.secret}
            </div>
            <input
              type="text"
              required
              maxLength={6}
              value={totpCode}
              onChange={(e) => setTotpCode(e.target.value)}
              placeholder="Enter 6-digit code"
              className="w-full surface-input rounded-lg px-3 py-2 font-mono"
            />
            <button type="submit" className="px-4 py-2 rounded-lg bg-emerald-600 text-white font-bold">
              Confirm & Enable 2FA
            </button>
          </form>
        ) : (
          <div className="text-xs space-y-3">
            <p className="text-slate-400">
              2FA is not enabled yet. Enable TOTP to protect logins and step-up actions (Routers & Payment Gateways).
            </p>
            <button
              onClick={start2fa}
              className="px-4 py-2 rounded-lg bg-blue-600 text-white font-bold"
            >
              Set Up Authenticator App
            </button>
          </div>
        )}
      </div>
    </div>
  );
}

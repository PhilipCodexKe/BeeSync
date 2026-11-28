import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { apiRequest } from "@/api/client";
import type { LoginOut, TenantInfo, UserProfile } from "@/api/types";

interface AuthContextValue {
  tenant: TenantInfo | null;
  user: UserProfile | null;
  loading: boolean;
  can: (permissionKey: string) => boolean;
  login: (username: string, password: string, rememberMe: boolean) => Promise<LoginOut>;
  verify2fa: (code: string) => Promise<LoginOut>;
  logout: () => Promise<void>;
  refreshMe: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [tenant, setTenant] = useState<TenantInfo | null>(null);
  const [user, setUser] = useState<UserProfile | null>(null);
  const [loading, setLoading] = useState(true);

  const bootstrap = useCallback(async () => {
    setLoading(true);
    try {
      const t = await apiRequest<TenantInfo>("/tenant/info");
      setTenant(t);
    } catch {
      setTenant(null);
    }
    try {
      const me = await apiRequest<UserProfile>("/auth/me");
      setUser(me);
    } catch {
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void bootstrap();
  }, [bootstrap]);

  const refreshMe = useCallback(async () => {
    const me = await apiRequest<UserProfile>("/auth/me");
    setUser(me);
  }, []);

  const login = useCallback(async (username: string, password: string, rememberMe: boolean) => {
    const res = await apiRequest<LoginOut>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password, remember_me: rememberMe }),
    });
    if (!res.requires_2fa && res.user) {
      setUser(res.user);
    }
    return res;
  }, []);

  const verify2fa = useCallback(async (code: string) => {
    const res = await apiRequest<LoginOut>("/auth/2fa/verify-login", {
      method: "POST",
      body: JSON.stringify({ code }),
    });
    if (res.user) {
      setUser(res.user);
    }
    return res;
  }, []);

  const logout = useCallback(async () => {
    try {
      await apiRequest("/auth/logout", { method: "POST" });
    } finally {
      setUser(null);
    }
  }, []);

  const can = useCallback(
    (permissionKey: string) => {
      if (!user) return false;
      if (user.role === "super_admin") return true;
      return user.effective_permissions.includes(permissionKey);
    },
    [user]
  );

  return (
    <AuthContext.Provider
      value={{ tenant, user, loading, can, login, verify2fa, logout, refreshMe }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}

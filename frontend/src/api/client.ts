/**
 * Hardened API fetch client:
 * - Always sends HttpOnly session cookies (`credentials: "include"`).
 * - Automatically attaches `X-CSRFToken` from `beesync_csrftoken` cookie on mutating requests.
 * - On bare `localhost` / `127.0.0.1` in dev, attaches `X-Tenant-Slug` (default `nexova`)
 *   while real subdomains (`nexova.localhost`, `nexova.beesync.com`) resolve from Host directly.
 */

export class ApiError extends Error {
  status: number;
  requestId?: string;

  constructor(message: string, status: number, requestId?: string) {
    super(message);
    this.status = status;
    this.requestId = requestId;
  }
}

function getCookie(name: string): string | null {
  const match = document.cookie.match(new RegExp(`(^| )${name}=([^;]+)`));
  return match ? decodeURIComponent(match[2]) : null;
}

function getDevTenantHeader(): Record<string, string> {
  const host = window.location.hostname.toLowerCase();
  if (host === "localhost" || host === "127.0.0.1") {
    const slug = localStorage.getItem("beesync_dev_tenant") || "nexova";
    return { "X-Tenant-Slug": slug };
  }
  return {};
}

async function ensureCsrfCookie(): Promise<string | null> {
  let token = getCookie("beesync_csrftoken");
  if (!token) {
    const res = await fetch("/api/auth/csrf", {
      credentials: "include",
      headers: getDevTenantHeader(),
    });
    if (res.ok) {
      const data = (await res.json()) as { csrfToken?: string };
      token = data.csrfToken || getCookie("beesync_csrftoken");
    }
  }
  return token;
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const method = (options.method || "GET").toUpperCase();
  const headers: Record<string, string> = {
    Accept: "application/json",
    ...getDevTenantHeader(),
    ...(options.headers as Record<string, string> | undefined),
  };

  if (options.body && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }

  if (!["GET", "HEAD", "OPTIONS"].includes(method)) {
    const csrf = await ensureCsrfCookie();
    if (csrf) {
      headers["X-CSRFToken"] = csrf;
    }
  }

  const res = await fetch(`/api${path}`, {
    ...options,
    method,
    headers,
    credentials: "include",
  });

  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    let requestId: string | undefined;
    try {
      const errBody = await res.json();
      requestId = errBody.request_id;
      if (typeof errBody.detail === "string") {
        message = errBody.detail;
      } else if (Array.isArray(errBody.detail) && errBody.detail.length > 0) {
        message = errBody.detail.map((e: { msg?: string }) => e.msg).join(", ");
      }
    } catch {
      // Ignore non-JSON error bodies
    }
    throw new ApiError(message, res.status, requestId);
  }

  if (res.status === 204) {
    return undefined as T;
  }
  return (await res.json()) as T;
}

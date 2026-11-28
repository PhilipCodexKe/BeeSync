import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Search, Shield, Trash2, X } from "lucide-react";
import { ApiError, apiRequest } from "@/api/client";
import type { PermissionCatalog, UserProfile } from "@/api/types";

export function UsersPage() {
  const qc = useQueryClient();
  const [search, setSearch] = useState("");
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<UserProfile | null>(null);
  const [formError, setFormError] = useState<string | null>(null);

  // Form state
  const [username, setUsername] = useState("");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState("report_viewer");
  const [selectedPerms, setSelectedPerms] = useState<string[]>([]);
  const [landingRoute, setLandingRoute] = useState("");

  const { data: users = [], isLoading } = useQuery<UserProfile[]>({
    queryKey: ["iam-users", search],
    queryFn: () => apiRequest<UserProfile[]>(`/iam/users?search=${encodeURIComponent(search)}`),
  });

  const { data: catalog } = useQuery<PermissionCatalog>({
    queryKey: ["iam-permissions"],
    queryFn: () => apiRequest<PermissionCatalog>("/iam/permissions"),
  });

  const groupedPerms = useMemo(() => {
    const map: Record<string, PermissionCatalog["permissions"]> = {};
    for (const p of catalog?.permissions || []) {
      map[p.group] = map[p.group] || [];
      map[p.group].push(p);
    }
    return map;
  }, [catalog]);

  const openCreate = () => {
    setEditing(null);
    setUsername("");
    setFullName("");
    setEmail("");
    setPhone("");
    setPassword("");
    setRole("sales");
    setSelectedPerms([]);
    setLandingRoute("");
    setFormError(null);
    setModalOpen(true);
  };

  const openEdit = (u: UserProfile) => {
    setEditing(u);
    setUsername(u.username);
    setFullName(u.full_name);
    setEmail(u.email);
    setPhone(u.phone);
    setPassword("");
    setRole(u.role);
    setSelectedPerms(u.section_permissions);
    setLandingRoute(u.default_landing_route);
    setFormError(null);
    setModalOpen(true);
  };

  const saveMutation = useMutation({
    mutationFn: async () => {
      if (editing) {
        const payload: Record<string, unknown> = {
          full_name: fullName,
          email,
          phone,
          role,
          section_permissions: selectedPerms,
          default_landing_route: landingRoute,
        };
        if (password.trim()) payload.password = password;
        return apiRequest<UserProfile>(`/iam/users/${editing.id}`, {
          method: "PATCH",
          body: JSON.stringify(payload),
        });
      }
      return apiRequest<UserProfile>("/iam/users", {
        method: "POST",
        body: JSON.stringify({
          username,
          full_name: fullName,
          email,
          phone,
          password,
          role,
          section_permissions: selectedPerms,
          default_landing_route: landingRoute,
        }),
      });
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["iam-users"] });
      setModalOpen(false);
    },
    onError: (err) => {
      setFormError(err instanceof ApiError ? err.message : "Failed to save user.");
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => apiRequest(`/iam/users/${id}`, { method: "DELETE" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["iam-users"] }),
  });

  const togglePerm = (key: string) => {
    setSelectedPerms((prev) =>
      prev.includes(key) ? prev.filter((k) => k !== key) : [...prev, key]
    );
  };

  const allPermKeys = (catalog?.permissions || []).map((p) => p.key);

  return (
    <div className="space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold">Administrator Users & RBAC</h1>
          <p className="text-xs text-slate-500">
            6 base roles + 48 granular section permissions. Super Administrators always retain unrestricted access.
          </p>
        </div>
        <button
          onClick={openCreate}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-xs font-bold"
        >
          <Plus className="w-4 h-4" /> Add New Administrator
        </button>
      </div>

      {/* Search Bar */}
      <div className="surface-card rounded-xl p-3 flex items-center gap-2">
        <Search className="w-4 h-4 text-slate-400" />
        <input
          type="text"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search by username or full name..."
          className="bg-transparent text-sm flex-1 focus:outline-none"
        />
      </div>

      {/* Users Table */}
      <div className="surface-card rounded-xl overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-blue-600 text-white uppercase tracking-wider">
            <tr>
              <th className="px-4 py-3">Username</th>
              <th className="px-4 py-3">Full Name</th>
              <th className="px-4 py-3">Phone / Email</th>
              <th className="px-4 py-3">Role</th>
              <th className="px-4 py-3">Permissions</th>
              <th className="px-4 py-3">2FA</th>
              <th className="px-4 py-3 text-right">Manage</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-500/15">
            {isLoading ? (
              <tr>
                <td colSpan={7} className="px-4 py-8 text-center text-slate-400">
                  Loading users...
                </td>
              </tr>
            ) : (
              users.map((u) => (
                <tr key={u.id} className="hover:bg-blue-500/5">
                  <td className="px-4 py-3 font-bold">{u.username}</td>
                  <td className="px-4 py-3">{u.full_name}</td>
                  <td className="px-4 py-3">
                    <div>{u.phone || "—"}</div>
                    <div className="text-[11px] text-slate-400">{u.email}</div>
                  </td>
                  <td className="px-4 py-3">
                    <span className="px-2 py-0.5 rounded-full bg-blue-500/15 text-blue-500 font-bold">
                      {u.role_label}
                    </span>
                  </td>
                  <td className="px-4 py-3">
                    {u.role === "super_admin"
                      ? "All (48 / 48)"
                      : `${u.effective_permissions.length} sections`}
                  </td>
                  <td className="px-4 py-3">
                    <span
                      className={`px-2 py-0.5 rounded-full font-semibold ${
                        u.is_2fa_enabled
                          ? "bg-emerald-500/15 text-emerald-500"
                          : "bg-slate-500/15 text-slate-400"
                      }`}
                    >
                      {u.is_2fa_enabled ? "Enabled" : "Off"}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-right space-x-2">
                    <button
                      onClick={() => openEdit(u)}
                      className="px-2.5 py-1 rounded bg-blue-600/15 text-blue-500 font-semibold hover:bg-blue-600/25"
                    >
                      Edit
                    </button>
                    <button
                      onClick={() => {
                        if (window.confirm(`Move '${u.username}' to Recycle Bin?`)) {
                          deleteMutation.mutate(u.id);
                        }
                      }}
                      className="p-1.5 rounded bg-red-500/15 text-red-500 hover:bg-red-500/25 align-middle"
                      title="Soft Delete to Recycle Bin"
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

      {/* Add / Edit Staff Modal with 48-Permission RBAC Grid */}
      {modalOpen && (
        <div className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4 overflow-y-auto">
          <div className="surface-card rounded-2xl w-full max-w-3xl max-h-[90vh] overflow-y-auto p-6 shadow-2xl">
            <div className="flex items-center justify-between pb-3 border-b border-slate-500/20">
              <h2 className="text-lg font-extrabold flex items-center gap-2">
                <Shield className="w-5 h-5 text-blue-500" />
                {editing ? `Edit User: ${editing.username}` : "Add New Administrator"}
              </h2>
              <button onClick={() => setModalOpen(false)} className="p-1 rounded hover:bg-slate-500/15">
                <X className="w-5 h-5" />
              </button>
            </div>

            {formError && (
              <div className="mt-3 rounded-lg bg-red-500/15 border border-red-500/30 p-3 text-xs text-red-400">
                {formError}
              </div>
            )}

            <form
              onSubmit={(e) => {
                e.preventDefault();
                saveMutation.mutate();
              }}
              className="mt-4 space-y-4 text-xs"
            >
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block font-bold mb-1">Username *</label>
                  <input
                    type="text"
                    required
                    disabled={!!editing}
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    className="w-full surface-input rounded-lg px-3 py-2 disabled:opacity-60"
                  />
                </div>
                <div>
                  <label className="block font-bold mb-1">Full Name *</label>
                  <input
                    type="text"
                    required
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    className="w-full surface-input rounded-lg px-3 py-2"
                  />
                </div>
                <div>
                  <label className="block font-bold mb-1">Email</label>
                  <input
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    className="w-full surface-input rounded-lg px-3 py-2"
                  />
                </div>
                <div>
                  <label className="block font-bold mb-1">Phone</label>
                  <input
                    type="text"
                    value={phone}
                    onChange={(e) => setPhone(e.target.value)}
                    className="w-full surface-input rounded-lg px-3 py-2"
                  />
                </div>
                <div>
                  <label className="block font-bold mb-1">
                    Password {editing ? "(leave blank to keep)" : "* (min 10 chars)"}
                  </label>
                  <input
                    type="password"
                    required={!editing}
                    minLength={10}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="w-full surface-input rounded-lg px-3 py-2"
                  />
                </div>
                <div>
                  <label className="block font-bold mb-1">User Role *</label>
                  <select
                    value={role}
                    onChange={(e) => setRole(e.target.value)}
                    className="w-full surface-input rounded-lg px-3 py-2"
                  >
                    {(catalog?.roles || []).map((r) => (
                      <option key={r.value} value={r.value}>
                        {r.label}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              {/* 48 Granular Section Access Checkboxes */}
              <div className="rounded-xl border border-slate-500/20 p-4">
                <div className="flex items-center justify-between mb-3">
                  <div>
                    <div className="font-bold text-sm">Section Access ({allPermKeys.length} Permissions)</div>
                    <div className="text-[11px] text-slate-400">
                      Leave all unticked to inherit default permissions for the selected Role.
                    </div>
                  </div>
                  {role !== "super_admin" && (
                    <div className="space-x-2">
                      <button
                        type="button"
                        onClick={() => setSelectedPerms(allPermKeys)}
                        className="px-2.5 py-1 rounded bg-blue-600/15 text-blue-500 font-semibold"
                      >
                        Select All
                      </button>
                      <button
                        type="button"
                        onClick={() => setSelectedPerms([])}
                        className="px-2.5 py-1 rounded bg-slate-500/15 font-semibold"
                      >
                        Clear All
                      </button>
                    </div>
                  )}
                </div>

                {role === "super_admin" ? (
                  <p className="text-emerald-500 font-semibold">
                    Super Administrators always have unrestricted access across all 48 sections.
                  </p>
                ) : (
                  <div className="space-y-3">
                    {Object.entries(groupedPerms).map(([group, items]) => (
                      <div key={group}>
                        <div className="text-[11px] font-bold uppercase tracking-wider text-blue-500 mb-1.5">
                          {group}
                        </div>
                        <div className="grid grid-cols-1 sm:grid-cols-3 gap-1.5">
                          {items.map((p) => (
                            <label key={p.key} className="flex items-center gap-2 cursor-pointer">
                              <input
                                type="checkbox"
                                checked={selectedPerms.includes(p.key)}
                                onChange={() => togglePerm(p.key)}
                                className="rounded"
                              />
                              <span>{p.label}</span>
                            </label>
                          ))}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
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
                  {saveMutation.isPending ? "Saving..." : "Save Changes"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}

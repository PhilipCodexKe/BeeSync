import { useState } from "react";
import { Link, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Bell,
  ChevronDown,
  ChevronRight,
  KeyRound,
  LogOut,
  Menu,
  Moon,
  Search,
  Shield,
  Star,
  Sun,
  User,
  Zap,
} from "lucide-react";
import { apiRequest } from "@/api/client";
import type { FavoriteItem } from "@/api/types";
import { useAuth } from "@/contexts/AuthContext";
import { useTheme } from "@/contexts/ThemeContext";
import { SIDEBAR_NAV } from "./navConfig";

export function AdminLayout() {
  const { user, tenant, can, logout } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const location = useLocation();
  const navigate = useNavigate();
  const qc = useQueryClient();

  const [collapsed, setCollapsed] = useState(false);
  const [menuQuery, setMenuQuery] = useState("");
  const [openGroups, setOpenGroups] = useState<Record<string, boolean>>({
    settings: true,
  });
  const [favoritesOpen, setFavoritesOpen] = useState(true);
  const [profileMenuOpen, setProfileMenuOpen] = useState(false);
  const [quickMenuOpen, setQuickMenuOpen] = useState(false);

  const { data: favorites = [] } = useQuery<FavoriteItem[]>({
    queryKey: ["favorites"],
    queryFn: () => apiRequest<FavoriteItem[]>("/iam/favorites"),
  });

  const addFav = useMutation({
    mutationFn: (item: { route_key: string; label: string }) =>
      apiRequest<FavoriteItem>("/iam/favorites", {
        method: "POST",
        body: JSON.stringify(item),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["favorites"] }),
  });

  const removeFav = useMutation({
    mutationFn: (routeKey: string) =>
      apiRequest(`/iam/favorites/${encodeURIComponent(routeKey)}`, { method: "DELETE" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["favorites"] }),
  });

  const favKeys = new Set(favorites.map((f) => f.route_key));

  const toggleFavorite = (routeKey: string, label: string, e: React.MouseEvent) => {
    e.preventDefault();
    e.stopPropagation();
    if (favKeys.has(routeKey)) {
      removeFav.mutate(routeKey);
    } else {
      addFav.mutate({ route_key: routeKey, label });
    }
  };

  const toggleGroup = (key: string) => {
    setOpenGroups((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  const q = menuQuery.trim().toLowerCase();

  const handleLogout = async () => {
    await logout();
    navigate("/login");
  };

  return (
    <div className="min-h-screen flex">
      {/* Left Sidebar (Fixed 230px / collapsible) */}
      <aside
        style={{ backgroundColor: "var(--bg-sidebar)" }}
        className={`fixed inset-y-0 left-0 z-30 flex flex-col text-slate-200 transition-all duration-200 ${
          collapsed ? "w-16" : "w-[235px]"
        }`}
      >
        {/* Brand Header */}
        <div
          style={{ backgroundColor: "var(--bg-navbar)" }}
          className="h-16 flex items-center justify-between px-4 border-b border-slate-800"
        >
          <Link to="/" className="flex items-center gap-2 font-extrabold tracking-tight text-white">
            <span className="inline-flex h-8 w-8 items-center justify-center rounded-lg bg-blue-600 text-sm">
              B
            </span>
            {!collapsed && (
              <div className="leading-tight">
                <div className="text-base">BeeSync</div>
                <div className="text-[10px] font-semibold uppercase tracking-wider text-blue-400">
                  {tenant?.slug || "saas"}
                </div>
              </div>
            )}
          </Link>
        </div>

        {/* Live Sidebar Search */}
        {!collapsed && (
          <div className="p-2.5 border-b border-slate-800/80">
            <div className="relative">
              <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-2.5" />
              <input
                type="text"
                value={menuQuery}
                onChange={(e) => setMenuQuery(e.target.value)}
                placeholder="Search menu..."
                className="w-full rounded-md bg-slate-800/80 border border-slate-700/70 pl-8 pr-2.5 py-1.5 text-xs text-slate-100 placeholder:text-slate-400 focus:outline-none focus:border-blue-500"
              />
            </div>
          </div>
        )}

        {/* Scrollable Navigation Tree */}
        <nav className="flex-1 overflow-y-auto py-2 px-2 space-y-1 text-[13px]">
          {/* Dynamic Favorites Group */}
          {!collapsed && !q && (
            <div className="mb-2">
              <button
                onClick={() => setFavoritesOpen((v) => !v)}
                className="w-full flex items-center justify-between px-2.5 py-1.5 rounded-md text-xs font-semibold uppercase tracking-wider text-amber-300/90 hover:bg-slate-800/70"
              >
                <span className="flex items-center gap-2">
                  <Star className="w-3.5 h-3.5 fill-amber-400 text-amber-400" />
                  Favorites ({favorites.length})
                </span>
                {favoritesOpen ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronRight className="w-3.5 h-3.5" />}
              </button>
              {favoritesOpen && (
                <div className="mt-1 space-y-0.5 pl-2">
                  {favorites.length === 0 ? (
                    <p className="px-2 py-1 text-[11px] text-slate-400">
                      Click the star on any menu item to pin it here.
                    </p>
                  ) : (
                    favorites.map((fav) => (
                      <Link
                        key={fav.id}
                        to={fav.route_key}
                        className={`flex items-center justify-between px-2.5 py-1.5 rounded-md transition ${
                          location.pathname === fav.route_key
                            ? "bg-blue-600 text-white font-semibold"
                            : "text-slate-300 hover:bg-slate-800/70"
                        }`}
                      >
                        <span className="truncate">{fav.label}</span>
                        <button
                          title="Unpin"
                          onClick={(e) => toggleFavorite(fav.route_key, fav.label, e)}
                          className="text-amber-400 hover:text-amber-300"
                        >
                          <Star className="w-3 h-3 fill-amber-400" />
                        </button>
                      </Link>
                    ))
                  )}
                </div>
              )}
            </div>
          )}

          {SIDEBAR_NAV.map((group) => {
            if (group.permission && !can(group.permission) && !group.children?.some((c) => !c.permission || can(c.permission))) {
              return null;
            }
            const Icon = group.icon;

            // Direct Link
            if (group.path) {
              if (q && !group.label.toLowerCase().includes(q)) return null;
              const active = location.pathname === group.path;
              return (
                <Link
                  key={group.key}
                  to={group.path}
                  className={`group flex items-center justify-between px-2.5 py-2 rounded-md transition ${
                    active ? "bg-blue-600 text-white font-semibold" : "text-slate-300 hover:bg-slate-800/80"
                  }`}
                >
                  <span className="flex items-center gap-2.5 truncate">
                    <Icon className="w-4 h-4 shrink-0" />
                    {!collapsed && <span className="truncate">{group.label}</span>}
                  </span>
                  {!collapsed && (
                    <button
                      title="Pin to favorites"
                      onClick={(e) => toggleFavorite(group.path!, group.label, e)}
                      className={`opacity-0 group-hover:opacity-100 transition ${
                        favKeys.has(group.path) ? "!opacity-100 text-amber-400" : "text-slate-400 hover:text-amber-300"
                      }`}
                    >
                      <Star className={`w-3.5 h-3.5 ${favKeys.has(group.path) ? "fill-amber-400" : ""}`} />
                    </button>
                  )}
                </Link>
              );
            }

            // Accordion Group
            const visibleChildren = (group.children || []).filter(
              (c) =>
                (!c.permission || can(c.permission)) &&
                (!q || c.label.toLowerCase().includes(q) || group.label.toLowerCase().includes(q))
            );
            if (visibleChildren.length === 0) return null;

            const isOpen = q ? true : !!openGroups[group.key];
            return (
              <div key={group.key}>
                <button
                  onClick={() => toggleGroup(group.key)}
                  className="w-full flex items-center justify-between px-2.5 py-2 rounded-md text-slate-300 hover:bg-slate-800/80 transition"
                >
                  <span className="flex items-center gap-2.5 truncate">
                    <Icon className="w-4 h-4 shrink-0" />
                    {!collapsed && <span className="truncate">{group.label}</span>}
                  </span>
                  {!collapsed &&
                    (isOpen ? (
                      <ChevronDown className="w-3.5 h-3.5 text-slate-400" />
                    ) : (
                      <ChevronRight className="w-3.5 h-3.5 text-slate-400" />
                    ))}
                </button>
                {!collapsed && isOpen && (
                  <div className="mt-0.5 ml-4 pl-2.5 border-l border-slate-700/70 space-y-0.5">
                    {visibleChildren.map((item) => {
                      const active = location.pathname === item.path;
                      return (
                        <Link
                          key={item.key}
                          to={item.path}
                          className={`group flex items-center justify-between px-2.5 py-1.5 rounded-md text-xs transition ${
                            active
                              ? "bg-blue-600 text-white font-semibold"
                              : "text-slate-300 hover:bg-slate-800/70"
                          }`}
                        >
                          <span className="truncate flex items-center gap-1.5">
                            {item.label}
                            {item.live && (
                              <span className="inline-block w-1.5 h-1.5 rounded-full bg-emerald-400" title="Live in Step 1" />
                            )}
                          </span>
                          <button
                            title="Pin to favorites"
                            onClick={(e) => toggleFavorite(item.path, item.label, e)}
                            className={`opacity-0 group-hover:opacity-100 transition ${
                              favKeys.has(item.path) ? "!opacity-100 text-amber-400" : "text-slate-500 hover:text-amber-300"
                            }`}
                          >
                            <Star className={`w-3 h-3 ${favKeys.has(item.path) ? "fill-amber-400" : ""}`} />
                          </button>
                        </Link>
                      );
                    })}
                  </div>
                )}
              </div>
            );
          })}
        </nav>

        {/* Footer Security Badge */}
        {!collapsed && (
          <div className="p-3 border-t border-slate-800 text-[11px] text-slate-400 flex items-center justify-between">
            <span className="flex items-center gap-1.5">
              <Shield className="w-3.5 h-3.5 text-emerald-400" /> RLS Fortress Active
            </span>
            <span className="text-slate-500">v0.1</span>
          </div>
        )}
      </aside>

      {/* Main Content Area */}
      <div className={`flex-1 flex flex-col min-w-0 transition-all duration-200 ${collapsed ? "ml-16" : "ml-[235px]"}`}>
        {/* Fixed Top Navbar */}
        <header
          style={{ backgroundColor: "var(--bg-navbar)" }}
          className="sticky top-0 z-20 h-16 px-4 flex items-center justify-between text-white border-b border-slate-800"
        >
          <div className="flex items-center gap-3">
            <button
              onClick={() => setCollapsed((c) => !c)}
              className="p-2 rounded-md hover:bg-slate-800 text-slate-200"
              title="Toggle navigation"
            >
              <Menu className="w-5 h-5" />
            </button>
            <div className="hidden sm:flex items-center bg-slate-800/90 border border-slate-700 rounded-md px-2.5 py-1.5 w-64">
              <Search className="w-4 h-4 text-slate-400 mr-2" />
              <input
                type="text"
                placeholder="Search users, MAC, IP..."
                className="bg-transparent text-xs text-white placeholder:text-slate-400 focus:outline-none w-full"
              />
            </div>
          </div>

          <div className="flex items-center gap-2">
            {/* Dark Mode Toggle */}
            <button
              onClick={toggleTheme}
              className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-md bg-slate-800/80 hover:bg-slate-700 text-xs font-semibold"
              title="Toggle Dark Mode"
            >
              {theme === "dark" ? <Sun className="w-4 h-4 text-amber-400" /> : <Moon className="w-4 h-4 text-blue-300" />}
              <span className="hidden md:inline">{theme === "dark" ? "Light" : "Dark"}</span>
            </button>

            {/* Quick Actions Dropdown */}
            <div className="relative">
              <button
                onClick={() => {
                  setQuickMenuOpen((v) => !v);
                  setProfileMenuOpen(false);
                }}
                className="p-2 rounded-md hover:bg-slate-800 text-amber-400"
                title="Quick Actions"
              >
                <Zap className="w-4 h-4" />
              </button>
              {quickMenuOpen && (
                <div className="absolute right-0 mt-2 w-52 surface-card rounded-lg shadow-xl py-1.5 text-sm z-40">
                  <div className="px-3 py-1.5 text-[11px] font-bold uppercase tracking-wider text-slate-400 border-b border-slate-200/20">
                    Your Shortcuts
                  </div>
                  <Link to="/iam/users" onClick={() => setQuickMenuOpen(false)} className="block px-3 py-2 hover:bg-blue-600/10">
                    Administrator Users & RBAC
                  </Link>
                  <Link to="/iam/sessions" onClick={() => setQuickMenuOpen(false)} className="block px-3 py-2 hover:bg-blue-600/10">
                    Active Sessions
                  </Link>
                  <Link to="/iam/audit-logs" onClick={() => setQuickMenuOpen(false)} className="block px-3 py-2 hover:bg-blue-600/10">
                    Audit Logs
                  </Link>
                </div>
              )}
            </div>

            {/* SMS Credits Indicator */}
            <div className="hidden sm:flex items-center gap-1.5 px-2.5 py-1.5 rounded-md bg-slate-800/70 text-xs text-slate-200">
              <Bell className="w-3.5 h-3.5 text-emerald-400" />
              <span>0 SMS</span>
            </div>

            {/* User Profile Dropdown */}
            <div className="relative">
              <button
                onClick={() => {
                  setProfileMenuOpen((v) => !v);
                  setQuickMenuOpen(false);
                }}
                className="flex items-center gap-2 pl-2 pr-2.5 py-1 rounded-md hover:bg-slate-800"
              >
                <span className="h-8 w-8 rounded-full bg-blue-600 flex items-center justify-center text-xs font-bold">
                  {(user?.full_name || "A").slice(0, 2).toUpperCase()}
                </span>
                <div className="hidden md:block text-left leading-tight">
                  <div className="text-xs font-bold">{user?.full_name}</div>
                  <div className="text-[10px] text-slate-400">{user?.role_label}</div>
                </div>
              </button>
              {profileMenuOpen && (
                <div className="absolute right-0 mt-2 w-56 surface-card rounded-lg shadow-xl py-1.5 text-sm z-40">
                  <div className="px-3 py-2 border-b border-slate-500/20">
                    <div className="font-bold text-xs">{user?.full_name}</div>
                    <div className="text-[11px] text-slate-400">{user?.email || user?.username}</div>
                  </div>
                  <Link
                    to="/settings/security"
                    onClick={() => setProfileMenuOpen(false)}
                    className="flex items-center gap-2 px-3 py-2 text-xs hover:bg-blue-600/10"
                  >
                    <KeyRound className="w-3.5 h-3.5" /> Security & 2FA
                  </Link>
                  <Link
                    to="/iam/sessions"
                    onClick={() => setProfileMenuOpen(false)}
                    className="flex items-center gap-2 px-3 py-2 text-xs hover:bg-blue-600/10"
                  >
                    <User className="w-3.5 h-3.5" /> Active Sessions
                  </Link>
                  <button
                    onClick={handleLogout}
                    className="w-full flex items-center gap-2 px-3 py-2 text-xs text-red-500 hover:bg-red-500/10"
                  >
                    <LogOut className="w-3.5 h-3.5" /> Sign Out
                  </button>
                </div>
              )}
            </div>
          </div>
        </header>

        {/* Route Outlet */}
        <main className="flex-1 p-5 max-w-[1600px] w-full mx-auto">
          <Outlet />
        </main>
      </div>
    </div>
  );
}

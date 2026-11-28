import {
  Activity,
  BarChart3,
  Bell,
  Boxes,
  Cpu,
  CreditCard,
  FileText,
  Gauge,
  Gift,
  LayoutDashboard,
  LifeBuoy,
  Link2,
  Map,
  Network,
  Package,
  Radio,
  Router,
  ScrollText,
  Settings,
  ShieldCheck,
  Sparkles,
  Ticket,
  Trash2,
  Users,
  Wifi,
  Wrench,
  Zap,
  type LucideIcon,
} from "lucide-react";

export interface NavItem {
  key: string;
  label: string;
  path: string;
  permission?: string;
  badge?: string;
  live?: boolean;
}

export interface NavGroup {
  key: string;
  label: string;
  icon: LucideIcon;
  path?: string;
  permission?: string;
  badge?: string;
  live?: boolean;
  children?: NavItem[];
}

export const SIDEBAR_NAV: NavGroup[] = [
  {
    key: "dashboard",
    label: "Dashboard",
    icon: LayoutDashboard,
    path: "/",
    permission: "dashboard",
    live: true,
  },
  {
    key: "customers",
    label: "Customers",
    icon: Users,
    permission: "customers",
    children: [
      { key: "customers/list", label: "Users", path: "/customers", permission: "customers", live: true },
      { key: "customers/map", label: "User's Location", path: "/customers/map", permission: "customers", live: true },
    ],
  },
  {
    key: "activation",
    label: "Activation",
    icon: Zap,
    permission: "activation",
    children: [
      { key: "activation/prepaid", label: "Subscriptions", path: "/activation/prepaid", permission: "activation", live: true },
      { key: "activation/compensate", label: "Compensate Outage", path: "/activation/compensate", permission: "activation", live: true },
      { key: "activation/blocked", label: "Block List", path: "/activation/blocked", permission: "activation", live: true },
    ],
  },
  {
    key: "data_usage",
    label: "Data Usage",
    icon: BarChart3,
    path: "/data-usage",
    permission: "data_usage",
    live: true,
  },
  {
    key: "vouchers",
    label: "Hotspot Vouchers",
    icon: Ticket,
    permission: "vouchers",
    children: [
      { key: "vouchers/all", label: "All Vouchers", path: "/vouchers", permission: "vouchers", live: true },
      { key: "vouchers/add", label: "Add Vouchers", path: "/vouchers/add", permission: "vouchers", live: true },
      { key: "vouchers/agents", label: "Voucher Agents", path: "/vouchers/agents", permission: "voucher_agents", live: true },
    ],
  },
  {
    key: "binding",
    label: "Hotspot Binding",
    icon: Link2,
    path: "/bindings",
    permission: "hotspot_binding",
    live: true,
  },
  {
    key: "plans",
    label: "Packages / Plans",
    icon: Package,
    permission: "plans",
    children: [
      { key: "plans/hotspot", label: "Hotspot Plans", path: "/plans/hotspot", permission: "plans", live: true },
      { key: "plans/pppoe", label: "PPPoE Plans", path: "/plans/pppoe", permission: "plans", live: true },
      { key: "plans/static", label: "Static IP Plans", path: "/plans/static", permission: "plans", live: true },
      { key: "plans/bandwidth", label: "Bandwidth & PCQ", path: "/plans/bandwidth", permission: "plans", live: true },
      { key: "plans/fup", label: "FUP & QoS", path: "/plans/fup", permission: "plans", live: true },
    ],
  },
  {
    key: "transactions",
    label: "Transactions",
    icon: CreditCard,
    permission: "transactions",
    children: [
      { key: "tx/daily", label: "Daily Transactions", path: "/transactions/daily", permission: "transactions", live: true },
      { key: "tx/period", label: "Period Reports", path: "/transactions/period", permission: "transactions", live: true },
      { key: "tx/stk", label: "STK Push Tracer", path: "/transactions/stk", permission: "transactions", live: true },
      { key: "tx/invoices", label: "Invoices", path: "/invoices", permission: "direct_payments", live: true },
    ],
  },
  {
    key: "tickets",
    label: "Support Tickets",
    icon: LifeBuoy,
    path: "/tickets",
    permission: "support_tickets",
    live: true,
  },
  {
    key: "notifications",
    label: "Notifications",
    icon: Bell,
    path: "/notifications",
    permission: "notifications",
    live: true,
  },
  {
    key: "network",
    label: "Network & MikroTik",
    icon: Router,
    permission: "network",
    children: [
      { key: "network/routers", label: "Routers", path: "/network/routers", permission: "network", live: true },
      { key: "network/topology", label: "Router Tree", path: "/network/topology", permission: "network", live: true },
      { key: "network/self-install", label: "WireGuard Self Install", path: "/network/self-install", permission: "network", live: true },
      { key: "network/pools", label: "IP Pools", path: "/network/pools", permission: "network", live: true },
      { key: "network/backups", label: "Router Backups", path: "/network/backups", permission: "network", live: true },
      { key: "network/fibermap", label: "Fiber Map GIS", path: "/network/fibermap", permission: "fiber_map", live: true },
    ],
  },
  {
    key: "smartolt",
    label: "SmartOLT & TR-069",
    icon: Network,
    permission: "smartolt",
    children: [
      { key: "olt/olts", label: "OLTs & ONUs", path: "/smartolt", permission: "smartolt" },
      { key: "acs/devices", label: "TR-069 ACS Devices", path: "/acs", permission: "tr069_acs" },
      { key: "ap/status", label: "Access Points & Chaining", path: "/access-points", permission: "access_points" },
    ],
  },
  {
    key: "portals",
    label: "Captive & Customer Portal",
    icon: Wifi,
    permission: "static_pages",
    children: [
      { key: "portals/hotspot", label: "Hotspot Settings", path: "/portals/hotspot", permission: "static_pages", live: true },
      { key: "portals/builder", label: "Page Builder", path: "/portals/builder", permission: "static_pages" },
      { key: "portals/customer", label: "Customer Portal", path: "/portals/customer", permission: "settings" },
    ],
  },
  {
    key: "inventory",
    label: "Inventory & POS",
    icon: Boxes,
    permission: "inventory",
    children: [
      { key: "inv/pos", label: "POS Terminal", path: "/inventory/pos", permission: "pos_terminal", live: true },
      { key: "inv/items", label: "Items & Stock", path: "/inventory/items", permission: "inventory", live: true },
      { key: "inv/expenses", label: "Expenses & Budgets", path: "/inventory/expenses", permission: "inventory", live: true },
    ],
  },
  {
    key: "loyalty",
    label: "Loyalty Points",
    icon: Gift,
    path: "/loyalty",
    permission: "loyalty_points",
    live: true,
  },
  {
    key: "diagnostics",
    label: "Fix Hotspot / PPPoE",
    icon: Wrench,
    path: "/diagnostics",
    permission: "fix_hotspot",
    live: true,
  },
  {
    key: "settings",
    label: "Settings & Security",
    icon: Settings,
    permission: "settings",
    children: [
      { key: "iam/users", label: "Administrator Users & RBAC", path: "/iam/users", permission: "user_management", live: true },
      { key: "iam/sessions", label: "Active Sessions", path: "/iam/sessions", live: true },
      { key: "settings/security", label: "My Account & 2FA", path: "/settings/security", live: true },
      { key: "settings/general", label: "General Settings", path: "/settings/general", permission: "settings" },
      { key: "settings/gateway", label: "Payment Gateway", path: "/settings/gateway", permission: "payment_gateway", live: true },
    ],
  },
  {
    key: "logs",
    label: "Audit & System Logs",
    icon: ScrollText,
    path: "/iam/audit-logs",
    permission: "logs",
    live: true,
  },
  {
    key: "ai",
    label: "AI Assistant",
    icon: Sparkles,
    path: "/ai-assistant",
    permission: "ai_assistant",
    live: true,
  },
  {
    key: "recycle",
    label: "Recycle Bin",
    icon: Trash2,
    path: "/recycle-bin",
    permission: "recycle_bin",
    live: true,
  },
];

// Unused icons kept imported cleanly if expanded
export const EXTRA_ICONS = { Activity, Cpu, FileText, Gauge, Map, Radio, ShieldCheck };

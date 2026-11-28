"""
Granular 48-section RBAC catalog + 6 base roles + default-deny route guard.
Mirrors and hardens ISP Ledger's full section-access matrix.
"""
from __future__ import annotations

from dataclasses import dataclass
from ninja.errors import HttpError


@dataclass(frozen=True)
class PermissionDef:
    key: str
    label: str
    group: str


# Complete 48 granular permissions matching BeeSync's full ISP ERP surface
PERMISSION_CATALOG: list[PermissionDef] = [
    # Core Operations
    PermissionDef("dashboard", "Dashboard", "Core Operations"),
    PermissionDef("customers", "Customers", "Core Operations"),
    PermissionDef("activation", "Activation / Prepaid Users", "Core Operations"),
    PermissionDef("data_usage", "Data Usage", "Core Operations"),
    PermissionDef("support_tickets", "Support Tickets", "Core Operations"),
    PermissionDef("loyalty_points", "Loyalty Points", "Core Operations"),
    # Plans, Vouchers & Bindings
    PermissionDef("plans", "Packages / Plans", "Plans & Vouchers"),
    PermissionDef("advanced_bandwidth", "Advanced Bandwidth (PCQ)", "Plans & Vouchers"),
    PermissionDef("qos", "Quality of Service", "Plans & Vouchers"),
    PermissionDef("social_bundles", "Social Media Bundles", "Plans & Vouchers"),
    PermissionDef("app_packages", "App Only Packages", "Plans & Vouchers"),
    PermissionDef("vouchers", "Hotspot Vouchers", "Plans & Vouchers"),
    PermissionDef("voucher_agents", "Voucher Agents", "Plans & Vouchers"),
    PermissionDef("hotspot_binding", "Hotspot Binding", "Plans & Vouchers"),
    # Billing & Payments
    PermissionDef("transactions", "Reports / Transactions", "Billing & Payments"),
    PermissionDef("direct_payments", "Direct Payments / Invoices", "Billing & Payments"),
    PermissionDef("payment_gateway", "Payment Gateway", "Billing & Payments"),
    PermissionDef("withdraw", "Withdrawals & Payouts", "Billing & Payments"),
    # Network, Fiber & CPE
    PermissionDef("network", "Network (Routers / Pool / Interfaces)", "Network & Hardware"),
    PermissionDef("radius", "RADIUS / AAA", "Network & Hardware"),
    PermissionDef("network_discovery", "Network Discovery", "Network & Hardware"),
    PermissionDef("fiber_map", "Fiber Map GIS", "Network & Hardware"),
    PermissionDef("smartolt", "SmartOLT", "Network & Hardware"),
    PermissionDef("tr069_acs", "TR069 ACS", "Network & Hardware"),
    PermissionDef("lan_access", "Device Access (LAN)", "Network & Hardware"),
    PermissionDef("access_points", "Access Points & Chaining", "Network & Hardware"),
    PermissionDef("access_aps", "Access Hotspot APs", "Network & Hardware"),
    PermissionDef("uisp", "UISP Hosting", "Network & Hardware"),
    PermissionDef("pppoe_settings", "PPPoE Settings", "Network & Hardware"),
    PermissionDef("fix_hotspot", "Fix Hotspot & PPPoE Tools", "Network & Hardware"),
    PermissionDef("track_technician", "Track Technician GPS", "Network & Hardware"),
    # Messaging & Portals
    PermissionDef("notifications", "Notifications / Messaging", "Messaging & Portals"),
    PermissionDef("static_pages", "Static Pages & Captive Portals", "Messaging & Portals"),
    # Inventory, POS & Back-Office ERP
    PermissionDef("inventory", "Inventory & Expenses", "Inventory & ERP"),
    PermissionDef("pos_terminal", "POS Terminal", "Inventory & ERP"),
    PermissionDef("quotes", "Quotes", "Inventory & ERP"),
    PermissionDef("notebook", "Team Notebook", "Inventory & ERP"),
    # System, Security & Extras
    PermissionDef("settings", "Settings", "System & Security"),
    PermissionDef("user_management", "User Management & RBAC", "System & Security"),
    PermissionDef("bulk_actions", "Bulk Actions", "System & Security"),
    PermissionDef("audit_cleanup", "Audit & Cleanup", "System & Security"),
    PermissionDef("logs", "System & Router Logs", "System & Security"),
    PermissionDef("recycle_bin", "Recycle Bin", "System & Security"),
    PermissionDef("ai_assistant", "AI Assistant", "System & Security"),
    PermissionDef("extras", "Extras (App, SMS, Tutorials, Payroll)", "System & Security"),
    PermissionDef("personalized_support", "Personalized Support", "System & Security"),
    PermissionDef("community", "Social Spot / Support", "System & Security"),
]

VALID_PERMISSION_KEYS: frozenset[str] = frozenset(p.key for p in PERMISSION_CATALOG)

ROLE_DEFAULT_PERMISSIONS: dict[str, set[str]] = {
    "super_admin": set(VALID_PERMISSION_KEYS),
    "admin": set(VALID_PERMISSION_KEYS) - {"payment_gateway", "withdraw"},
    "sales": {
        "dashboard",
        "customers",
        "activation",
        "vouchers",
        "transactions",
        "direct_payments",
        "quotes",
        "pos_terminal",
        "support_tickets",
    },
    "agent": {
        "dashboard",
        "vouchers",
        "voucher_agents",
        "transactions",
    },
    "technician": {
        "dashboard",
        "customers",
        "activation",
        "network",
        "network_discovery",
        "fiber_map",
        "smartolt",
        "tr069_acs",
        "access_points",
        "access_aps",
        "lan_access",
        "fix_hotspot",
        "track_technician",
        "support_tickets",
        "logs",
    },
    "report_viewer": {
        "dashboard",
        "data_usage",
        "transactions",
        "logs",
    },
}


def get_effective_permissions(user) -> list[str]:
    """
    Compute effective section permissions:
    - SuperAdmin ALWAYS gets unrestricted access (cannot be locked out).
    - Non-SuperAdmin with explicit `section_permissions` uses that exact subset.
    - Otherwise inherits defaults from `user.role`.
    """
    if not user or not getattr(user, "is_authenticated", False):
        return []
    if getattr(user, "role", None) == "super_admin" or getattr(user, "is_superuser", False):
        return sorted(VALID_PERMISSION_KEYS)
    explicit = getattr(user, "section_permissions", None) or []
    if explicit:
        return sorted(k for k in explicit if k in VALID_PERMISSION_KEYS)
    return sorted(ROLE_DEFAULT_PERMISSIONS.get(user.role, set()))


def user_has_permission(user, permission_key: str) -> bool:
    if not user or not getattr(user, "is_authenticated", False):
        return False
    if permission_key not in VALID_PERMISSION_KEYS:
        return False
    return permission_key in get_effective_permissions(user)


def assert_permission(request, permission_key: str) -> None:
    """Default-deny RBAC assertion for Django Ninja endpoints."""
    user = getattr(request, "auth", None) or getattr(request, "user", None)
    if not user_has_permission(user, permission_key):
        raise HttpError(403, f"Missing required permission: '{permission_key}'.")

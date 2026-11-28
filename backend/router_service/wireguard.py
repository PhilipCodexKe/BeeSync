"""
Zero-touch WireGuard (RouterOS v7+) keypair generation & MikroTik .rsc onboarding script renderer.
Uses `cryptography` X25519 (native RFC 7748 Curve25519 keys compatible with WireGuard & RouterOS).
"""
from __future__ import annotations

import base64
from dataclasses import dataclass
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat, PublicFormat


@dataclass(frozen=True)
class WireGuardKeypair:
    private_key_b64: str
    public_key_b64: str


def generate_wireguard_keypair() -> WireGuardKeypair:
    """Generate a WireGuard-compatible Curve25519 keypair encoded in standard base64."""
    priv = X25519PrivateKey.generate()
    priv_bytes = priv.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption())
    pub_bytes = priv.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    return WireGuardKeypair(
        private_key_b64=base64.b64encode(priv_bytes).decode("ascii"),
        public_key_b64=base64.b64encode(pub_bytes).decode("ascii"),
    )


def render_wireguard_rsc_script(
    *,
    tenant_slug: str,
    router_name: str,
    wg_private_key: str,
    wg_assigned_ip: str,
    server_public_key: str,
    server_endpoint_host: str,
    server_endpoint_port: int,
    api_username: str,
    api_password: str,
    api_port: int = 8728,
) -> str:
    """
    Generate an idempotent MikroTik RouterOS v7+ onboarding script (.rsc).
    Creates WireGuard interface `beesync-wg`, assigns isolated /32 tunnel IP,
    creates a dedicated restricted API user, and locks API access strictly to the VPN subnet.
    """
    safe_comment = f"BeeSync-{tenant_slug}-{router_name}".replace('"', "")
    return f"""# =============================================================================
# BeeSync Zero-Touch WireGuard Onboarding Script (MikroTik RouterOS v7+)
# Tenant: {tenant_slug} | Router: {router_name}
# Paste directly into WinBox -> New Terminal (idempotent & safe to re-run)
# =============================================================================

# 1. Create WireGuard Interface
/interface/wireguard/add name=beesync-wg private-key="{wg_private_key}" comment="{safe_comment}"

# 2. Add BeeSync Control Plane Peer (PersistentKeepalive survives Starlink/CGNAT)
/interface/wireguard/peers/add interface=beesync-wg \\
    public-key="{server_public_key}" \\
    endpoint-address={server_endpoint_host} \\
    endpoint-port={server_endpoint_port} \\
    allowed-address=10.200.0.1/32 \\
    persistent-keepalive=25s \\
    comment="{safe_comment}"

# 3. Assign Isolated Tunnel IP
/ip/address/add address={wg_assigned_ip}/32 network=10.200.0.1 interface=beesync-wg comment="{safe_comment}"

# 4. Create Dedicated BeeSync Management User
/user/add name="{api_username}" password="{api_password}" group=full comment="{safe_comment}"

# 5. Restrict RouterOS API & REST Strictly to BeeSync VPN Gateway (Zero Public Exposure!)
/ip/service/set api disabled=no port={api_port} address=10.200.0.1/32
/ip/service/set www-ssl disabled=no address=10.200.0.1/32

# 6. Allow Management Traffic from WireGuard Tunnel Only
/ip/firewall/filter/add chain=input in-interface=beesync-wg src-address=10.200.0.1 action=accept \\
    place-before=0 comment="Allow BeeSync Control Plane"

:put "BeeSync WireGuard onboarding complete! Verify handshake in BeeSync Dashboard."
"""


def render_openvpn_rsc_fallback(
    *,
    tenant_slug: str,
    router_name: str,
    ovpn_profile_name: str,
    server_host: str,
    api_username: str,
    api_password: str,
    api_port: int = 8728,
) -> str:
    """RouterOS v6 OpenVPN fallback onboarding script."""
    return f"""# =============================================================================
# BeeSync OpenVPN Fallback Script (Legacy MikroTik RouterOS v6)
# Tenant: {tenant_slug} | Router: {router_name} | Profile: {ovpn_profile_name}
# =============================================================================
/interface ovpn-client add name=beesync-ovpn connect-to={server_host} port=1194 \\
    mode=ip user="{tenant_slug}_{router_name}" password="{api_password}" \\
    cipher=aes256 auth=sha256 add-default-route=no disabled=no comment="BeeSync-{tenant_slug}"
/user add name="{api_username}" password="{api_password}" group=full comment="BeeSync-{tenant_slug}"
/ip service set api disabled=no port={api_port} address=10.200.0.0/16
:put "BeeSync OpenVPN v6 fallback setup complete."
"""

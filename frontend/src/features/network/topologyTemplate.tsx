import type { TopologyNodeItem } from "@/api/types";

/**
 * Pure frontend example ISP family tree for Template Preview mode (zero DB writes).
 */
export const TEMPLATE_NODES: TopologyNodeItem[] = [
  {
    id: "tpl-isp",
    parent_id: null,
    router_id: null,
    name: "ISP Fiber Uplink",
    node_type: "isp",
    ip_address: "41.90.0.1",
    link_label: "",
    status: "online",
    sort_order: 0,
    notes: "Primary 10G upstream fiber transit",
    is_mikrotik_linked: false,
    routeros_version: "",
    cpu_load: 0,
    memory_used_pct: 0,
    uptime_str: "",
    active_hotspot_count: 0,
    active_pppoe_count: 0,
    active_static_count: 0,
  },
  {
    id: "tpl-core",
    parent_id: "tpl-isp",
    router_id: null,
    name: "Core-CCR2004-POP",
    node_type: "mikrotik",
    ip_address: "10.200.1.1",
    link_label: "SFP+ 10G",
    status: "online",
    sort_order: 0,
    notes: "Main NOC MikroTik core router",
    is_mikrotik_linked: true,
    routeros_version: "7.16.2",
    cpu_load: 18,
    memory_used_pct: 34,
    uptime_str: "42d 11h",
    active_hotspot_count: 38,
    active_pppoe_count: 96,
    active_static_count: 8,
  },
  {
    id: "tpl-westlands",
    parent_id: "tpl-core",
    router_id: null,
    name: "Westlands-RB5009",
    node_type: "mikrotik",
    ip_address: "10.200.1.2",
    link_label: "ether2 · 1G",
    status: "online",
    sort_order: 0,
    notes: "Westlands distribution MikroTik",
    is_mikrotik_linked: true,
    routeros_version: "7.16.1",
    cpu_load: 24,
    memory_used_pct: 41,
    uptime_str: "19d 4h",
    active_hotspot_count: 22,
    active_pppoe_count: 42,
    active_static_count: 3,
  },
  {
    id: "tpl-switch",
    parent_id: "tpl-core",
    router_id: null,
    name: "Kilimani-Switch-24P",
    node_type: "switch",
    ip_address: "10.200.1.10",
    link_label: "SFP2 · 10G",
    status: "online",
    sort_order: 1,
    notes: "Core PoE distribution switch",
    is_mikrotik_linked: false,
    routeros_version: "",
    cpu_load: 0,
    memory_used_pct: 0,
    uptime_str: "",
    active_hotspot_count: 0,
    active_pppoe_count: 0,
    active_static_count: 0,
  },
  {
    id: "tpl-olt",
    parent_id: "tpl-core",
    router_id: null,
    name: "Roysambu-OLT-01",
    node_type: "olt",
    ip_address: "10.200.1.20",
    link_label: "Fiber Trunk",
    status: "online",
    sort_order: 2,
    notes: "GPON OLT serving Roysambu fiber drops",
    is_mikrotik_linked: false,
    routeros_version: "",
    cpu_load: 0,
    memory_used_pct: 0,
    uptime_str: "",
    active_hotspot_count: 0,
    active_pppoe_count: 0,
    active_static_count: 0,
  },
  {
    id: "tpl-sub-a",
    parent_id: "tpl-westlands",
    router_id: null,
    name: "Block-A-SubRouter",
    node_type: "router",
    ip_address: "192.168.10.1",
    link_label: "ether3",
    status: "online",
    sort_order: 0,
    notes: "Apartment Block A floor router",
    is_mikrotik_linked: false,
    routeros_version: "",
    cpu_load: 0,
    memory_used_pct: 0,
    uptime_str: "",
    active_hotspot_count: 0,
    active_pppoe_count: 0,
    active_static_count: 0,
  },
  {
    id: "tpl-ap-b",
    parent_id: "tpl-westlands",
    router_id: null,
    name: "Block-B-AP-Sector",
    node_type: "ap",
    ip_address: "192.168.10.12",
    link_label: "PoE 4",
    status: "online",
    sort_order: 1,
    notes: "5GHz hotspot sector antenna",
    is_mikrotik_linked: false,
    routeros_version: "",
    cpu_load: 0,
    memory_used_pct: 0,
    uptime_str: "",
    active_hotspot_count: 0,
    active_pppoe_count: 0,
    active_static_count: 0,
  },
  {
    id: "tpl-gate-rtr",
    parent_id: "tpl-switch",
    router_id: null,
    name: "Estate-Gate-Router",
    node_type: "router",
    ip_address: "192.168.20.1",
    link_label: "Port 8",
    status: "online",
    sort_order: 0,
    notes: "Gatehouse Wi-Fi & CCTV router",
    is_mikrotik_linked: false,
    routeros_version: "",
    cpu_load: 0,
    memory_used_pct: 0,
    uptime_str: "",
    active_hotspot_count: 0,
    active_pppoe_count: 0,
    active_static_count: 0,
  },
  {
    id: "tpl-ap-off",
    parent_id: "tpl-switch",
    router_id: null,
    name: "Rooftop-AP-02",
    node_type: "ap",
    ip_address: "192.168.20.15",
    link_label: "PoE 12",
    status: "offline",
    sort_order: 1,
    notes: "Example offline AP — notice the red ring & dashed outage line",
    is_mikrotik_linked: false,
    routeros_version: "",
    cpu_load: 0,
    memory_used_pct: 0,
    uptime_str: "",
    active_hotspot_count: 0,
    active_pppoe_count: 0,
    active_static_count: 0,
  },
  {
    id: "tpl-tower-ap",
    parent_id: "tpl-olt",
    router_id: null,
    name: "Tower-South-AP",
    node_type: "ap",
    ip_address: "192.168.30.5",
    link_label: "PON-1",
    status: "online",
    sort_order: 0,
    notes: "South mast hotspot access point",
    is_mikrotik_linked: false,
    routeros_version: "",
    cpu_load: 0,
    memory_used_pct: 0,
    uptime_str: "",
    active_hotspot_count: 0,
    active_pppoe_count: 0,
    active_static_count: 0,
  },
];

/**
 * Reusable inline SVG hardware symbols defined once in <defs> and stamped via <use>.
 * Zero external assets, razor-sharp at any zoom, and 100% self-contained in SVG/PNG exports.
 */
export function HardwareSymbolDefs() {
  return (
    <defs>
      {/* Subtle glossy radial highlight for circular badges */}
      <linearGradient id="node-gloss" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stopColor="#ffffff" stopOpacity="0.24" />
        <stop offset="55%" stopColor="#ffffff" stopOpacity="0.04" />
        <stop offset="100%" stopColor="#000000" stopOpacity="0.16" />
      </linearGradient>

      {/* ISP Uplink: Fiber Globe + Uplink Beam */}
      <symbol id="hw-isp" viewBox="-24 -24 48 48">
        <circle cx="0" cy="0" r="13.5" fill="rgba(255,255,255,0.14)" stroke="#ffffff" strokeWidth="1.7" />
        <ellipse cx="0" cy="0" rx="6.2" ry="13.5" fill="none" stroke="#ffffff" strokeWidth="1.4" />
        <path d="M -13 0 H 13 M -11.4 -6.5 H 11.4 M -11.4 6.5 H 11.4" stroke="#ffffff" strokeWidth="1.3" opacity="0.9" />
        <circle cx="0" cy="0" r="2.2" fill="#e0e7ff" />
      </symbol>

      {/* MikroTik Core: 1U RouterBOARD Rack Chassis with SFP/ETH Ports & LEDs */}
      <symbol id="hw-mikrotik" viewBox="-24 -24 48 48">
        {/* Rack ears */}
        <rect x="-17" y="-6.5" width="34" height="13" rx="2.6" fill="#0f172a" fillOpacity="0.32" stroke="#ffffff" strokeWidth="1.6" />
        {/* Top faceplate highlight */}
        <rect x="-15.5" y="-5" width="31" height="4.2" rx="1.2" fill="#ffffff" fillOpacity="0.18" />
        {/* Status LEDs (left) */}
        <circle cx="-12.5" cy="1.8" r="1.4" fill="#34d399" />
        <circle cx="-8.8" cy="1.8" r="1.4" fill="#93c5fd" />
        {/* Ethernet port cutouts */}
        <rect x="-4.5" y="-0.6" width="3.2" height="4.4" rx="0.6" fill="#ffffff" />
        <rect x="-0.2" y="-0.6" width="3.2" height="4.4" rx="0.6" fill="#ffffff" />
        <rect x="4.1" y="-0.6" width="3.2" height="4.4" rx="0.6" fill="#ffffff" />
        {/* SFP+ cage */}
        <rect x="9" y="-1.1" width="5.2" height="5.2" rx="0.9" fill="none" stroke="#bfdbfe" strokeWidth="1.4" />
        <rect x="10.4" y="0.4" width="2.4" height="2.2" rx="0.4" fill="#bfdbfe" />
        {/* Tiny dual antennas hint above */}
        <path d="M -9 -6.5 V -13 M 9 -6.5 V -13" stroke="#ffffff" strokeWidth="1.8" strokeLinecap="round" />
        <circle cx="-9" cy="-13.5" r="1.4" fill="#ffffff" />
        <circle cx="9" cy="-13.5" r="1.4" fill="#ffffff" />
      </symbol>

      {/* Sub-Router: Dual-Antenna CPE / Estate Router */}
      <symbol id="hw-router" viewBox="-24 -24 48 48">
        {/* Angled antennas */}
        <path d="M -8 -1 L -12 -13.5 M 8 -1 L 12 -13.5" stroke="#ffffff" strokeWidth="2.1" strokeLinecap="round" />
        <circle cx="-12" cy="-14" r="1.4" fill="#e0f2fe" />
        <circle cx="12" cy="-14" r="1.4" fill="#e0f2fe" />
        {/* Wireless pulse between antennas */}
        <path d="M -4 -9 A 5.5 5.5 0 0 1 4 -9" fill="none" stroke="#bae6fd" strokeWidth="1.4" strokeLinecap="round" />
        {/* Router body */}
        <path d="M -14 0 L -11.5 -3.5 H 11.5 L 14 0 Z" fill="#ffffff" fillOpacity="0.28" stroke="#ffffff" strokeWidth="1.3" strokeLinejoin="round" />
        <rect x="-14" y="0" width="28" height="9" rx="2.5" fill="#0f172a" fillOpacity="0.3" stroke="#ffffff" strokeWidth="1.6" />
        {/* Front LED indicators */}
        <circle cx="-9" cy="4.5" r="1.4" fill="#34d399" />
        <circle cx="-4.5" cy="4.5" r="1.4" fill="#ffffff" />
        <circle cx="0" cy="4.5" r="1.4" fill="#ffffff" />
        <rect x="4.5" y="3.3" width="6" height="2.4" rx="1" fill="#bae6fd" />
      </symbol>

      {/* Switch: Managed Multi-Port Switch */}
      <symbol id="hw-switch" viewBox="-24 -24 48 48">
        <rect x="-16" y="-8" width="32" height="16" rx="2.8" fill="#0f172a" fillOpacity="0.3" stroke="#ffffff" strokeWidth="1.6" />
        {/* Port row 1 */}
        <rect x="-12.5" y="-4.5" width="3.5" height="3.2" rx="0.6" fill="#ffffff" />
        <rect x="-7.5" y="-4.5" width="3.5" height="3.2" rx="0.6" fill="#ffffff" />
        <rect x="-2.5" y="-4.5" width="3.5" height="3.2" rx="0.6" fill="#ffffff" />
        <rect x="2.5" y="-4.5" width="3.5" height="3.2" rx="0.6" fill="#ffffff" />
        {/* Port row 2 */}
        <rect x="-12.5" y="1" width="3.5" height="3.2" rx="0.6" fill="#99f6e4" />
        <rect x="-7.5" y="1" width="3.5" height="3.2" rx="0.6" fill="#99f6e4" />
        <rect x="-2.5" y="1" width="3.5" height="3.2" rx="0.6" fill="#99f6e4" />
        <rect x="2.5" y="1" width="3.5" height="3.2" rx="0.6" fill="#99f6e4" />
        {/* Uplink SFP bay right */}
        <rect x="8.5" y="-4.5" width="4.5" height="8.7" rx="1" fill="none" stroke="#ffffff" strokeWidth="1.4" />
        <circle cx="10.7" cy="-1.5" r="1.1" fill="#34d399" />
      </symbol>

      {/* Access Point: Wireless Sector / Tower AP */}
      <symbol id="hw-ap" viewBox="-24 -24 48 48">
        {/* Signal waves */}
        <path d="M -12.5 -4.5 A 16 16 0 0 1 12.5 -4.5" fill="none" stroke="#ffffff" strokeWidth="1.7" strokeLinecap="round" opacity="0.65" />
        <path d="M -8.8 -0.5 A 11 11 0 0 1 8.8 -0.5" fill="none" stroke="#ffffff" strokeWidth="1.8" strokeLinecap="round" opacity="0.88" />
        <path d="M -5 3.3 A 6 6 0 0 1 5 3.3" fill="none" stroke="#ffffff" strokeWidth="1.8" strokeLinecap="round" />
        {/* AP dome / emitter */}
        <circle cx="0" cy="7.5" r="3.4" fill="#ffffff" />
        <path d="M 0 11 V 15 M -4.5 15 H 4.5" stroke="#ddd6fe" strokeWidth="1.8" strokeLinecap="round" />
      </symbol>

      {/* OLT / Fiber: Dual-Shelf Optical Line Terminal */}
      <symbol id="hw-olt" viewBox="-24 -24 48 48">
        <rect x="-15" y="-11.5" width="30" height="9.5" rx="2.2" fill="#0f172a" fillOpacity="0.3" stroke="#ffffff" strokeWidth="1.5" />
        <rect x="-15" y="1.5" width="30" height="9.5" rx="2.2" fill="#0f172a" fillOpacity="0.3" stroke="#ffffff" strokeWidth="1.5" />
        {/* Optical PON ports top */}
        <circle cx="-10" cy="-6.8" r="1.5" fill="#34d399" />
        <rect x="-5" y="-8.4" width="3.2" height="3.2" rx="0.6" fill="#fbcfe8" />
        <rect x="0" y="-8.4" width="3.2" height="3.2" rx="0.6" fill="#fbcfe8" />
        <rect x="5" y="-8.4" width="3.2" height="3.2" rx="0.6" fill="#fbcfe8" />
        <rect x="10" y="-8.4" width="2.4" height="3.2" rx="0.6" fill="#ffffff" />
        {/* Optical PON ports bottom */}
        <circle cx="-10" cy="6.2" r="1.5" fill="#34d399" />
        <rect x="-5" y="4.6" width="3.2" height="3.2" rx="0.6" fill="#ffffff" />
        <rect x="0" y="4.6" width="3.2" height="3.2" rx="0.6" fill="#ffffff" />
        <rect x="5" y="4.6" width="3.2" height="3.2" rx="0.6" fill="#ffffff" />
        <rect x="10" y="4.6" width="2.4" height="3.2" rx="0.6" fill="#fbcfe8" />
      </symbol>
    </defs>
  );
}

import { useEffect, useMemo, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import {
  Check,
  Compass,
  Copy,
  Crosshair,
  Download,
  ExternalLink,
  Layers,
  MapPin,
  Navigation,
  Radio,
  Search,
  Sparkles,
  Users,
  X,
} from "lucide-react";
import { ApiError, apiRequest } from "@/api/client";
import type { CustomerMapPoint, CustomerMapSummary, FiberNodeRow, RouterItem } from "@/api/types";
import { useAuth } from "@/contexts/AuthContext";
import { useTheme } from "@/contexts/ThemeContext";

type BaseLayerMode = "auto" | "street" | "satellite";
type StatusFilter = "all" | "online" | "active" | "grace" | "expired" | "unmapped";

const DEFAULT_CENTER: [number, number] = [-1.286389, 36.817223]; // Nairobi default
const DEFAULT_ZOOM = 12;

function getPinStyle(c: CustomerMapPoint): { color: string; ring: string; label: string } {
  if (c.is_online) return { color: "#10b981", ring: "rgba(16,185,129,0.35)", label: "Online" };
  if (c.current_status === "active") return { color: "#22c55e", ring: "rgba(34,197,94,0.30)", label: "Active" };
  if (c.current_status === "grace") return { color: "#f59e0b", ring: "rgba(245,158,11,0.35)", label: "Grace Period" };
  if (c.current_status === "expired" || c.current_status === "suspended") {
    return { color: "#ef4444", ring: "rgba(239,68,68,0.35)", label: "Expired" };
  }
  return { color: "#3b82f6", ring: "rgba(59,130,246,0.30)", label: "New" };
}

function createCustomerIcon(c: CustomerMapPoint, isSelected: boolean): L.DivIcon {
  const { color, ring } = getPinStyle(c);
  const size = isSelected ? 18 : 13;
  const border = isSelected ? "3px solid #ffffff" : "2px solid #ffffff";
  return L.divIcon({
    className: "",
    iconSize: [size + 10, size + 10],
    iconAnchor: [(size + 10) / 2, (size + 10) / 2],
    html: `<div style="width:${size + 10}px;height:${size + 10}px;display:flex;align-items:center;justify-content:center;border-radius:9999px;background:${ring};">
      <div style="width:${size}px;height:${size}px;border-radius:9999px;background:${color};border:${border};box-shadow:0 2px 6px rgba(0,0,0,0.45);"></div>
    </div>`,
  });
}

function createClusterIcon(count: number, hasExpired: boolean): L.DivIcon {
  const bg = hasExpired ? "#f59e0b" : "#2563eb";
  const ring = hasExpired ? "rgba(245,158,11,0.3)" : "rgba(37,99,235,0.3)";
  const size = count >= 50 ? 44 : count >= 10 ? 38 : 32;
  return L.divIcon({
    className: "",
    iconSize: [size, size],
    iconAnchor: [size / 2, size / 2],
    html: `<div style="width:${size}px;height:${size}px;border-radius:9999px;background:${ring};display:flex;align-items:center;justify-content:center;">
      <div style="width:${size - 8}px;height:${size - 8}px;border-radius:9999px;background:${bg};color:#fff;font-size:11px;font-weight:800;display:flex;align-items:center;justify-content:center;border:2px solid #fff;box-shadow:0 2px 6px rgba(0,0,0,0.4);">${count}</div>
    </div>`,
  });
}

function createFiberIcon(nodeType: string): L.DivIcon {
  const colors: Record<string, string> = {
    POP: "#a855f7",
    OLT: "#ec4899",
    Closure: "#06b6d4",
    Splitter: "#14b8a6",
    ODB: "#6366f1",
    Drop: "#8b5cf6",
  };
  const bg = colors[nodeType] || "#6366f1";
  return L.divIcon({
    className: "",
    iconSize: [22, 22],
    iconAnchor: [11, 11],
    html: `<div style="width:16px;height:16px;margin:3px;transform:rotate(45deg);background:${bg};border:2px solid #fff;border-radius:3px;box-shadow:0 2px 5px rgba(0,0,0,0.5);"></div>`,
  });
}

export function CustomersMapPage() {
  const { tenant } = useAuth();
  const { theme } = useTheme();
  const qc = useQueryClient();
  const currency = tenant?.currency_code || "Ksh.";

  // Filters
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("all");
  const [serviceType, setServiceType] = useState("");
  const [routerId, setRouterId] = useState("");
  const [search, setSearch] = useState("");
  const [baseLayer, setBaseLayer] = useState<BaseLayerMode>("auto");
  const [showFiberOverlay, setShowFiberOverlay] = useState(false);

  // Selected customer & Pin Editor state
  const [selected, setSelected] = useState<CustomerMapPoint | null>(null);
  const [pinningTarget, setPinningTarget] = useState<CustomerMapPoint | null>(null);
  const [draftLat, setDraftLat] = useState("");
  const [draftLng, setDraftLng] = useState("");
  const [draftAddress, setDraftAddress] = useState("");
  const [placeQuery, setPlaceQuery] = useState("");
  const [geocoding, setGeocoding] = useState(false);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Leaflet refs
  const mapElRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const tileLayerRef = useRef<L.TileLayer | null>(null);
  const markersLayerRef = useRef<L.LayerGroup | null>(null);
  const fiberLayerRef = useRef<L.LayerGroup | null>(null);
  const draftMarkerRef = useRef<L.Marker | null>(null);
  const [zoomLevel, setZoomLevel] = useState(DEFAULT_ZOOM);
  const didInitialFitRef = useRef(false);

  // Queries
  const { data: mapData, isLoading } = useQuery<CustomerMapSummary>({
    queryKey: ["customers-map", statusFilter, serviceType, routerId, search],
    queryFn: () => {
      const qs = new URLSearchParams();
      if (statusFilter !== "all") qs.set("status", statusFilter);
      if (serviceType) qs.set("service_type", serviceType);
      if (routerId) qs.set("router_id", routerId);
      if (search.trim()) qs.set("search", search.trim());
      return apiRequest<CustomerMapSummary>(`/billing/customers/map?${qs.toString()}`);
    },
  });

  const { data: routers = [] } = useQuery<RouterItem[]>({
    queryKey: ["network-routers"],
    queryFn: () => apiRequest<RouterItem[]>("/network/routers"),
  });

  const { data: fiberNodes = [] } = useQuery<FiberNodeRow[]>({
    queryKey: ["erp-fiber"],
    queryFn: () => apiRequest<FiberNodeRow[]>("/erp/fiber/nodes"),
    enabled: showFiberOverlay,
  });

  const customers = mapData?.customers ?? [];
  const mappedCustomers = useMemo(
    () => customers.filter((c) => c.latitude !== null && c.longitude !== null),
    [customers]
  );

  // Save location mutation
  const saveLocation = useMutation({
    mutationFn: () => {
      if (!pinningTarget) throw new Error("Select a customer first.");
      return apiRequest(`/billing/customers/${pinningTarget.id}/location`, {
        method: "PATCH",
        body: JSON.stringify({
          latitude: draftLat.trim() ? Number(draftLat) : null,
          longitude: draftLng.trim() ? Number(draftLng) : null,
          address: draftAddress,
        }),
      });
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["customers-map"] });
      qc.invalidateQueries({ queryKey: ["billing-customers"] });
      setFeedback(`Saved GPS location for ${pinningTarget?.full_name}.`);
      setError(null);
      if (pinningTarget && draftLat.trim() && draftLng.trim()) {
        const latNum = Number(draftLat);
        const lngNum = Number(draftLng);
        setSelected({
          ...pinningTarget,
          latitude: latNum,
          longitude: lngNum,
          address: draftAddress,
        });
        mapRef.current?.flyTo([latNum, lngNum], 16, { duration: 0.7 });
      }
      setPinningTarget(null);
    },
    onError: (err) => setError(err instanceof ApiError ? err.message : "Failed to save location."),
  });

  // Initialize Leaflet map once
  useEffect(() => {
    if (!mapElRef.current || mapRef.current) return;
    const map = L.map(mapElRef.current, {
      center: DEFAULT_CENTER,
      zoom: DEFAULT_ZOOM,
      zoomControl: true,
    });
    markersLayerRef.current = L.layerGroup().addTo(map);
    fiberLayerRef.current = L.layerGroup().addTo(map);
    map.on("zoomend", () => setZoomLevel(map.getZoom()));
    mapRef.current = map;

    return () => {
      map.remove();
      mapRef.current = null;
      tileLayerRef.current = null;
      markersLayerRef.current = null;
      fiberLayerRef.current = null;
      draftMarkerRef.current = null;
    };
  }, []);

  // Switch tile layer (100% free — zero API keys: OSM Street/Dark + Esri Satellite)
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    if (tileLayerRef.current) {
      map.removeLayer(tileLayerRef.current);
    }
    const container = map.getContainer();
    let url = "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
    let attribution = "&copy; OpenStreetMap contributors";

    if (baseLayer === "satellite") {
      url = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}";
      attribution = "Tiles &copy; Esri &mdash; Maxar, Earthstar Geographics";
      container.classList.remove("beesync-map-dark");
    } else if (baseLayer === "auto" && theme === "dark") {
      container.classList.add("beesync-map-dark");
    } else {
      container.classList.remove("beesync-map-dark");
    }

    tileLayerRef.current = L.tileLayer(url, { maxZoom: 19, attribution }).addTo(map);
  }, [baseLayer, theme]);

  // Click-to-pin handler when pinningTarget is active
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    const onClick = (ev: L.LeafletMouseEvent) => {
      if (!pinningTarget) return;
      const latStr = ev.latlng.lat.toFixed(6);
      const lngStr = ev.latlng.lng.toFixed(6);
      setDraftLat(latStr);
      setDraftLng(lngStr);
      setFeedback(`Dropped pin at ${latStr}, ${lngStr} — click Save Location to confirm.`);
    };

    map.on("click", onClick);
    return () => {
      map.off("click", onClick);
    };
  }, [pinningTarget]);

  // Render draft pin marker while pinning
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    if (draftMarkerRef.current) {
      map.removeLayer(draftMarkerRef.current);
      draftMarkerRef.current = null;
    }
    const latNum = Number(draftLat);
    const lngNum = Number(draftLng);
    if (pinningTarget && draftLat.trim() && draftLng.trim() && !Number.isNaN(latNum) && !Number.isNaN(lngNum)) {
      const m = L.marker([latNum, lngNum], {
        draggable: true,
        icon: L.divIcon({
          className: "",
          iconSize: [28, 28],
          iconAnchor: [14, 14],
          html: `<div style="width:28px;height:28px;border-radius:9999px;background:rgba(59,130,246,0.35);display:flex;align-items:center;justify-content:center;">
            <div style="width:16px;height:16px;border-radius:9999px;background:#2563eb;border:3px solid #fff;box-shadow:0 2px 8px rgba(0,0,0,0.5);"></div>
          </div>`,
        }),
      }).addTo(map);
      m.on("dragend", () => {
        const pos = m.getLatLng();
        setDraftLat(pos.lat.toFixed(6));
        setDraftLng(pos.lng.toFixed(6));
      });
      draftMarkerRef.current = m;
    }
  }, [pinningTarget, draftLat, draftLng]);

  // Render clustered customer markers
  useEffect(() => {
    const map = mapRef.current;
    const layer = markersLayerRef.current;
    if (!map || !layer) return;
    layer.clearLayers();

    if (mappedCustomers.length === 0) return;

    // Auto-fit once when data first loads
    if (!didInitialFitRef.current) {
      const bounds = L.latLngBounds(
        mappedCustomers.map((c) => [c.latitude as number, c.longitude as number] as [number, number])
      );
      map.fitBounds(bounds, { padding: [50, 50], maxZoom: 15 });
      didInitialFitRef.current = true;
    }

    // Zoom-aware pixel grid clustering (skip clustering at zoom >= 16)
    const shouldCluster = zoomLevel < 16 && mappedCustomers.length > 1;
    if (!shouldCluster) {
      for (const c of mappedCustomers) {
        const marker = L.marker([c.latitude as number, c.longitude as number], {
          icon: createCustomerIcon(c, selected?.id === c.id),
        });
        marker.bindTooltip(`${c.full_name} (${c.username})`, { direction: "top", offset: [0, -8] });
        marker.on("click", () => {
          if (!pinningTarget) setSelected(c);
        });
        marker.addTo(layer);
      }
      return;
    }

    const cellPx = 52;
    const buckets = new Map<string, CustomerMapPoint[]>();
    for (const c of mappedCustomers) {
      const pt = map.project([c.latitude as number, c.longitude as number], zoomLevel);
      const key = `${Math.floor(pt.x / cellPx)}:${Math.floor(pt.y / cellPx)}`;
      const list = buckets.get(key);
      if (list) list.push(c);
      else buckets.set(key, [c]);
    }

    buckets.forEach((group) => {
      if (group.length === 1) {
        const c = group[0];
        const marker = L.marker([c.latitude as number, c.longitude as number], {
          icon: createCustomerIcon(c, selected?.id === c.id),
        });
        marker.bindTooltip(`${c.full_name} (${c.username})`, { direction: "top", offset: [0, -8] });
        marker.on("click", () => {
          if (!pinningTarget) setSelected(c);
        });
        marker.addTo(layer);
      } else {
        const avgLat = group.reduce((sum, x) => sum + (x.latitude as number), 0) / group.length;
        const avgLng = group.reduce((sum, x) => sum + (x.longitude as number), 0) / group.length;
        const hasExpired = group.some(
          (x) => x.current_status === "expired" || x.current_status === "suspended"
        );
        const clusterMarker = L.marker([avgLat, avgLng], {
          icon: createClusterIcon(group.length, hasExpired),
        });
        clusterMarker.bindTooltip(`${group.length} subscribers — click to zoom in`, { direction: "top" });
        clusterMarker.on("click", () => {
          const b = L.latLngBounds(
            group.map((x) => [x.latitude as number, x.longitude as number] as [number, number])
          );
          map.fitBounds(b, { padding: [60, 60], maxZoom: Math.min(18, zoomLevel + 3) });
        });
        clusterMarker.addTo(layer);
      }
    });
  }, [mappedCustomers, zoomLevel, selected, pinningTarget]);

  // Render optional Fiber Plant ODN overlay
  useEffect(() => {
    const layer = fiberLayerRef.current;
    if (!layer) return;
    layer.clearLayers();
    if (!showFiberOverlay) return;

    for (const n of fiberNodes) {
      const lat = Number(n.latitude);
      const lng = Number(n.longitude);
      if (Number.isNaN(lat) || Number.isNaN(lng)) continue;
      L.marker([lat, lng], { icon: createFiberIcon(n.node_type) })
        .bindTooltip(`[${n.node_type}] ${n.name} (${n.status})`, { direction: "top" })
        .addTo(layer);
    }
  }, [showFiberOverlay, fiberNodes]);

  const startPinning = (c: CustomerMapPoint) => {
    setPinningTarget(c);
    setSelected(c);
    setDraftLat(c.latitude !== null ? String(c.latitude) : "");
    setDraftLng(c.longitude !== null ? String(c.longitude) : "");
    setDraftAddress(c.address || "");
    setFeedback(`Click anywhere on the map to set GPS location for ${c.full_name}.`);
    setError(null);
    if (c.latitude !== null && c.longitude !== null) {
      mapRef.current?.flyTo([c.latitude, c.longitude], 16, { duration: 0.6 });
    }
  };

  const flyToCustomer = (c: CustomerMapPoint) => {
    setSelected(c);
    if (c.latitude !== null && c.longitude !== null) {
      mapRef.current?.flyTo([c.latitude, c.longitude], 16, { duration: 0.7 });
    } else {
      startPinning(c);
    }
  };

  const locateMe = () => {
    if (!navigator.geolocation) {
      setError("Browser geolocation is not available.");
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        mapRef.current?.flyTo([pos.coords.latitude, pos.coords.longitude], 15, { duration: 0.8 });
        if (pinningTarget) {
          setDraftLat(pos.coords.latitude.toFixed(6));
          setDraftLng(pos.coords.longitude.toFixed(6));
        }
      },
      () => setError("Could not read your GPS position — check browser location permissions.")
    );
  };

  const fitAllPins = () => {
    const map = mapRef.current;
    if (!map || mappedCustomers.length === 0) return;
    const bounds = L.latLngBounds(
      mappedCustomers.map((c) => [c.latitude as number, c.longitude as number] as [number, number])
    );
    map.fitBounds(bounds, { padding: [50, 50], maxZoom: 16 });
  };

  const searchPlace = async () => {
    if (!placeQuery.trim()) return;
    setGeocoding(true);
    setError(null);
    try {
      const res = await fetch(
        `https://nominatim.openstreetmap.org/search?format=json&limit=1&q=${encodeURIComponent(placeQuery.trim())}`
      );
      const rows = (await res.json()) as Array<{ lat: string; lon: string; display_name: string }>;
      if (rows.length === 0) {
        setError(`No map results found for "${placeQuery}".`);
      } else {
        const hit = rows[0];
        const latNum = Number(hit.lat);
        const lngNum = Number(hit.lon);
        mapRef.current?.flyTo([latNum, lngNum], 15, { duration: 0.8 });
        if (pinningTarget) {
          setDraftLat(latNum.toFixed(6));
          setDraftLng(lngNum.toFixed(6));
          if (!draftAddress.trim()) setDraftAddress(hit.display_name.slice(0, 180));
        }
      }
    } catch {
      setError("Address lookup failed (check internet connection).");
    } finally {
      setGeocoding(false);
    }
  };

  const exportGeoJson = async () => {
    const geo = await apiRequest<object>("/billing/customers/map/geojson");
    const blob = new Blob([JSON.stringify(geo, null, 2)], { type: "application/geo+json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "beesync-customers-locations.geojson";
    a.click();
    URL.revokeObjectURL(url);
  };

  const copyCoords = (c: CustomerMapPoint) => {
    if (c.latitude === null || c.longitude === null) return;
    navigator.clipboard.writeText(`${c.latitude.toFixed(6)}, ${c.longitude.toFixed(6)}`);
    setCopiedId(c.id);
    setTimeout(() => setCopiedId(null), 1800);
  };

  return (
    <div className="space-y-4">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold flex items-center gap-2">
            <MapPin className="w-6 h-6 text-blue-500" /> User&apos;s Location Map
          </h1>
          <p className="text-xs text-slate-500">
            Live subscriber GIS map &bull; Status-coded pins &bull; Click-to-pin GPS &bull; Fiber ODN overlay &bull; 1-click Google Maps directions
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            onClick={() => setShowFiberOverlay((v) => !v)}
            className={`inline-flex items-center gap-1.5 px-3 py-2 rounded-lg text-xs font-bold border transition ${
              showFiberOverlay
                ? "bg-indigo-600 text-white border-indigo-500"
                : "surface-card hover:border-indigo-500"
            }`}
          >
            <Radio className="w-3.5 h-3.5" /> Fiber ODN {showFiberOverlay ? "ON" : "OFF"}
          </button>
          <button
            onClick={() => void exportGeoJson()}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-bold"
          >
            <Download className="w-3.5 h-3.5" /> Export GeoJSON
          </button>
        </div>
      </div>

      {/* Clickable Status KPI Strip */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2.5 text-xs">
        {[
          { key: "all" as const, label: "All Users", value: mapData?.total ?? 0, dot: "bg-blue-500" },
          { key: "online" as const, label: "Online Now", value: mapData?.online ?? 0, dot: "bg-emerald-500" },
          { key: "active" as const, label: "Active Paid", value: mapData?.active ?? 0, dot: "bg-green-500" },
          { key: "grace" as const, label: "Grace Period", value: mapData?.grace ?? 0, dot: "bg-amber-500" },
          { key: "expired" as const, label: "Expired", value: mapData?.expired ?? 0, dot: "bg-red-500" },
          { key: "unmapped" as const, label: "Unmapped GPS", value: mapData?.unmapped ?? 0, dot: "bg-slate-400" },
        ].map((k) => (
          <button
            key={k.key}
            onClick={() => setStatusFilter(k.key)}
            className={`surface-card rounded-xl p-3 text-left transition ${
              statusFilter === k.key ? "ring-2 ring-blue-500" : "hover:border-blue-500/60"
            }`}
          >
            <div className="flex items-center justify-between text-[11px] text-slate-400 font-semibold">
              <span>{k.label}</span>
              <span className={`w-2.5 h-2.5 rounded-full ${k.dot}`} />
            </div>
            <div className="text-xl font-extrabold mt-1 font-mono">{k.value}</div>
          </button>
        ))}
      </div>

      {/* Toolbar: Search, Filters, Layer Switcher, Place Lookup */}
      <div className="surface-card rounded-xl p-3 flex flex-wrap items-center gap-2 text-xs">
        <div className="flex items-center gap-1.5 flex-1 min-w-[200px] surface-input rounded-lg px-2.5 py-1.5">
          <Search className="w-3.5 h-3.5 text-slate-400" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Filter subscribers by name, username, phone, address, IP..."
            className="bg-transparent flex-1 focus:outline-none"
          />
        </div>

        <select
          value={serviceType}
          onChange={(e) => setServiceType(e.target.value)}
          className="surface-input rounded-lg px-2.5 py-1.5"
        >
          <option value="">All Services</option>
          <option value="pppoe">PPPoE</option>
          <option value="hotspot">Hotspot</option>
          <option value="static">Static IP</option>
        </select>

        <select
          value={routerId}
          onChange={(e) => setRouterId(e.target.value)}
          className="surface-input rounded-lg px-2.5 py-1.5"
        >
          <option value="">All Routers</option>
          {routers.map((r) => (
            <option key={r.id} value={r.id}>
              {r.name}
            </option>
          ))}
        </select>

        <div className="inline-flex items-center rounded-lg border border-slate-500/20 overflow-hidden">
          <span className="px-2 text-slate-400">
            <Layers className="w-3.5 h-3.5" />
          </span>
          {(["auto", "street", "satellite"] as const).map((mode) => (
            <button
              key={mode}
              onClick={() => setBaseLayer(mode)}
              className={`px-2.5 py-1.5 font-bold capitalize transition ${
                baseLayer === mode ? "bg-blue-600 text-white" : "hover:bg-slate-500/10"
              }`}
            >
              {mode}
            </button>
          ))}
        </div>

        <button
          onClick={fitAllPins}
          className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg surface-input hover:border-blue-500 font-bold"
          title="Fit all mapped pins"
        >
          <Compass className="w-3.5 h-3.5 text-blue-500" /> Fit Pins
        </button>
        <button
          onClick={locateMe}
          className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg surface-input hover:border-blue-500 font-bold"
          title="Jump to my current GPS location"
        >
          <Crosshair className="w-3.5 h-3.5 text-emerald-500" /> My GPS
        </button>
      </div>

      {/* Banners */}
      {feedback && (
        <div className="rounded-xl bg-blue-500/15 border border-blue-500/30 px-3.5 py-2 text-xs text-blue-300 flex items-center justify-between">
          <span>{feedback}</span>
          <button onClick={() => setFeedback(null)} className="p-0.5 hover:text-white">
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      )}
      {error && (
        <div className="rounded-xl bg-red-500/15 border border-red-500/30 px-3.5 py-2 text-xs text-red-400 flex items-center justify-between">
          <span>{error}</span>
          <button onClick={() => setError(null)} className="p-0.5">
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      )}

      {/* Main Split Grid: Leaflet Map + Subscriber Inspector / Unmapped Queue */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        {/* Map Column */}
        <div className="lg:col-span-8 space-y-3">
          <div className="surface-card rounded-xl overflow-hidden relative">
            {/* Place / Estate Geocoder Overlay */}
            <form
              onSubmit={(e) => {
                e.preventDefault();
                void searchPlace();
              }}
              className="p-2.5 border-b border-slate-500/15 flex items-center gap-2 text-xs"
            >
              <Navigation className="w-3.5 h-3.5 text-blue-500 shrink-0" />
              <input
                value={placeQuery}
                onChange={(e) => setPlaceQuery(e.target.value)}
                placeholder="Fly to estate, road, or town (e.g. Kilimani Nairobi, Roysambu, Westlands)..."
                className="bg-transparent flex-1 focus:outline-none"
              />
              <button
                type="submit"
                disabled={geocoding}
                className="px-3 py-1 rounded-md bg-blue-600 text-white font-bold"
              >
                {geocoding ? "Searching..." : "Go"}
              </button>
            </form>

            {/* Interactive Map Container */}
            <div
              ref={mapElRef}
              className={`w-full h-[540px] ${pinningTarget ? "cursor-crosshair" : ""}`}
            />

            {/* Legend */}
            <div className="p-2.5 border-t border-slate-500/15 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-400">
              <div className="flex flex-wrap items-center gap-3">
                <span className="inline-flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-emerald-500" /> Online / Active</span>
                <span className="inline-flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-amber-500" /> Grace Period</span>
                <span className="inline-flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-red-500" /> Expired</span>
                <span className="inline-flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-blue-500" /> New</span>
                {showFiberOverlay && (
                  <span className="inline-flex items-center gap-1"><span className="w-2.5 h-2.5 rotate-45 bg-indigo-500 inline-block" /> Fiber Node ({fiberNodes.length})</span>
                )}
              </div>
              <span className="font-mono">
                Showing {mappedCustomers.length} mapped / {customers.length} filtered
              </span>
            </div>
          </div>
        </div>

        {/* Right Side Panel: Pin Editor, Selected Customer Card, & Subscriber List */}
        <div className="lg:col-span-4 space-y-3">
          {/* Active Pinning Editor */}
          {pinningTarget && (
            <div className="surface-card rounded-xl p-4 border-blue-500/50 ring-1 ring-blue-500/40 space-y-2.5 text-xs">
              <div className="flex items-center justify-between">
                <div className="font-extrabold text-blue-400 flex items-center gap-1.5">
                  <Sparkles className="w-4 h-4" /> Pinning: {pinningTarget.full_name}
                </div>
                <button
                  onClick={() => setPinningTarget(null)}
                  className="p-1 rounded hover:bg-slate-500/15"
                >
                  <X className="w-3.5 h-3.5" />
                </button>
              </div>
              <p className="text-[11px] text-slate-400">
                Click anywhere on the map (or drag the blue pin) to capture exact GPS coordinates.
              </p>
              <div className="grid grid-cols-2 gap-2">
                <input
                  value={draftLat}
                  onChange={(e) => setDraftLat(e.target.value)}
                  placeholder="Latitude"
                  className="surface-input rounded-lg px-2.5 py-1.5 font-mono"
                />
                <input
                  value={draftLng}
                  onChange={(e) => setDraftLng(e.target.value)}
                  placeholder="Longitude"
                  className="surface-input rounded-lg px-2.5 py-1.5 font-mono"
                />
              </div>
              <input
                value={draftAddress}
                onChange={(e) => setDraftAddress(e.target.value)}
                placeholder="Estate / Building / House # (optional)"
                className="w-full surface-input rounded-lg px-2.5 py-1.5"
              />
              <div className="flex justify-end gap-2 pt-1">
                <button
                  onClick={() => setPinningTarget(null)}
                  className="px-3 py-1.5 rounded-lg bg-slate-500/15 font-bold"
                >
                  Cancel
                </button>
                <button
                  onClick={() => saveLocation.mutate()}
                  disabled={saveLocation.isPending}
                  className="px-3 py-1.5 rounded-lg bg-blue-600 text-white font-bold"
                >
                  {saveLocation.isPending ? "Saving..." : "Save Location"}
                </button>
              </div>
            </div>
          )}

          {/* Selected Customer Detail Card */}
          {selected && !pinningTarget && (
            <div className="surface-card rounded-xl p-4 space-y-3 text-xs">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="text-sm font-extrabold">{selected.full_name}</div>
                  <div className="text-[11px] text-slate-400 font-mono">
                    @{selected.username} &bull; {selected.phone || "No phone"}
                  </div>
                </div>
                <span
                  className="px-2 py-0.5 rounded-full text-[10px] font-bold uppercase text-white"
                  style={{ backgroundColor: getPinStyle(selected).color }}
                >
                  {getPinStyle(selected).label}
                </span>
              </div>

              <div className="grid grid-cols-2 gap-2 text-[11px] bg-slate-500/5 rounded-lg p-2.5">
                <div>
                  <div className="text-slate-400">Plan</div>
                  <div className="font-bold">{selected.current_plan_name || "No plan"}</div>
                </div>
                <div>
                  <div className="text-slate-400">Wallet</div>
                  <div className="font-bold font-mono text-emerald-500">
                    {currency} {selected.balance}
                  </div>
                </div>
                <div>
                  <div className="text-slate-400">Router / Service</div>
                  <div className="font-bold uppercase">
                    {selected.service_type} {selected.router_name ? `(${selected.router_name})` : ""}
                  </div>
                </div>
                <div>
                  <div className="text-slate-400">IP / MAC</div>
                  <div className="font-mono truncate">{selected.ip_address || selected.mac_address || "—"}</div>
                </div>
              </div>

              <div className="text-[11px]">
                <span className="text-slate-400">Address: </span>
                <span>{selected.address || "Not recorded"}</span>
                {selected.latitude !== null && selected.longitude !== null && (
                  <div className="font-mono text-slate-400 mt-0.5">
                    GPS: {selected.latitude.toFixed(6)}, {selected.longitude.toFixed(6)}
                  </div>
                )}
              </div>

              <div className="flex flex-wrap gap-1.5 pt-1">
                {selected.latitude !== null && selected.longitude !== null && (
                  <>
                    <a
                      href={`https://www.google.com/maps/dir/?api=1&destination=${selected.latitude},${selected.longitude}`}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-emerald-600 text-white font-bold"
                    >
                      <ExternalLink className="w-3 h-3" /> Directions
                    </a>
                    <button
                      onClick={() => copyCoords(selected)}
                      className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-slate-500/15 font-bold"
                    >
                      {copiedId === selected.id ? (
                        <><Check className="w-3 h-3 text-emerald-500" /> Copied</>
                      ) : (
                        <><Copy className="w-3 h-3" /> Copy GPS</>
                      )}
                    </button>
                  </>
                )}
                <button
                  onClick={() => startPinning(selected)}
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-blue-600 text-white font-bold"
                >
                  <MapPin className="w-3 h-3" /> {selected.latitude !== null ? "Move Pin" : "Set Pin"}
                </button>
                <Link
                  to="/activation/recharge"
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg surface-input font-bold"
                >
                  Activate
                </Link>
                <Link
                  to="/tickets"
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg surface-input font-bold"
                >
                  Ticket
                </Link>
              </div>
            </div>
          )}

          {/* Subscriber Directory & Unmapped Queue */}
          <div className="surface-card rounded-xl overflow-hidden flex flex-col max-h-[420px]">
            <div className="px-3.5 py-2.5 border-b border-slate-500/15 flex items-center justify-between text-xs font-extrabold">
              <span className="flex items-center gap-1.5">
                <Users className="w-4 h-4 text-blue-500" />
                {statusFilter === "unmapped" ? "Unmapped Subscribers" : "Subscribers"} ({customers.length})
              </span>
              {statusFilter !== "unmapped" && (mapData?.unmapped ?? 0) > 0 && (
                <button
                  onClick={() => setStatusFilter("unmapped")}
                  className="text-[11px] text-amber-400 hover:underline"
                >
                  Pin {mapData?.unmapped} unmapped
                </button>
              )}
            </div>

            <div className="divide-y divide-slate-500/15 overflow-y-auto text-xs">
              {isLoading ? (
                <div className="p-6 text-center text-slate-400">Loading subscriber locations...</div>
              ) : customers.length === 0 ? (
                <div className="p-6 text-center text-slate-400 space-y-2">
                  <p>No customers match this filter yet.</p>
                  <Link
                    to="/customers/add"
                    className="inline-block px-3 py-1.5 rounded-lg bg-blue-600 text-white font-bold"
                  >
                    + Add Customer
                  </Link>
                </div>
              ) : (
                customers.map((c) => {
                  const hasPin = c.latitude !== null && c.longitude !== null;
                  const pinStyle = getPinStyle(c);
                  return (
                    <div
                      key={c.id}
                      onClick={() => flyToCustomer(c)}
                      className={`px-3.5 py-2.5 cursor-pointer flex items-center justify-between gap-2 transition hover:bg-blue-500/10 ${
                        selected?.id === c.id ? "bg-blue-500/15" : ""
                      }`}
                    >
                      <div className="min-w-0">
                        <div className="font-bold flex items-center gap-1.5 truncate">
                          <span
                            className="w-2 h-2 rounded-full shrink-0"
                            style={{ backgroundColor: hasPin ? pinStyle.color : "#94a3b8" }}
                          />
                          <span className="truncate">{c.full_name}</span>
                        </div>
                        <div className="text-[11px] text-slate-400 truncate">
                          @{c.username} {c.address ? `• ${c.address}` : ""}
                        </div>
                      </div>
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          startPinning(c);
                        }}
                        className={`shrink-0 px-2 py-1 rounded text-[10px] font-bold ${
                          hasPin
                            ? "bg-slate-500/15 text-slate-300 hover:bg-blue-600 hover:text-white"
                            : "bg-amber-500/20 text-amber-400 hover:bg-amber-500 hover:text-white"
                        }`}
                      >
                        {hasPin ? "Edit" : "Pin GPS"}
                      </button>
                    </div>
                  );
                })
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

export default CustomersMapPage;

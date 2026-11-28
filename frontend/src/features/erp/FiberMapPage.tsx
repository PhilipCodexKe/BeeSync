import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { Download, Layers, Map, Plus, Users } from "lucide-react";
import { apiRequest } from "@/api/client";
import type { CustomerMapSummary, FiberNodeRow } from "@/api/types";
import { useTheme } from "@/contexts/ThemeContext";

const NODE_COLORS: Record<string, string> = {
  POP: "#a855f7",
  OLT: "#ec4899",
  Closure: "#06b6d4",
  Splitter: "#14b8a6",
  ODB: "#3b82f6",
  Drop: "#22c55e",
};

export function FiberMapPage() {
  const qc = useQueryClient();
  const { theme } = useTheme();
  const [name, setName] = useState("");
  const [nodeType, setNodeType] = useState("ODB");
  const [status, setStatus] = useState("active");
  const [lat, setLat] = useState("-1.292066");
  const [lng, setLng] = useState("36.821945");
  const [layerMode, setLayerMode] = useState<"satellite" | "street">("satellite");
  const [showCustomers, setShowCustomers] = useState(false);

  const mapElRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const tileRef = useRef<L.TileLayer | null>(null);
  const nodesLayerRef = useRef<L.LayerGroup | null>(null);
  const custLayerRef = useRef<L.LayerGroup | null>(null);

  const { data: nodes = [] } = useQuery<FiberNodeRow[]>({
    queryKey: ["erp-fiber"],
    queryFn: () => apiRequest<FiberNodeRow[]>("/erp/fiber/nodes"),
  });

  const { data: custMap } = useQuery<CustomerMapSummary>({
    queryKey: ["customers-map-fiber-overlay"],
    queryFn: () => apiRequest<CustomerMapSummary>("/billing/customers/map"),
    enabled: showCustomers,
  });

  const addNode = useMutation({
    mutationFn: () =>
      apiRequest("/erp/fiber/nodes", {
        method: "POST",
        body: JSON.stringify({ name, node_type: nodeType, status, latitude: lat, longitude: lng }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["erp-fiber"] });
      setName("");
    },
  });

  useEffect(() => {
    if (!mapElRef.current || mapRef.current) return;
    const map = L.map(mapElRef.current, { center: [-1.292066, 36.821945], zoom: 13 });
    nodesLayerRef.current = L.layerGroup().addTo(map);
    custLayerRef.current = L.layerGroup().addTo(map);
    map.on("click", (ev: L.LeafletMouseEvent) => {
      setLat(ev.latlng.lat.toFixed(6));
      setLng(ev.latlng.lng.toFixed(6));
    });
    mapRef.current = map;
    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    if (tileRef.current) map.removeLayer(tileRef.current);
    const container = map.getContainer();
    const isSat = layerMode === "satellite";
    const url = isSat
      ? "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
      : "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
    if (!isSat && theme === "dark") container.classList.add("beesync-map-dark");
    else container.classList.remove("beesync-map-dark");
    tileRef.current = L.tileLayer(url, {
      maxZoom: 19,
      attribution: isSat ? "Tiles &copy; Esri" : "&copy; OpenStreetMap contributors",
    }).addTo(map);
  }, [layerMode, theme]);

  useEffect(() => {
    const layer = nodesLayerRef.current;
    const map = mapRef.current;
    if (!layer || !map) return;
    layer.clearLayers();
    const pts: [number, number][] = [];
    for (const n of nodes) {
      const la = Number(n.latitude);
      const ln = Number(n.longitude);
      if (Number.isNaN(la) || Number.isNaN(ln)) continue;
      pts.push([la, ln]);
      const bg = NODE_COLORS[n.node_type] || "#3b82f6";
      L.marker([la, ln], {
        icon: L.divIcon({
          className: "",
          iconSize: [24, 24],
          iconAnchor: [12, 12],
          html: `<div style="width:16px;height:16px;margin:4px;transform:rotate(45deg);background:${bg};border:2px solid #fff;border-radius:3px;box-shadow:0 2px 6px rgba(0,0,0,0.5);"></div>`,
        }),
      })
        .bindPopup(`<strong>${n.name}</strong><br/>${n.node_type} &bull; ${n.status.toUpperCase()}<br/><span style="font-family:monospace;font-size:11px">${la.toFixed(6)}, ${ln.toFixed(6)}</span>`)
        .addTo(layer);
    }
    if (pts.length > 0) {
      map.fitBounds(L.latLngBounds(pts), { padding: [50, 50], maxZoom: 15 });
    }
  }, [nodes]);

  useEffect(() => {
    const layer = custLayerRef.current;
    if (!layer) return;
    layer.clearLayers();
    if (!showCustomers || !custMap) return;
    for (const c of custMap.customers) {
      if (c.latitude === null || c.longitude === null) continue;
      L.circleMarker([c.latitude, c.longitude], {
        radius: 6,
        color: "#ffffff",
        weight: 2,
        fillColor: c.is_online ? "#10b981" : "#3b82f6",
        fillOpacity: 0.9,
      })
        .bindTooltip(`${c.full_name} (@${c.username})`, { direction: "top" })
        .addTo(layer);
    }
  }, [showCustomers, custMap]);

  const exportGeoJson = async () => {
    const geo = await apiRequest<object>("/erp/fiber/geojson");
    const blob = new Blob([JSON.stringify(geo, null, 2)], { type: "application/geo+json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "beesync-fiber-plant.geojson";
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold flex items-center gap-2">
            <Map className="w-6 h-6 text-blue-500" /> Fiber Plant GIS (ODN)
          </h1>
          <p className="text-xs text-slate-500">
            Click anywhere on the satellite map to prefill coordinates &bull; Manage POP, OLT, Closure, Splitter, ODB &amp; Drop nodes.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            onClick={() => setLayerMode((m) => (m === "satellite" ? "street" : "satellite"))}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg surface-card text-xs font-bold"
          >
            <Layers className="w-3.5 h-3.5 text-blue-500" /> {layerMode === "satellite" ? "Satellite" : "Street"}
          </button>
          <button
            onClick={() => setShowCustomers((v) => !v)}
            className={`inline-flex items-center gap-1.5 px-3 py-2 rounded-lg text-xs font-bold ${
              showCustomers ? "bg-blue-600 text-white" : "surface-card"
            }`}
          >
            <Users className="w-3.5 h-3.5" /> Show Customers
          </button>
          <button onClick={() => void exportGeoJson()} className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-emerald-600 text-white text-xs font-bold">
            <Download className="w-4 h-4" /> Export GeoJSON ({nodes.length})
          </button>
        </div>
      </div>

      {/* Live Satellite / Street Leaflet Map */}
      <div className="surface-card rounded-xl overflow-hidden">
        <div ref={mapElRef} className="w-full h-[400px] cursor-crosshair" />
      </div>

      <form onSubmit={(e) => { e.preventDefault(); addNode.mutate(); }} className="surface-card rounded-xl p-4 grid grid-cols-1 sm:grid-cols-7 gap-2.5 text-xs">
        <input required value={name} onChange={(e) => setName(e.target.value)} placeholder="Node Name (e.g. ODB-Block-A)" className="sm:col-span-2 surface-input rounded-lg px-3 py-2" />
        <select value={nodeType} onChange={(e) => setNodeType(e.target.value)} className="surface-input rounded-lg px-3 py-2">
          {["POP", "OLT", "Closure", "Splitter", "ODB", "Drop"].map((t) => <option key={t} value={t}>{t}</option>)}
        </select>
        <select value={status} onChange={(e) => setStatus(e.target.value)} className="surface-input rounded-lg px-3 py-2">
          {["active", "planned", "maintenance", "fault"].map((s) => <option key={s} value={s}>{s}</option>)}
        </select>
        <input required value={lat} onChange={(e) => setLat(e.target.value)} placeholder="Latitude" className="surface-input rounded-lg px-3 py-2 font-mono" />
        <input required value={lng} onChange={(e) => setLng(e.target.value)} placeholder="Longitude" className="surface-input rounded-lg px-3 py-2 font-mono" />
        <button type="submit" className="inline-flex items-center justify-center gap-1 px-4 py-2 rounded-lg bg-blue-600 text-white font-bold">
          <Plus className="w-4 h-4" /> Add Node
        </button>
      </form>

      <div className="surface-card rounded-xl overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-blue-600 text-white uppercase">
            <tr>
              <th className="px-4 py-3">Node</th>
              <th className="px-4 py-3">Type</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3">Coordinates (Lat, Lng)</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-500/15">
            {nodes.map((n) => (
              <tr
                key={n.id}
                onClick={() => mapRef.current?.flyTo([Number(n.latitude), Number(n.longitude)], 16, { duration: 0.6 })}
                className="cursor-pointer hover:bg-blue-500/10"
              >
                <td className="px-4 py-2.5 font-bold">{n.name}</td>
                <td className="px-4 py-2.5 font-bold text-blue-500">{n.node_type}</td>
                <td className="px-4 py-2.5 uppercase">{n.status}</td>
                <td className="px-4 py-2.5 font-mono">{n.latitude}, {n.longitude}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export default FiberMapPage;

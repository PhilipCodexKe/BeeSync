import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  Download,
  Eye,
  GitBranch,
  Image as ImageIcon,
  Maximize2,
  Pencil,
  Plus,
  Power,
  RefreshCw,
  Search,
  Sparkles,
  Trash2,
  X,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { ApiError, apiRequest } from "@/api/client";
import type {
  TopologyNodeItem,
  TopologyNodeType,
  TopologyTreeResponse,
} from "@/api/types";
import { useTheme } from "@/contexts/ThemeContext";
import { HardwareSymbolDefs, TEMPLATE_NODES } from "./topologyTemplate";
import {
  computeFamilyTreeLayout,
  getDescendantIds,
  NODE_RADIUS,
} from "./treeLayout";

const NODE_TYPE_META: Record<
  TopologyNodeType,
  { label: string; short: string; fill: string; stroke: string }
> = {
  isp: { label: "ISP Uplink", short: "ISP", fill: "#6366f1", stroke: "#4f46e5" },
  mikrotik: { label: "MikroTik", short: "MT", fill: "#2563eb", stroke: "#1d4ed8" },
  router: { label: "Sub-Router", short: "RTR", fill: "#0ea5e9", stroke: "#0284c7" },
  switch: { label: "Switch", short: "SW", fill: "#14b8a6", stroke: "#0d9488" },
  ap: { label: "Access Point", short: "AP", fill: "#8b5cf6", stroke: "#7c3aed" },
  olt: { label: "OLT / Fiber", short: "OLT", fill: "#ec4899", stroke: "#db2777" },
};

function statusRingColor(status: string): string {
  if (status === "online") return "#10b981";
  if (status === "offline") return "#ef4444";
  return "#f59e0b";
}

function truncateLabel(text: string, max = 18): string {
  return text.length > max ? `${text.slice(0, max - 1)}…` : text;
}

export function RouterTopologyPage() {
  const qc = useQueryClient();
  const { theme } = useTheme();
  const isDark = theme === "dark";

  // Canvas pan & zoom
  const viewportRef = useRef<HTMLDivElement | null>(null);
  const svgExportRef = useRef<SVGSVGElement | null>(null);
  const [pan, setPan] = useState({ x: 40, y: 20 });
  const [zoom, setZoom] = useState(1);
  const dragRef = useRef<{ active: boolean; startX: number; startY: number; panX: number; panY: number }>({
    active: false,
    startX: 0,
    startY: 0,
    panX: 0,
    panY: 0,
  });
  const didInitialFitRef = useRef(false);

  // Template Preview Mode (pure frontend — lets users see how a live router tree looks)
  const [showTemplate, setShowTemplate] = useState(false);
  const [templateOverrides, setTemplateOverrides] = useState<Record<string, "online" | "offline">>({});

  // Interactive UI state
  const [search, setSearch] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [collapsedIds, setCollapsedIds] = useState<Set<string>>(() => new Set());
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Add / Edit modal
  const [modalOpen, setModalOpen] = useState(false);
  const [editingNode, setEditingNode] = useState<TopologyNodeItem | null>(null);
  const [sourceMode, setSourceMode] = useState<"custom" | "mikrotik">("custom");
  const [formParentId, setFormParentId] = useState<string>("");
  const [formRouterId, setFormRouterId] = useState<string>("");
  const [formName, setFormName] = useState("");
  const [formType, setFormType] = useState<TopologyNodeType>("router");
  const [formIp, setFormIp] = useState("");
  const [formLinkLabel, setFormLinkLabel] = useState("");
  const [formStatus, setFormStatus] = useState<"online" | "offline">("online");
  const [formNotes, setFormNotes] = useState("");

  // Query live topology tree
  const { data: topo, isLoading } = useQuery<TopologyTreeResponse>({
    queryKey: ["network-topology"],
    queryFn: () => apiRequest<TopologyTreeResponse>("/network/topology"),
  });

  const liveNodes = topo?.nodes ?? [];
  const unplacedRouters = topo?.unplaced_routers ?? [];

  const templateNodes = useMemo(
    () =>
      TEMPLATE_NODES.map((n) =>
        templateOverrides[n.id] ? { ...n, status: templateOverrides[n.id] } : n
      ),
    [templateOverrides]
  );

  const activeNodes = showTemplate ? templateNodes : liveNodes;

  const layout = useMemo(
    () => computeFamilyTreeLayout(activeNodes, collapsedIds),
    [activeNodes, collapsedIds]
  );

  const selectedNode = useMemo(
    () => activeNodes.find((n) => n.id === selectedId) ?? null,
    [activeNodes, selectedId]
  );

  const searchLower = search.trim().toLowerCase();
  const matchedIds = useMemo(() => {
    if (!searchLower) return new Set<string>();
    return new Set(
      activeNodes
        .filter(
          (n) =>
            n.name.toLowerCase().includes(searchLower) ||
            n.ip_address.toLowerCase().includes(searchLower) ||
            n.link_label.toLowerCase().includes(searchLower)
        )
        .map((n) => n.id)
    );
  }, [activeNodes, searchLower]);

  // Stats strip
  const stats = useMemo(() => {
    let online = 0;
    let offline = 0;
    for (const n of activeNodes) {
      if (n.status === "online") online++;
      else if (n.status === "offline") offline++;
    }
    return { total: activeNodes.length, online, offline };
  }, [activeNodes]);

  const fitView = useCallback(() => {
    const el = viewportRef.current;
    if (!el || layout.nodes.length === 0) return;
    const vw = el.clientWidth;
    const vh = el.clientHeight;
    const pad = 36;
    const scaleX = (vw - pad * 2) / layout.width;
    const scaleY = (vh - pad * 2) / layout.height;
    const nextZoom = Math.max(0.35, Math.min(1.12, Math.min(scaleX, scaleY)));
    const centeredX = (vw - layout.width * nextZoom) / 2 - layout.minX * nextZoom;
    const centeredY = Math.max(20, (vh - layout.height * nextZoom) / 2 - layout.minY * nextZoom);
    setZoom(nextZoom);
    setPan({ x: centeredX, y: centeredY });
  }, [layout]);

  // Fit on initial load and whenever toggling between Live & Template
  useEffect(() => {
    if (layout.nodes.length > 0 && (!didInitialFitRef.current || showTemplate)) {
      didInitialFitRef.current = true;
      fitView();
    }
  }, [layout.nodes.length, showTemplate, fitView]);

  const toggleTemplateMode = () => {
    setShowTemplate((prev) => {
      const next = !prev;
      setSelectedId(null);
      setCollapsedIds(new Set());
      didInitialFitRef.current = false;
      return next;
    });
  };

  const centerOnNode = useCallback(
    (nodeId: string) => {
      const el = viewportRef.current;
      const target = layout.nodes.find((ln) => ln.node.id === nodeId);
      if (!el || !target) return;
      const nextZoom = Math.max(zoom, 0.95);
      setZoom(nextZoom);
      setPan({
        x: el.clientWidth / 2 - target.x * nextZoom,
        y: el.clientHeight / 2 - target.y * nextZoom,
      });
      setSelectedId(nodeId);
    },
    [layout.nodes, zoom]
  );

  // Mutations
  const syncMikrotiks = useMutation({
    mutationFn: () =>
      apiRequest<TopologyTreeResponse>("/network/topology/sync-mikrotiks", { method: "POST" }),
    onSuccess: (res) => {
      qc.setQueryData(["network-topology"], res);
      setShowTemplate(false);
      setNotice("Placed all unmapped MikroTik routers onto the tree.");
      setError(null);
    },
    onError: (err) => setError(err instanceof ApiError ? err.message : "Failed to sync MikroTiks."),
  });

  const saveNode = useMutation({
    mutationFn: async () => {
      if (editingNode) {
        return apiRequest<TopologyNodeItem>(`/network/topology/nodes/${editingNode.id}`, {
          method: "PATCH",
          body: JSON.stringify({
            parent_id: formParentId || null,
            name: editingNode.is_mikrotik_linked ? undefined : formName,
            node_type: editingNode.is_mikrotik_linked ? undefined : formType,
            ip_address: editingNode.is_mikrotik_linked ? undefined : formIp,
            link_label: formLinkLabel,
            status: editingNode.is_mikrotik_linked ? undefined : formStatus,
            notes: formNotes,
          }),
        });
      }
      if (sourceMode === "mikrotik") {
        return apiRequest<TopologyNodeItem>("/network/topology/nodes", {
          method: "POST",
          body: JSON.stringify({
            parent_id: formParentId || null,
            router_id: formRouterId,
            link_label: formLinkLabel,
            notes: formNotes,
          }),
        });
      }
      return apiRequest<TopologyNodeItem>("/network/topology/nodes", {
        method: "POST",
        body: JSON.stringify({
          parent_id: formParentId || null,
          name: formName,
          node_type: formType,
          ip_address: formIp,
          link_label: formLinkLabel,
          status: formStatus,
          notes: formNotes,
        }),
      });
    },
    onSuccess: (saved) => {
      qc.invalidateQueries({ queryKey: ["network-topology"] });
      setShowTemplate(false);
      setModalOpen(false);
      setSelectedId(saved.id);
      didInitialFitRef.current = false;
      setNotice(editingNode ? `Updated '${saved.name}'.` : `Added '${saved.name}' to router tree.`);
      setError(null);
    },
    onError: (err) => setError(err instanceof ApiError ? err.message : "Failed to save node."),
  });

  const toggleStatus = useMutation({
    mutationFn: (node: TopologyNodeItem) =>
      apiRequest<TopologyNodeItem>(`/network/topology/nodes/${node.id}`, {
        method: "PATCH",
        body: JSON.stringify({ status: node.status === "online" ? "offline" : "online" }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["network-topology"] });
    },
    onError: (err) => setError(err instanceof ApiError ? err.message : "Failed to update status."),
  });

  const deleteNode = useMutation({
    mutationFn: (id: string) =>
      apiRequest<{ detail: string }>(`/network/topology/nodes/${id}`, { method: "DELETE" }),
    onSuccess: (res) => {
      qc.invalidateQueries({ queryKey: ["network-topology"] });
      setSelectedId(null);
      setNotice(res.detail);
      setError(null);
    },
    onError: (err) => setError(err instanceof ApiError ? err.message : "Failed to remove node."),
  });

  const pollMikrotik = useMutation({
    mutationFn: (routerId: string) =>
      apiRequest<{ detail: string }>(`/network/routers/${routerId}/poll-health`, { method: "POST" }),
    onSuccess: (res) => {
      setNotice(res.detail);
      setTimeout(() => qc.invalidateQueries({ queryKey: ["network-topology"] }), 900);
    },
    onError: (err) => setError(err instanceof ApiError ? err.message : "Health poll failed."),
  });

  // Modal helpers
  const openAddModal = (parentId: string | null) => {
    setShowTemplate(false);
    setEditingNode(null);
    setSourceMode("custom");
    setFormParentId(parentId ?? "");
    setFormRouterId(unplacedRouters[0]?.id ?? "");
    setFormName("");
    setFormType(parentId ? "router" : "mikrotik");
    setFormIp("");
    setFormLinkLabel("");
    setFormStatus("online");
    setFormNotes("");
    setError(null);
    setModalOpen(true);
  };

  const openEditModal = (node: TopologyNodeItem) => {
    setEditingNode(node);
    setSourceMode(node.is_mikrotik_linked ? "mikrotik" : "custom");
    setFormParentId(node.parent_id ?? "");
    setFormRouterId(node.router_id ?? "");
    setFormName(node.name);
    setFormType(node.node_type);
    setFormIp(node.ip_address);
    setFormLinkLabel(node.link_label);
    setFormStatus(node.status === "offline" ? "offline" : "online");
    setFormNotes(node.notes);
    setError(null);
    setModalOpen(true);
  };

  const toggleCollapse = (id: string) => {
    setCollapsedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  // Eligible parent choices (exclude self & descendants when editing)
  const validParents = useMemo(() => {
    if (!editingNode) return liveNodes;
    const blocked = getDescendantIds(editingNode.id, liveNodes);
    blocked.add(editingNode.id);
    return liveNodes.filter((n) => !blocked.has(n.id));
  }, [editingNode, liveNodes]);

  // Pointer pan handlers — explicitly ignore buttons, inputs, SVG nodes, and canvas UI overlays!
  const handlePointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    const target = e.target as HTMLElement;
    if (
      target.closest(
        "button, a, input, select, textarea, [data-node-interactive='true'], [data-canvas-ui='true']"
      )
    ) {
      return;
    }
    dragRef.current = {
      active: true,
      startX: e.clientX,
      startY: e.clientY,
      panX: pan.x,
      panY: pan.y,
    };
    e.currentTarget.setPointerCapture(e.pointerId);
  };

  const handlePointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    if (!dragRef.current.active) return;
    setPan({
      x: dragRef.current.panX + (e.clientX - dragRef.current.startX),
      y: dragRef.current.panY + (e.clientY - dragRef.current.startY),
    });
  };

  const handlePointerUp = (e: React.PointerEvent<HTMLDivElement>) => {
    if (!dragRef.current.active) return;
    dragRef.current.active = false;
    try {
      e.currentTarget.releasePointerCapture(e.pointerId);
    } catch {
      // ignore if already released
    }
  };

  const handleWheel = (e: React.WheelEvent<HTMLDivElement>) => {
    e.preventDefault();
    const factor = e.deltaY < 0 ? 1.1 : 0.9;
    setZoom((z) => Math.max(0.3, Math.min(2.2, Number((z * factor).toFixed(3)))));
  };

  // Clean 1-click SVG & PNG exports (zero dependencies!)
  const buildCleanSvgString = () => {
    const svg = svgExportRef.current;
    if (!svg) return null;
    const clone = svg.cloneNode(true) as SVGSVGElement;
    clone.querySelectorAll("[data-export-hide='true']").forEach((el) => el.remove());
    const bgColor = isDark ? "#0f172a" : "#f8fafc";
    const bgRect = document.createElementNS("http://www.w3.org/2000/svg", "rect");
    bgRect.setAttribute("x", String(layout.minX));
    bgRect.setAttribute("y", String(layout.minY));
    bgRect.setAttribute("width", String(layout.width));
    bgRect.setAttribute("height", String(layout.height));
    bgRect.setAttribute("fill", bgColor);
    const defsEl = clone.querySelector("defs");
    if (defsEl && defsEl.nextSibling) {
      clone.insertBefore(bgRect, defsEl.nextSibling);
    } else {
      clone.insertBefore(bgRect, clone.firstChild);
    }
    clone.setAttribute("xmlns", "http://www.w3.org/2000/svg");
    clone.setAttribute("width", String(Math.ceil(layout.width)));
    clone.setAttribute("height", String(Math.ceil(layout.height)));
    clone.setAttribute("viewBox", `${layout.minX} ${layout.minY} ${layout.width} ${layout.height}`);
    return new XMLSerializer().serializeToString(clone);
  };

  const exportSvg = () => {
    const markup = buildCleanSvgString();
    if (!markup) return;
    const blob = new Blob([markup], { type: "image/svg+xml;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = showTemplate ? "beesync-router-tree-template.svg" : "beesync-router-tree.svg";
    a.click();
    URL.revokeObjectURL(url);
  };

  const exportPng = () => {
    const markup = buildCleanSvgString();
    if (!markup) return;
    const scale = 2; // crisp 2x HiDPI PNG
    const img = new window.Image();
    const blob = new Blob([markup], { type: "image/svg+xml;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    img.onload = () => {
      const canvas = document.createElement("canvas");
      canvas.width = Math.ceil(layout.width * scale);
      canvas.height = Math.ceil(layout.height * scale);
      const ctx = canvas.getContext("2d");
      if (ctx) {
        ctx.scale(scale, scale);
        ctx.drawImage(img, 0, 0);
        const pngUrl = canvas.toDataURL("image/png");
        const a = document.createElement("a");
        a.href = pngUrl;
        a.download = showTemplate ? "beesync-router-tree-template.png" : "beesync-router-tree.png";
        a.click();
      }
      URL.revokeObjectURL(url);
    };
    img.src = url;
  };

  // Theme colors inside SVG
  const edgeStroke = isDark ? "#475569" : "#94a3b8";
  const textPrimary = isDark ? "#f1f5f9" : "#0f172a";
  const textMuted = isDark ? "#94a3b8" : "#64748b";
  const surfaceFill = isDark ? "#0f172a" : "#ffffff";

  return (
    <div className="space-y-3">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold flex items-center gap-2">
            <GitBranch className="w-6 h-6 text-blue-500" /> Router Topology Tree
          </h1>
          <p className="text-xs text-slate-500">
            Family-tree network map &bull; MikroTik core &amp; downstream routers &bull; Click any router to inspect, toggle, or add children
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={toggleTemplateMode}
            className={`inline-flex items-center gap-1.5 px-3 py-2 rounded-lg text-xs font-bold border transition ${
              showTemplate
                ? "bg-indigo-600 text-white border-indigo-500 shadow-sm"
                : "surface-card hover:border-indigo-500"
            }`}
            title="Toggle example ISP router tree template"
          >
            <Eye className="w-3.5 h-3.5" />
            Template {showTemplate ? "ON" : "OFF"}
          </button>
          {!showTemplate && unplacedRouters.length > 0 && (
            <button
              type="button"
              onClick={() => syncMikrotiks.mutate()}
              disabled={syncMikrotiks.isPending}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-amber-500/15 text-amber-500 border border-amber-500/30 text-xs font-bold hover:bg-amber-500/25"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${syncMikrotiks.isPending ? "animate-spin" : ""}`} />
              Place {unplacedRouters.length} MikroTik{unplacedRouters.length > 1 ? "s" : ""}
            </button>
          )}
          <button
            type="button"
            onClick={exportSvg}
            disabled={activeNodes.length === 0}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg surface-card text-xs font-bold hover:border-blue-500 disabled:opacity-40"
            title="Export vector SVG"
          >
            <Download className="w-3.5 h-3.5 text-blue-500" /> SVG
          </button>
          <button
            type="button"
            onClick={exportPng}
            disabled={activeNodes.length === 0}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg surface-card text-xs font-bold hover:border-emerald-500 disabled:opacity-40"
            title="Export high-resolution PNG"
          >
            <ImageIcon className="w-3.5 h-3.5 text-emerald-500" /> PNG
          </button>
          <button
            type="button"
            onClick={() => openAddModal(null)}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-xs font-bold"
          >
            <Plus className="w-4 h-4" /> Add Root
          </button>
        </div>
      </div>

      {/* Template Preview Banner */}
      {showTemplate && (
        <div className="rounded-xl bg-indigo-500/12 border border-indigo-500/30 px-3.5 py-2.5 text-xs flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-indigo-400 font-semibold">
            <Sparkles className="w-4 h-4 shrink-0" />
            <span>
              <strong>Template Preview:</strong> Showing an example ISP router family tree (pan, zoom, collapse branches, or click any node to test).
            </span>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => openAddModal(null)}
              className="px-3 py-1 rounded-lg bg-blue-600 hover:bg-blue-500 text-white font-bold"
            >
              Start Building Mine
            </button>
            <button
              type="button"
              onClick={toggleTemplateMode}
              className="px-2.5 py-1 rounded-lg bg-slate-500/15 font-bold hover:bg-slate-500/25"
            >
              Exit Preview
            </button>
          </div>
        </div>
      )}

      {/* Compact Toolbar: Search + Quick KPIs + Zoom */}
      <div className="surface-card rounded-xl p-2.5 flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="flex flex-wrap items-center gap-2 flex-1 min-w-[220px]">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              const first = Array.from(matchedIds)[0];
              if (first) centerOnNode(first);
            }}
            className="flex items-center gap-1.5 surface-input rounded-lg px-2.5 py-1.5 flex-1 max-w-xs"
          >
            <Search className="w-3.5 h-3.5 text-slate-400" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Find router or IP (Enter to focus)..."
              className="bg-transparent flex-1 focus:outline-none"
            />
            {search && (
              <button type="button" onClick={() => setSearch("")} className="text-slate-400 hover:text-slate-200">
                <X className="w-3 h-3" />
              </button>
            )}
          </form>

          <div className="flex items-center gap-2 text-[11px] font-bold">
            <span className="px-2 py-1 rounded-md bg-slate-500/10">
              {stats.total} Nodes
            </span>
            <span className="px-2 py-1 rounded-md bg-emerald-500/15 text-emerald-500">
              {stats.online} Online
            </span>
            <span className="px-2 py-1 rounded-md bg-red-500/15 text-red-500">
              {stats.offline} Offline
            </span>
          </div>
        </div>

        {/* Zoom Controls */}
        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={() => setZoom((z) => Math.max(0.3, Number((z - 0.15).toFixed(2))))}
            className="p-1.5 rounded-lg surface-input hover:border-blue-500"
            title="Zoom out"
          >
            <ZoomOut className="w-3.5 h-3.5" />
          </button>
          <span className="px-2 font-mono text-[11px] font-bold w-12 text-center">
            {Math.round(zoom * 100)}%
          </span>
          <button
            type="button"
            onClick={() => setZoom((z) => Math.min(2.2, Number((z + 0.15).toFixed(2))))}
            className="p-1.5 rounded-lg surface-input hover:border-blue-500"
            title="Zoom in"
          >
            <ZoomIn className="w-3.5 h-3.5" />
          </button>
          <button
            type="button"
            onClick={fitView}
            className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg surface-input hover:border-blue-500 font-bold"
            title="Fit entire tree"
          >
            <Maximize2 className="w-3.5 h-3.5 text-blue-500" /> Fit
          </button>
        </div>
      </div>

      {/* Feedback Banners */}
      {notice && (
        <div className="rounded-lg bg-blue-500/15 border border-blue-500/30 px-3.5 py-2 text-xs text-blue-400 font-semibold flex items-center justify-between">
          <span>{notice}</span>
          <button type="button" onClick={() => setNotice(null)}>
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      )}
      {error && (
        <div className="rounded-lg bg-red-500/15 border border-red-500/30 px-3.5 py-2 text-xs text-red-400 font-semibold flex items-center justify-between">
          <span>{error}</span>
          <button type="button" onClick={() => setError(null)}>
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      )}

      {/* Main Family-Tree Canvas + Optional Slim Inspector */}
      <div className="relative surface-card rounded-xl overflow-hidden">
        <div
          ref={viewportRef}
          onPointerDown={handlePointerDown}
          onPointerMove={handlePointerMove}
          onPointerUp={handlePointerUp}
          onWheel={handleWheel}
          className="relative w-full h-[580px] overflow-hidden select-none cursor-grab active:cursor-grabbing"
          style={{
            backgroundImage: isDark
              ? "radial-gradient(rgba(148,163,184,0.16) 1px, transparent 1px)"
              : "radial-gradient(rgba(100,116,139,0.22) 1px, transparent 1px)",
            backgroundSize: "22px 22px",
          }}
        >
          {isLoading && !showTemplate ? (
            <div className="h-full flex items-center justify-center text-xs text-slate-400">
              Loading router topology tree...
            </div>
          ) : activeNodes.length === 0 ? (
            <div
              data-canvas-ui="true"
              className="h-full flex flex-col items-center justify-center gap-3 text-center p-6 cursor-default"
            >
              <GitBranch className="w-10 h-10 text-blue-500/70" />
              <div className="text-sm font-bold">No routers on your tree yet</div>
              <p className="text-xs text-slate-400 max-w-sm">
                Add a core MikroTik or ISP Uplink root node, then branch your downstream routers, switches, and access points underneath — or preview the example template first.
              </p>
              <div className="flex flex-wrap items-center justify-center gap-2 pt-1">
                <button
                  type="button"
                  onClick={() => openAddModal(null)}
                  className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-xs font-bold cursor-pointer"
                >
                  <Plus className="w-4 h-4" /> Add First Root Router
                </button>
                <button
                  type="button"
                  onClick={toggleTemplateMode}
                  className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg surface-card hover:border-indigo-500 text-xs font-bold cursor-pointer"
                >
                  <Eye className="w-4 h-4 text-indigo-500" /> Preview Template
                </button>
              </div>
            </div>
          ) : (
            <div
              style={{
                transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom})`,
                transformOrigin: "0 0",
                width: layout.width,
                height: layout.height,
                willChange: "transform",
              }}
            >
              <svg
                ref={svgExportRef}
                width={layout.width}
                height={layout.height}
                viewBox={`${layout.minX} ${layout.minY} ${layout.width} ${layout.height}`}
                className="overflow-visible"
              >
                {/* Reusable Hardware Vector Symbols */}
                <HardwareSymbolDefs />

                {/* 1. Orthogonal Family-Tree Connectors */}
                <g>
                  {layout.edges.map((edge) => (
                    <g key={edge.id}>
                      <path
                        d={edge.path}
                        fill="none"
                        stroke={edge.offline ? "#ef4444" : edgeStroke}
                        strokeWidth={edge.offline ? 1.9 : 1.6}
                        strokeDasharray={edge.offline ? "5 4" : undefined}
                        strokeLinejoin="round"
                      />
                      {edge.label && (
                        <g transform={`translate(${edge.labelX}, ${edge.labelY})`}>
                          <rect
                            x={-Math.max(24, edge.label.length * 3.3 + 8)}
                            y={-9}
                            width={Math.max(48, edge.label.length * 6.6 + 16)}
                            height={16}
                            rx={8}
                            fill={surfaceFill}
                            stroke={edge.offline ? "#ef4444" : edgeStroke}
                            strokeWidth="1"
                          />
                          <text
                            textAnchor="middle"
                            dominantBaseline="central"
                            y={-1}
                            fontSize="9.5"
                            fontWeight="600"
                            fontFamily="ui-monospace, SFMono-Regular, monospace"
                            fill={edge.offline ? "#ef4444" : textMuted}
                          >
                            {truncateLabel(edge.label, 14)}
                          </text>
                        </g>
                      )}
                    </g>
                  ))}
                </g>

                {/* 2. Circular Family-Tree Hardware Nodes */}
                <g>
                  {layout.nodes.map((ln) => {
                    const { node, x, y, childCount, hiddenDescendants, collapsed } = ln;
                    const meta = NODE_TYPE_META[node.node_type] ?? NODE_TYPE_META.router;
                    const ring = statusRingColor(node.status);
                    const isSelected = selectedId === node.id;
                    const isMatch = matchedIds.has(node.id);
                    const totalActive =
                      node.active_hotspot_count + node.active_pppoe_count + node.active_static_count;

                    return (
                      <g
                        key={node.id}
                        transform={`translate(${x}, ${y})`}
                        data-node-interactive="true"
                        onClick={() => setSelectedId(node.id)}
                        className="cursor-pointer group"
                      >
                        {/* Selection / Search Halo */}
                        {(isSelected || isMatch) && (
                          <circle
                            r={NODE_RADIUS + 8}
                            fill="none"
                            stroke={isMatch ? "#f59e0b" : "#3b82f6"}
                            strokeWidth="2.5"
                            strokeDasharray={isMatch ? "4 3" : undefined}
                          />
                        )}

                        {/* Outer Status Ring (Family-tree portrait border) */}
                        <circle
                          r={NODE_RADIUS + 3.5}
                          fill={surfaceFill}
                          stroke={ring}
                          strokeWidth="3"
                        />

                        {/* Inner Colored Badge + Subtle Gloss */}
                        <circle r={NODE_RADIUS - 1} fill={meta.fill} />
                        <circle r={NODE_RADIUS - 1} fill="url(#node-gloss)" />

                        {/* Reusable Hardware Illustration */}
                        <use
                          href={`#hw-${node.node_type}`}
                          x={-22}
                          y={-22}
                          width={44}
                          height={44}
                        />

                        {/* Tiny Status Dot top-right */}
                        <circle
                          cx={NODE_RADIUS * 0.74}
                          cy={-NODE_RADIUS * 0.74}
                          r="5.2"
                          fill={ring}
                          stroke={surfaceFill}
                          strokeWidth="2"
                        />

                        {/* Name & IP Subtitle directly below circle */}
                        <text
                          y={NODE_RADIUS + 18}
                          textAnchor="middle"
                          fontSize="12"
                          fontWeight="700"
                          fontFamily="system-ui, -apple-system, sans-serif"
                          fill={textPrimary}
                        >
                          {truncateLabel(node.name, 19)}
                        </text>
                        <text
                          y={NODE_RADIUS + 32}
                          textAnchor="middle"
                          fontSize="10"
                          fontFamily="ui-monospace, SFMono-Regular, monospace"
                          fill={textMuted}
                        >
                          {node.ip_address || meta.label}
                          {node.is_mikrotik_linked && totalActive > 0 ? ` · ${totalActive} on` : ""}
                        </text>

                        {/* Collapse / Expand Branch Pill */}
                        {childCount > 0 && (
                          <g
                            transform={`translate(0, ${NODE_RADIUS + 47})`}
                            data-export-hide="true"
                            onClick={(e) => {
                              e.stopPropagation();
                              toggleCollapse(node.id);
                            }}
                          >
                            <rect
                              x={collapsed ? -16 : -9}
                              y={-9}
                              width={collapsed ? 32 : 18}
                              height={18}
                              rx={9}
                              fill={surfaceFill}
                              stroke={edgeStroke}
                              strokeWidth="1.2"
                            />
                            <text
                              textAnchor="middle"
                              dominantBaseline="central"
                              fontSize="10"
                              fontWeight="700"
                              fontFamily="system-ui, sans-serif"
                              fill={textPrimary}
                            >
                              {collapsed ? `+${hiddenDescendants}` : "−"}
                            </text>
                          </g>
                        )}

                        {/* Quick + Add Child Button (live mode only) */}
                        {!showTemplate && (
                          <g
                            transform={`translate(${NODE_RADIUS + 4}, ${NODE_RADIUS - 4})`}
                            data-export-hide="true"
                            className={`${isSelected ? "opacity-100" : "opacity-0 group-hover:opacity-100"} transition-opacity`}
                            onClick={(e) => {
                              e.stopPropagation();
                              openAddModal(node.id);
                            }}
                          >
                            <circle r="10" fill="#2563eb" stroke={surfaceFill} strokeWidth="2" />
                            <path d="M -4 0 H 4 M 0 -4 V 4" stroke="#ffffff" strokeWidth="1.8" strokeLinecap="round" />
                          </g>
                        )}
                      </g>
                    );
                  })}
                </g>
              </svg>
            </div>
          )}

          {/* Legend Bottom-Left */}
          <div className="absolute bottom-3 left-3 surface-card rounded-lg px-2.5 py-1.5 text-[11px] flex flex-wrap items-center gap-3 shadow-sm pointer-events-none">
            <span className="inline-flex items-center gap-1">
              <span className="w-2.5 h-2.5 rounded-full bg-emerald-500" /> Online
            </span>
            <span className="inline-flex items-center gap-1">
              <span className="w-2.5 h-2.5 rounded-full bg-red-500" /> Offline
            </span>
            <span className="inline-flex items-center gap-1 text-slate-400">
              Drag to pan &bull; Scroll to zoom{showTemplate ? " • Preview mode" : " • Hover node for + child"}
            </span>
          </div>

          {/* Slim Slide-Over Inspector (only when a node is selected) */}
          {selectedNode && (
            <div
              data-canvas-ui="true"
              className="absolute top-3 right-3 w-72 max-w-[calc(100%-24px)] surface-card rounded-xl p-4 shadow-xl border border-slate-500/25 space-y-3 text-xs z-10 cursor-default"
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="text-sm font-extrabold">{selectedNode.name}</div>
                  <div className="text-[11px] text-slate-400">
                    {(NODE_TYPE_META[selectedNode.node_type] ?? NODE_TYPE_META.router).label}
                    {selectedNode.link_label ? ` • ${selectedNode.link_label}` : ""}
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => setSelectedId(null)}
                  className="p-1 rounded hover:bg-slate-500/15"
                >
                  <X className="w-3.5 h-3.5" />
                </button>
              </div>

              <div className="flex items-center justify-between rounded-lg bg-slate-500/5 px-2.5 py-2">
                <span className="font-mono text-[11px]">
                  {selectedNode.ip_address || "No IP set"}
                </span>
                <span
                  className={`px-2 py-0.5 rounded-full text-[10px] font-bold uppercase ${
                    selectedNode.status === "online"
                      ? "bg-emerald-500/15 text-emerald-500"
                      : selectedNode.status === "offline"
                        ? "bg-red-500/15 text-red-500"
                        : "bg-amber-500/15 text-amber-500"
                  }`}
                >
                  {selectedNode.status}
                </span>
              </div>

              {/* MikroTik Live Cached Telemetry OR Manual On/Off Toggle */}
              {selectedNode.is_mikrotik_linked ? (
                <div className="space-y-2 rounded-lg bg-blue-500/5 border border-blue-500/20 p-2.5">
                  <div className="flex items-center justify-between text-[11px] font-bold text-blue-400">
                    <span className="inline-flex items-center gap-1">
                      <Activity className="w-3.5 h-3.5" /> {showTemplate ? "Sample MikroTik" : "Live MikroTik"}
                    </span>
                    <span className="font-mono">{selectedNode.routeros_version || "RouterOS"}</span>
                  </div>
                  <div className="grid grid-cols-2 gap-1.5 text-[11px]">
                    <div>
                      <span className="text-slate-400">CPU / RAM:</span>{" "}
                      <strong>
                        {selectedNode.cpu_load}% / {selectedNode.memory_used_pct}%
                      </strong>
                    </div>
                    <div>
                      <span className="text-slate-400">Uptime:</span>{" "}
                      <strong>{selectedNode.uptime_str || "—"}</strong>
                    </div>
                    <div className="col-span-2 font-mono">
                      HS {selectedNode.active_hotspot_count} &bull; PPP {selectedNode.active_pppoe_count} &bull; St{" "}
                      {selectedNode.active_static_count}
                    </div>
                  </div>
                  {!showTemplate && selectedNode.router_id && (
                    <button
                      type="button"
                      onClick={() => pollMikrotik.mutate(selectedNode.router_id!)}
                      disabled={pollMikrotik.isPending}
                      className="w-full inline-flex items-center justify-center gap-1.5 py-1.5 rounded-lg bg-emerald-500/15 text-emerald-500 font-bold hover:bg-emerald-500/25"
                    >
                      <RefreshCw className={`w-3 h-3 ${pollMikrotik.isPending ? "animate-spin" : ""}`} />
                      Poll Health Now
                    </button>
                  )}
                </div>
              ) : (
                <button
                  type="button"
                  onClick={() => {
                    if (showTemplate) {
                      setTemplateOverrides((prev) => ({
                        ...prev,
                        [selectedNode.id]: selectedNode.status === "online" ? "offline" : "online",
                      }));
                    } else {
                      toggleStatus.mutate(selectedNode);
                    }
                  }}
                  disabled={!showTemplate && toggleStatus.isPending}
                  className={`w-full inline-flex items-center justify-center gap-1.5 py-2 rounded-lg font-bold transition ${
                    selectedNode.status === "online"
                      ? "bg-emerald-500/15 text-emerald-500 hover:bg-emerald-500/25"
                      : "bg-red-500/15 text-red-500 hover:bg-red-500/25"
                  }`}
                >
                  <Power className="w-3.5 h-3.5" />
                  {selectedNode.status === "online" ? "Status: ON (Click to set OFF)" : "Status: OFF (Click to set ON)"}
                </button>
              )}

              {selectedNode.notes && (
                <p className="text-[11px] text-slate-400 leading-relaxed">{selectedNode.notes}</p>
              )}

              {/* Actions */}
              {showTemplate ? (
                <div className="pt-1 border-t border-slate-500/15">
                  <button
                    type="button"
                    onClick={() => openAddModal(null)}
                    className="w-full inline-flex items-center justify-center gap-1.5 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white font-bold"
                  >
                    <Plus className="w-3.5 h-3.5" /> Exit Preview &amp; Add My Router
                  </button>
                </div>
              ) : (
                <div className="grid grid-cols-2 gap-1.5 pt-1 border-t border-slate-500/15">
                  <button
                    type="button"
                    onClick={() => openAddModal(selectedNode.id)}
                    className="inline-flex items-center justify-center gap-1 py-1.5 rounded-lg bg-blue-600 text-white font-bold hover:bg-blue-500"
                  >
                    <Plus className="w-3.5 h-3.5" /> Add Child
                  </button>
                  <button
                    type="button"
                    onClick={() => openEditModal(selectedNode)}
                    className="inline-flex items-center justify-center gap-1 py-1.5 rounded-lg bg-slate-500/15 font-bold hover:bg-slate-500/25"
                  >
                    <Pencil className="w-3.5 h-3.5" /> Edit / Move
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      if (
                        window.confirm(
                          `Remove '${selectedNode.name}' from the tree? (Child routers will move up one level; MikroTik credentials are NOT deleted.)`
                        )
                      ) {
                        deleteNode.mutate(selectedNode.id);
                      }
                    }}
                    className="col-span-2 inline-flex items-center justify-center gap-1 py-1.5 rounded-lg bg-red-500/15 text-red-500 font-bold hover:bg-red-500/25"
                  >
                    <Trash2 className="w-3.5 h-3.5" /> Remove from Tree
                  </button>
                </div>
              )}
            </div>
          )}
        </div>
      </div>

      {/* Add / Edit Modal */}
      {modalOpen && (
        <div className="fixed inset-0 z-40 bg-black/60 flex items-center justify-center p-4">
          <div className="surface-card rounded-2xl w-full max-w-md p-5 shadow-2xl space-y-3 text-xs">
            <div className="flex items-center justify-between pb-2.5 border-b border-slate-500/20">
              <h2 className="text-sm font-extrabold flex items-center gap-2">
                <GitBranch className="w-4 h-4 text-blue-500" />
                {editingNode ? `Edit: ${editingNode.name}` : "Add Router to Tree"}
              </h2>
              <button type="button" onClick={() => setModalOpen(false)} className="p-1 rounded hover:bg-slate-500/15">
                <X className="w-4 h-4" />
              </button>
            </div>

            {!editingNode && unplacedRouters.length > 0 && (
              <div className="grid grid-cols-2 gap-1.5 p-1 rounded-lg bg-slate-500/10">
                <button
                  type="button"
                  onClick={() => setSourceMode("custom")}
                  className={`py-1.5 rounded-md font-bold ${
                    sourceMode === "custom" ? "bg-blue-600 text-white" : ""
                  }`}
                >
                  Child Router / AP
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setSourceMode("mikrotik");
                    if (!formRouterId && unplacedRouters[0]) setFormRouterId(unplacedRouters[0].id);
                  }}
                  className={`py-1.5 rounded-md font-bold ${
                    sourceMode === "mikrotik" ? "bg-blue-600 text-white" : ""
                  }`}
                >
                  Existing MikroTik ({unplacedRouters.length})
                </button>
              </div>
            )}

            <form
              onSubmit={(e) => {
                e.preventDefault();
                saveNode.mutate();
              }}
              className="space-y-3"
            >
              <div>
                <label className="block font-bold mb-1">Parent Node (Uplink)</label>
                <select
                  value={formParentId}
                  onChange={(e) => setFormParentId(e.target.value)}
                  className="w-full surface-input rounded-lg px-3 py-2"
                >
                  <option value="">— Top Level (Root) —</option>
                  {validParents.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name} ({p.ip_address || p.node_type})
                    </option>
                  ))}
                </select>
              </div>

              {!editingNode && sourceMode === "mikrotik" ? (
                <div>
                  <label className="block font-bold mb-1">Select MikroTik Router *</label>
                  <select
                    required
                    value={formRouterId}
                    onChange={(e) => setFormRouterId(e.target.value)}
                    className="w-full surface-input rounded-lg px-3 py-2"
                  >
                    {unplacedRouters.map((r) => (
                      <option key={r.id} value={r.id}>
                        {r.name} ({r.ip_address})
                      </option>
                    ))}
                  </select>
                </div>
              ) : (
                !editingNode?.is_mikrotik_linked && (
                  <>
                    <div className="grid grid-cols-2 gap-2.5">
                      <div>
                        <label className="block font-bold mb-1">Device Name *</label>
                        <input
                          required
                          value={formName}
                          onChange={(e) => setFormName(e.target.value)}
                          placeholder="e.g. Block-B-Router"
                          className="w-full surface-input rounded-lg px-3 py-2"
                        />
                      </div>
                      <div>
                        <label className="block font-bold mb-1">Device Type</label>
                        <select
                          value={formType}
                          onChange={(e) => setFormType(e.target.value as TopologyNodeType)}
                          className="w-full surface-input rounded-lg px-3 py-2"
                        >
                          {(Object.keys(NODE_TYPE_META) as TopologyNodeType[]).map((k) => (
                            <option key={k} value={k}>
                              {NODE_TYPE_META[k].label}
                            </option>
                          ))}
                        </select>
                      </div>
                    </div>

                    <div className="grid grid-cols-2 gap-2.5">
                      <div>
                        <label className="block font-bold mb-1">IP Address</label>
                        <input
                          value={formIp}
                          onChange={(e) => setFormIp(e.target.value)}
                          placeholder="e.g. 192.168.88.2"
                          className="w-full surface-input rounded-lg px-3 py-2 font-mono"
                        />
                      </div>
                      <div>
                        <label className="block font-bold mb-1">Status</label>
                        <select
                          value={formStatus}
                          onChange={(e) => setFormStatus(e.target.value as "online" | "offline")}
                          className="w-full surface-input rounded-lg px-3 py-2"
                        >
                          <option value="online">Online (ON)</option>
                          <option value="offline">Offline (OFF)</option>
                        </select>
                      </div>
                    </div>
                  </>
                )
              )}

              <div>
                <label className="block font-bold mb-1">Uplink Port / Link Label</label>
                <input
                  value={formLinkLabel}
                  onChange={(e) => setFormLinkLabel(e.target.value)}
                  placeholder="e.g. ether2, SFP 10G, 5GHz PtP (optional)"
                  className="w-full surface-input rounded-lg px-3 py-2 font-mono"
                />
              </div>

              <div>
                <label className="block font-bold mb-1">Notes</label>
                <input
                  value={formNotes}
                  onChange={(e) => setFormNotes(e.target.value)}
                  placeholder="Optional tower, rack, or floor note"
                  className="w-full surface-input rounded-lg px-3 py-2"
                />
              </div>

              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setModalOpen(false)}
                  className="px-3.5 py-2 rounded-lg bg-slate-500/15 font-bold"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={saveNode.isPending}
                  className="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white font-bold"
                >
                  {saveNode.isPending ? "Saving..." : "Save"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}

export default RouterTopologyPage;

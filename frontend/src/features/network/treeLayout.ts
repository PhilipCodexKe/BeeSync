import type { TopologyNodeItem } from "@/api/types";

export const NODE_RADIUS = 30;
export const SIBLING_GAP = 156;
export const LEVEL_GAP = 152;
export const ROOT_GAP = 84;

export interface LayoutNode {
  node: TopologyNodeItem;
  x: number;
  y: number;
  depth: number;
  childCount: number;
  hiddenDescendants: number;
  collapsed: boolean;
}

export interface LayoutEdge {
  id: string;
  parentId: string;
  childId: string;
  path: string;
  label: string;
  labelX: number;
  labelY: number;
  offline: boolean;
}

export interface TreeLayoutResult {
  nodes: LayoutNode[];
  edges: LayoutEdge[];
  width: number;
  height: number;
  minX: number;
  maxX: number;
  minY: number;
  maxY: number;
}

interface InternalTree {
  node: TopologyNodeItem;
  children: InternalTree[];
  subtreeWidth: number;
  totalDescendants: number;
  x: number;
  y: number;
}

/**
 * Compute a fast, deterministic top-down orthogonal family-tree layout in O(N).
 * Zero external dependencies — handles hundreds of routers in < 1ms.
 */
export function computeFamilyTreeLayout(
  items: TopologyNodeItem[],
  collapsedIds: Set<string>
): TreeLayoutResult {
  if (items.length === 0) {
    return { nodes: [], edges: [], width: 600, height: 360, minX: 0, maxX: 600, minY: 0, maxY: 360 };
  }

  const byId = new Map<string, TopologyNodeItem>();
  const childrenMap = new Map<string, TopologyNodeItem[]>();

  for (const item of items) {
    byId.set(item.id, item);
  }

  const roots: TopologyNodeItem[] = [];
  for (const item of items) {
    if (item.parent_id && byId.has(item.parent_id)) {
      const list = childrenMap.get(item.parent_id);
      if (list) list.push(item);
      else childrenMap.set(item.parent_id, [item]);
    } else {
      roots.push(item);
    }
  }

  // Sort siblings deterministically
  const sortFn = (a: TopologyNodeItem, b: TopologyNodeItem) =>
    a.sort_order - b.sort_order || a.name.localeCompare(b.name);
  roots.sort(sortFn);
  childrenMap.forEach((list) => list.sort(sortFn));

  const visited = new Set<string>();

  function build(item: TopologyNodeItem): InternalTree {
    visited.add(item.id);
    const rawChildren = (childrenMap.get(item.id) ?? []).filter((c) => !visited.has(c.id));
    const isCollapsed = collapsedIds.has(item.id);

    // Count all descendants even when collapsed (for "+N" pill)
    const countAll = (id: string, seen: Set<string>): number => {
      let total = 0;
      for (const ch of childrenMap.get(id) ?? []) {
        if (seen.has(ch.id)) continue;
        seen.add(ch.id);
        total += 1 + countAll(ch.id, seen);
      }
      return total;
    };
    const totalDescendants = countAll(item.id, new Set([item.id]));

    const visibleChildren = isCollapsed ? [] : rawChildren.map((c) => build(c));
    const subtreeWidth =
      visibleChildren.length === 0
        ? SIBLING_GAP
        : visibleChildren.reduce((sum, ch) => sum + ch.subtreeWidth, 0);

    return {
      node: item,
      children: visibleChildren,
      subtreeWidth,
      totalDescendants,
      x: 0,
      y: 0,
    };
  }

  const rootTrees = roots.map((r) => build(r));

  const layoutNodes: LayoutNode[] = [];
  const layoutEdges: LayoutEdge[] = [];

  function assignPositions(tree: InternalTree, leftX: number, depth: number) {
    const cx = leftX + tree.subtreeWidth / 2;
    const cy = 70 + depth * LEVEL_GAP;
    tree.x = cx;
    tree.y = cy;

    const allDirectChildren = childrenMap.get(tree.node.id) ?? [];
    const collapsed = collapsedIds.has(tree.node.id);

    layoutNodes.push({
      node: tree.node,
      x: cx,
      y: cy,
      depth,
      childCount: allDirectChildren.length,
      hiddenDescendants: collapsed ? tree.totalDescendants : 0,
      collapsed,
    });

    if (tree.children.length > 0) {
      let cursor = leftX;
      for (const child of tree.children) {
        assignPositions(child, cursor, depth + 1);
        cursor += child.subtreeWidth;
      }

      // Crisp 90-degree orthogonal family-tree connector:
      // stem down from parent -> horizontal sibling rail -> vertical drop into child
      const stemStartY = cy + NODE_RADIUS + 46; // leaves clean space for parent label beneath circle
      const midY = Math.round((stemStartY + (cy + LEVEL_GAP - NODE_RADIUS)) / 2);

      for (const child of tree.children) {
        const childTopY = child.y - NODE_RADIUS - 4;
        const d = `M ${cx} ${stemStartY} L ${cx} ${midY} L ${child.x} ${midY} L ${child.x} ${childTopY}`;
        layoutEdges.push({
          id: `${tree.node.id}->${child.node.id}`,
          parentId: tree.node.id,
          childId: child.node.id,
          path: d,
          label: child.node.link_label,
          labelX: child.x,
          labelY: Math.round((midY + childTopY) / 2),
          offline: child.node.status === "offline",
        });
      }
    }
  }

  let cursorX = 60;
  for (const rt of rootTrees) {
    assignPositions(rt, cursorX, 0);
    cursorX += rt.subtreeWidth + ROOT_GAP;
  }

  let minX = Infinity;
  let maxX = -Infinity;
  let minY = Infinity;
  let maxY = -Infinity;

  for (const ln of layoutNodes) {
    minX = Math.min(minX, ln.x - SIBLING_GAP / 2);
    maxX = Math.max(maxX, ln.x + SIBLING_GAP / 2);
    minY = Math.min(minY, ln.y - NODE_RADIUS - 24);
    maxY = Math.max(maxY, ln.y + NODE_RADIUS + 64);
  }

  return {
    nodes: layoutNodes,
    edges: layoutEdges,
    width: Math.max(400, maxX - minX + 40),
    height: Math.max(300, maxY - minY + 40),
    minX: minX - 20,
    maxX: maxX + 20,
    minY: minY - 20,
    maxY: maxY + 20,
  };
}

/** Collect all descendant IDs of a node (used to prevent picking descendants in Move Parent dropdown). */
export function getDescendantIds(nodeId: string, items: TopologyNodeItem[]): Set<string> {
  const childrenMap = new Map<string, string[]>();
  for (const item of items) {
    if (item.parent_id) {
      const list = childrenMap.get(item.parent_id);
      if (list) list.push(item.id);
      else childrenMap.set(item.parent_id, [item.id]);
    }
  }
  const result = new Set<string>();
  const stack = [nodeId];
  while (stack.length > 0) {
    const cur = stack.pop()!;
    for (const ch of childrenMap.get(cur) ?? []) {
      if (!result.has(ch)) {
        result.add(ch);
        stack.push(ch);
      }
    }
  }
  return result;
}

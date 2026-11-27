import type { ModelNode } from "../api";

/**
 * Distribución ordenada del diagrama, siguiendo la Figura 5 del artículo de Monitor-IoT:
 * - columna principal: nodos cloud arriba y entidades físicas debajo, a todo el ancho;
 * - dentro de cada caja, los hijos se acomodan en filas (nodos fog, recursos, gateways, subentidades...);
 * - columna lateral: sistemas IoT con sus subsistemas, y redes con sus protocolos;
 * - las tablas muestran sus columnas "nombre : tipo".
 * Todo es determinista: el mismo modelo siempre se dibuja igual.
 */

export type Kind =
  | "physical" | "user" | "cloud" | "fog" | "gateway" | "device"
  | "database" | "middleware" | "broker" | "api" | "app" | "service" | "topic" | "table"
  | "resource" | "system" | "network";

export interface Box {
  id: string;
  kind: Kind;
  label: string;
  x: number;
  y: number;
  w: number;
  h: number;
  container: boolean;
  lines?: string[];
  children: Box[];
}

export interface Edge {
  id: string;
  from: string;
  to: string;
  cls: string;
  flow?: string;
  color: string;
  tag: string;
  points: [number, number][];
}

export interface Flow {
  id: string;
  name: string;
  color: string;
  links: string[];
}

export interface Layout {
  boxes: Box[]; // raíces, en orden de dibujo
  all: Map<string, Box>;
  edges: Edge[];
  flows: Flow[];
  panels: { label: string; x: number; y: number; w: number; h: number }[];
  width: number;
  height: number;
}

/** Extremos de cada enlace en el sentido del dato; el atributo type invierte los de lectura. */
export const LINK_ENDS: Record<string, [string, string, (n: ModelNode) => boolean]> = {
  LinkAPIToIoTDevice: ["linksIoTDevice", "linksAPI", () => false],
  LinkAppToAPI: ["linksAPI", "linksApp", () => false],
  LinkAppToService: ["linksApp", "linksService", () => false],
  LinkAppToTopic: ["linksApplication", "linksTopic", (n) => n.attrs.type === "Pull"],
  LinkServiceToTopic: ["linksService", "linksTopic", (n) => n.attrs.type === "Pull"],
  LinkServiceToDataTable: ["linkService", "linksDataTable", (n) => n.attrs.type === "Select"],
  LinkServiceToService: ["linksSourceService", "linksDestinationService", () => false],
  LinkServiceToAPI: ["linksAPI", "linksService", () => false],
};

export const FLOW_COLORS = ["#2f6fb3", "#0f766e", "#7c3aed", "#a16207", "#be185d", "#4d7c0f", "#c2410c"];

export const isA = (n: ModelNode, cls: string) => n.cls === cls || n.supertypes.includes(cls);

export function kindOf(n: ModelNode): Kind | null {
  if (isA(n, "PhysicalEntity")) return isA(n, "IoTUser") ? "user" : "physical";
  if (n.cls === "CloudNode") return "cloud";
  if (n.cls === "FogNode") return "fog";
  if (n.cls === "IoTGateway") return "gateway";
  if (isA(n, "IoTDevice")) return "device";
  if (n.cls === "DataBase") return "database";
  if (n.cls === "Broker") return "broker";
  if (n.cls === "Middleware") return "middleware";
  if (n.cls === "API") return "api";
  if (n.cls === "Application") return "app";
  if (n.cls === "Service") return "service";
  if (n.cls === "Topic") return "topic";
  if (n.cls === "DataTable") return "table";
  if (n.cls === "IoTSystem") return "system";
  if (n.cls === "Network") return "network";
  if (n.cls === "NetworkInterface") return null; // se ve en la vista Estructura
  if (isA(n, "Resource")) return "resource";
  return null;
}

const CONTAINERS = new Set<Kind>(["physical", "user", "cloud", "fog", "gateway", "database", "middleware", "broker", "system"]);
const ORDER: Record<Kind, number> = {
  cloud: 0, fog: 0, database: 1, middleware: 2, broker: 3, gateway: 4, user: 5, physical: 6,
  app: 7, api: 8, service: 9, topic: 9, table: 9, device: 10, resource: 11, system: 12, network: 13,
};

const PAD = 10;
const HEAD = 30;
const GAP = 12;
const LEAF_H = 34;
const CHAR = 6.6;
export const MAIN_W = 900;
const SIDE_W = 250;
const SIDE_GAP = 28;

const textW = (s: string) => s.length * CHAR;

export function buildLayout(nodes: ModelNode[]): Layout {
  const kids = new Map<string, ModelNode[]>();
  for (const n of nodes) {
    if (n.parent) {
      if (!kids.has(n.parent)) kids.set(n.parent, []);
      kids.get(n.parent)!.push(n);
    }
  }
  const drawnKids = (id: string) =>
    (kids.get(id) ?? [])
      .filter((c) => kindOf(c) && kindOf(c) !== "network")
      .sort((a, b) => ORDER[kindOf(a)!] - ORDER[kindOf(b)!]);

  const measure = (n: ModelNode, maxW: number): Box => {
    const kind = kindOf(n)!;
    const label = `${n.name || "(sin nombre)"} : ${n.cls}`;
    const box: Box = { id: n.id, kind, label, x: 0, y: 0, w: 0, h: 0, container: CONTAINERS.has(kind), children: [] };
    if (kind === "table" || kind === "network") {
      const lines =
        kind === "table"
          ? (kids.get(n.id) ?? []).filter((c) => c.cls === "DataColumn").map((c) => `${c.name} : ${c.attrs.dataType ?? ""}`)
          : (kids.get(n.id) ?? []).filter((c) => c.cls === "Protocol").map((c) => `${c.name} : Protocol`);
      box.lines = lines;
      box.w = Math.min(maxW, Math.max(150, textW(label) + 48, ...lines.map((l) => textW(l) + 28)));
      box.h = 36 + lines.length * 15 + (lines.length ? 8 : 0);
      return box;
    }
    const children = box.container ? drawnKids(n.id) : [];
    if (!children.length) {
      box.w = Math.min(maxW, Math.max(box.container ? 170 : 130, textW(label) + 48));
      box.h = box.container ? HEAD + 18 : LEAF_H;
      return box;
    }
    const inner = maxW - 2 * PAD;
    const measured = children.map((c) => measure(c, inner));
    const rows: Box[][] = [];
    let row: Box[] = [];
    let rowW = 0;
    for (const b of measured) {
      const wide = b.container && b.w > inner * 0.6;
      if (wide) {
        if (row.length) rows.push(row);
        b.w = inner;
        rows.push([b]);
        row = [];
        rowW = 0;
        continue;
      }
      if (row.length && rowW + GAP + b.w > inner) {
        rows.push(row);
        row = [];
        rowW = 0;
      }
      rowW += (row.length ? GAP : 0) + b.w;
      row.push(b);
    }
    if (row.length) rows.push(row);

    let y = HEAD;
    let contentW = 0;
    for (const r of rows) {
      const h = Math.max(...r.map((b) => b.h));
      let x = PAD;
      for (const b of r) {
        b.x = x;
        b.y = y;
        if (b.container) b.h = h; // las cajas de una misma fila tienen la misma altura
        x += b.w + GAP;
      }
      contentW = Math.max(contentW, x - GAP - PAD);
      y += h + GAP;
    }
    box.children = measured;
    box.w = Math.min(maxW, Math.max(textW(label) + 48, contentW + 2 * PAD));
    box.h = y - GAP + PAD;
    return box;
  };

  const root = nodes.find((n) => n.parent === null);
  const top = root ? kids.get(root.id) ?? [] : [];
  const mainNodes = top
    .filter((n) => kindOf(n) && !["network", "system"].includes(kindOf(n)!))
    .sort((a, b) => (kindOf(a) === "cloud" ? 0 : 1) - (kindOf(b) === "cloud" ? 0 : 1));

  const roots: Box[] = [];
  let y = 0;
  for (const n of mainNodes) {
    const b = measure(n, MAIN_W);
    if (b.container) b.w = MAIN_W;
    b.x = 0;
    b.y = y;
    y += b.h + 18;
    roots.push(b);
  }
  const mainH = Math.max(0, y - 18);

  // Columna lateral: sistemas y redes
  const panels: Layout["panels"] = [];
  const sideX = (roots.length ? MAIN_W : 0) + SIDE_GAP;
  let sy = 0;
  const side = (label: string, items: ModelNode[]) => {
    if (!items.length) return;
    const startY = sy;
    sy += 30;
    for (const n of items) {
      const b = measure(n, SIDE_W - 2 * PAD);
      b.w = SIDE_W - 2 * PAD;
      b.x = sideX + PAD;
      b.y = sy;
      sy += b.h + GAP;
      roots.push(b);
    }
    sy += PAD - GAP;
    panels.push({ label, x: sideX, y: startY, w: SIDE_W, h: sy - startY });
    sy += 18;
  };
  side("Sistemas", top.filter((n) => kindOf(n) === "system"));
  side("Redes", top.filter((n) => kindOf(n) === "network"));

  // Coordenadas absolutas
  const all = new Map<string, Box>();
  const place = (b: Box, ox: number, oy: number) => {
    b.x += ox;
    b.y += oy;
    all.set(b.id, b);
    b.children.forEach((c) => place(c, b.x, b.y));
  };
  roots.forEach((b) => place(b, 0, 0));

  // Flujos y enlaces
  const flows: Flow[] = nodes
    .filter((n) => n.cls === "DataFlow")
    .map((f, i) => ({
      id: f.id,
      name: String(f.attrs.description || `Flujo ${i + 1}`),
      color: FLOW_COLORS[i % FLOW_COLORS.length],
      links: f.refs.isSupported ?? [],
    }));
  const flowOf = new Map<string, Flow>();
  flows.forEach((f) => f.links.forEach((l) => flowOf.set(l, f)));

  const edges: Edge[] = [];
  const pairCount = new Map<string, number>();
  for (const n of nodes) {
    const ends = LINK_ENDS[n.cls];
    if (!ends) continue;
    const [a, b, reversed] = ends;
    let src = n.refs[a]?.[0];
    let dst = n.refs[b]?.[0];
    if (!src || !dst || !all.has(src) || !all.has(dst)) continue;
    if (reversed(n)) [src, dst] = [dst, src];
    const key = [src, dst].sort().join("|");
    const k = pairCount.get(key) ?? 0;
    pairCount.set(key, k + 1);
    const flow = flowOf.get(n.id);
    edges.push({
      id: n.id,
      from: src,
      to: dst,
      cls: n.cls,
      flow: flow?.id,
      color: flow?.color ?? "#64748b",
      tag: typeof n.attrs.type === "string" ? n.attrs.type : "",
      points: route(all.get(src)!, all.get(dst)!, k * 7),
    });
  }

  const width = panels.length ? sideX + SIDE_W : MAIN_W;
  return { boxes: roots, all, edges, flows, panels, width, height: Math.max(mainH, sy - 18) };
}

/** Trazo ortogonal entre dos cajas: recto si se solapan en un eje, en "L" si no. */
function route(a: Box, b: Box, offset: number): [number, number][] {
  const ox = Math.max(a.x, b.x);
  const oxEnd = Math.min(a.x + a.w, b.x + b.w);
  const oy = Math.max(a.y, b.y);
  const oyEnd = Math.min(a.y + a.h, b.y + b.h);
  if (oxEnd - ox > 16) {
    const x = (ox + oxEnd) / 2 + offset;
    return a.y + a.h <= b.y ? [[x, a.y + a.h], [x, b.y]] : [[x, a.y], [x, b.y + b.h]];
  }
  if (oyEnd - oy > 12) {
    const y = (oy + oyEnd) / 2 + offset;
    return a.x + a.w <= b.x ? [[a.x + a.w, y], [b.x, y]] : [[a.x, y], [b.x + b.w, y]];
  }
  const ay = a.y + a.h / 2 + offset;
  const bx = b.x + b.w / 2 + offset;
  const startX = bx > a.x + a.w / 2 ? a.x + a.w : a.x;
  const endY = a.y + a.h / 2 < b.y ? b.y : b.y + b.h;
  return [[startX, ay], [bx, ay], [bx, endY]];
}

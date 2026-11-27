import { useEffect, useMemo, useRef, useState, type PointerEvent as RPointerEvent, type ReactNode } from "react";
import type { ModelNode } from "../api";
import { KindIcon } from "../viewer/icons";
import { buildLayout, type Box, type Edge, type Kind, type Layout } from "../viewer/layout";

export const RED = "#d92d20";

// Colores de la notación de Monitor-IoT (RI-03): entidades físicas en ocre, nodos en azul, recursos en verde.
const FILL: Record<Kind, [string, string]> = {
  physical: ["#f6efd2", "#a8892a"],
  user: ["#fbe3e3", "#b54545"],
  cloud: ["#d7eaf5", "#2b5d8a"],
  fog: ["#d7eaf5", "#2b5d8a"],
  gateway: ["#d7eaf5", "#2b5d8a"],
  device: ["#e4f0f8", "#2f6f9f"],
  database: ["#d2ead8", "#2f7a4a"],
  middleware: ["#d2ead8", "#2f7a4a"],
  broker: ["#d2ead8", "#2f7a4a"],
  api: ["#e6f4ea", "#2f7a4a"],
  app: ["#e6f4ea", "#2f7a4a"],
  service: ["#e6f4ea", "#2f7a4a"],
  topic: ["#ffffff", "#2f7a4a"],
  table: ["#f4fbf6", "#2f7a4a"],
  resource: ["#e6f4ea", "#2f7a4a"],
  system: ["#fbe9ec", "#b5475f"],
  network: ["#ffffff", "#475569"],
};

interface Props {
  nodes: ModelNode[];
  red?: Set<string>; // elementos nuevos o cambiados en la etapa (retroalimentación)
  visibleLinks?: Set<string> | null; // para reproducir la construcción enlace por enlace
  currentLink?: string | null;
  flow?: string; // flujo resaltado (RF-22)
  selected?: string | null;
  onSelect?: (id: string | null) => void;
  overlay?: ReactNode;
}

export default function Diagram({ nodes, red, visibleLinks, currentLink, flow, selected, onSelect, overlay }: Props) {
  const layout: Layout = useMemo(() => buildLayout(nodes), [nodes]);
  const flat = useMemo(() => {
    const out: Box[] = [];
    const walk = (b: Box) => {
      out.push(b);
      b.children.forEach(walk);
    };
    layout.boxes.forEach(walk);
    return out;
  }, [layout]);
  const wrap = useRef<HTMLDivElement>(null);
  const [view, setView] = useState({ x: 20, y: 20, k: 1 });
  const drag = useRef<{ x: number; y: number; vx: number; vy: number } | null>(null);

  const fit = () => {
    const el = wrap.current;
    if (!el) return;
    const k = Math.min(1.4, (el.clientWidth - 40) / layout.width, (el.clientHeight - 40) / layout.height);
    setView({ x: (el.clientWidth - layout.width * k) / 2, y: 20, k: Math.max(0.15, k) });
  };
  useEffect(fit, [layout]); // eslint-disable-line react-hooks/exhaustive-deps

  const zoomAt = (factor: number, cx?: number, cy?: number) => {
    const el = wrap.current!;
    const px = cx ?? el.clientWidth / 2;
    const py = cy ?? el.clientHeight / 2;
    setView((v) => {
      const k = Math.min(4, Math.max(0.1, v.k * factor));
      return { k, x: px - ((px - v.x) * k) / v.k, y: py - ((py - v.y) * k) / v.k };
    });
  };

  // Elementos del flujo resaltado: sus enlaces y los elementos que conectan
  const flowSet = useMemo(() => {
    if (!flow) return null;
    const s = new Set<string>();
    for (const e of layout.edges) {
      if (e.flow === flow) {
        s.add(e.id);
        s.add(e.from);
        s.add(e.to);
      }
    }
    return s;
  }, [flow, layout]);

  const dim = (id: string) => !!flowSet && !flowSet.has(id);
  const edges = layout.edges.filter((e) => !visibleLinks || visibleLinks.has(e.id));
  const isRed = (id: string) => !!red?.has(id);
  const markers = Array.from(new Set([...layout.edges.map((e) => e.color), RED, "#f59e0b"]));

  return (
    <div
      className="diagram"
      ref={wrap}
      onWheel={(e) => {
        const r = wrap.current!.getBoundingClientRect();
        zoomAt(e.deltaY < 0 ? 1.12 : 1 / 1.12, e.clientX - r.left, e.clientY - r.top);
      }}
      onPointerDown={(e: RPointerEvent) => {
        if ((e.target as Element).closest("[data-hit]")) return;
        drag.current = { x: e.clientX, y: e.clientY, vx: view.x, vy: view.y };
        (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
      }}
      onPointerMove={(e) => {
        const d = drag.current;
        if (d) setView((v) => ({ ...v, x: d.vx + e.clientX - d.x, y: d.vy + e.clientY - d.y }));
      }}
      onPointerUp={(e) => {
        const d = drag.current;
        drag.current = null;
        if (d && Math.abs(e.clientX - d.x) + Math.abs(e.clientY - d.y) < 4) onSelect?.(null);
      }}
    >
      <svg width="100%" height="100%" role="img" aria-label="Diagrama de la arquitectura de monitoreo">
        <defs>
          {markers.map((c) => (
            <marker key={c} id={`arrow-${c.slice(1)}`} viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
              <path d="M0 0 L10 5 L0 10 z" fill={c} />
            </marker>
          ))}
        </defs>
        <g transform={`translate(${view.x},${view.y}) scale(${view.k})`}>
          {layout.panels.map((p) => (
            <g key={p.label}>
              <rect x={p.x} y={p.y} width={p.w} height={p.h} rx={6} fill="#f1f4f8" stroke="#cbd5e1" />
              <text x={p.x + 10} y={p.y + 20} className="panel-label">{p.label}</text>
            </g>
          ))}
          {/* Capas: contenedores, flechas y cajas hoja encima, para que las flechas no tapen los nombres */}
          {flat.filter((b) => b.container).map((b) => (
            <BoxView key={b.id} box={b} isRed={isRed} dim={dim} selected={selected} onSelect={onSelect} />
          ))}
          {edges.map((e) => (
            <EdgeView key={e.id} edge={e} red={isRed(e.id) || e.id === currentLink} current={e.id === currentLink}
              dim={dim(e.id)} selected={selected === e.id} onSelect={onSelect} />
          ))}
          {flat.filter((b) => !b.container).map((b) => (
            <BoxView key={b.id} box={b} isRed={isRed} dim={dim} selected={selected} onSelect={onSelect} />
          ))}
        </g>
      </svg>
      {overlay}
      <div className="zoom">
        <button onClick={() => zoomAt(1 / 1.25)} aria-label="Alejar">−</button>
        <button onClick={fit} aria-label="Ajustar a la pantalla">⤢</button>
        <button onClick={() => zoomAt(1.25)} aria-label="Acercar">+</button>
      </div>
    </div>
  );
}

function BoxView({ box, isRed, dim, selected, onSelect }: {
  box: Box; isRed: (id: string) => boolean; dim: (id: string) => boolean;
  selected?: string | null; onSelect?: (id: string | null) => void;
}) {
  const [fill, stroke] = FILL[box.kind];
  const red = isRed(box.id);
  const sel = selected === box.id;
  const dashed = box.kind === "table" || box.kind === "system";
  const lines = box.lines ?? [];
  return (
    <g opacity={dim(box.id) && !box.container ? 0.25 : 1}>
      <g data-hit onClick={(e) => { e.stopPropagation(); onSelect?.(box.id); }} style={{ cursor: "pointer" }}>
        <rect x={box.x} y={box.y} width={box.w} height={box.h} rx={box.container ? 8 : 6} fill={fill}
          stroke={sel ? "#f59e0b" : red ? RED : stroke} strokeWidth={sel || red ? 2.6 : 1.4}
          strokeDasharray={dashed ? "6 4" : undefined} className={red ? "red-pulse" : undefined} />
        <KindIcon kind={box.kind} x={box.x + 17} y={box.y + 16} red={red} />
        <text x={box.x + 32} y={box.y + 20} className={`box-label ${red ? "red" : ""}`} stroke={fill}>{box.label}</text>
        {lines.length > 0 && (
          <>
            <line x1={box.x} x2={box.x + box.w} y1={box.y + 32} y2={box.y + 32} stroke={stroke}
              strokeDasharray={dashed ? "6 4" : undefined} />
            {lines.map((l, i) => (
              <text key={i} x={box.x + box.w / 2} y={box.y + 47 + i * 15} className="box-line" textAnchor="middle">{l}</text>
            ))}
          </>
        )}
      </g>
    </g>
  );
}

function EdgeView({ edge, red, current, dim, selected, onSelect }: {
  edge: Edge; red: boolean; current: boolean; dim: boolean; selected: boolean; onSelect?: (id: string | null) => void;
}) {
  const color = selected ? "#f59e0b" : red ? RED : edge.color;
  const d = edge.points.map(([x, y], i) => `${i ? "L" : "M"}${x} ${y}`).join(" ");
  const [mx, my] = edge.points[Math.floor((edge.points.length - 1) / 2)];
  const [nx, ny] = edge.points[Math.floor((edge.points.length - 1) / 2) + 1];
  return (
    <g opacity={dim ? 0.12 : 1} data-hit onClick={(e) => { e.stopPropagation(); onSelect?.(edge.id); }} style={{ cursor: "pointer" }}>
      <path d={d} fill="none" stroke="transparent" strokeWidth={10} />
      <path d={d} fill="none" stroke={color} strokeWidth={current ? 4 : red ? 3 : 2}
        markerEnd={`url(#arrow-${color.slice(1)})`} className={current ? "edge-draw" : undefined} />
      {edge.tag && (
        <text x={(mx + nx) / 2 + 4} y={(my + ny) / 2 - 4} className="edge-tag" fill={red ? RED : "#475569"}>{edge.tag}</text>
      )}
    </g>
  );
}

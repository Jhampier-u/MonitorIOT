import type { Kind } from "./layout";

/** Íconos simplificados, inspirados en la notación gráfica de Monitor-IoT (Figura 2 del artículo). */
const GLYPHS: Record<Kind, string> = {
  physical: "M-5 1 L0 -4 L5 1 M-3.5 0 V5 H3.5 V0 M-1 5 V2 H1 V5",
  user: "M0 -4.5 a2.2 2.2 0 1 0 0.01 0 M-4.5 5 a4.5 4 0 0 1 9 0",
  cloud: "M-4.5 3 a2.5 2.5 0 0 1 0.5 -5 a3.2 3.2 0 0 1 6 0.6 a2.2 2.2 0 0 1 2.5 4.4 Z",
  fog: "M-4 -5 H4 V5 H-4 Z M-2 -2.5 H2 M-2 0 H2 M-2 2.5 H2",
  gateway: "M-3.5 -3.5 H3.5 V3.5 H-3.5 Z M-1.5 -1.5 H1.5 V1.5 H-1.5 Z M-5 -2 H-3.5 M-5 2 H-3.5 M3.5 -2 H5 M3.5 2 H5",
  device: "M0 1 V5 M-3 5 H3 M-3 -1 a4 4 0 0 1 6 0 M-1.5 0.5 a2 2 0 0 1 3 0",
  database: "M-4 -3 a4 1.6 0 0 0 8 0 a4 1.6 0 0 0 -8 0 V3 a4 1.6 0 0 0 8 0 V-3 M-4 0 a4 1.6 0 0 0 8 0",
  middleware: "M0 -2.2 a2.2 2.2 0 1 0 0.01 0 M0 -5 V-3.5 M0 3.5 V5 M-5 0 H-3.5 M3.5 0 H5 M-3.5 -3.5 L-2.5 -2.5 M2.5 2.5 L3.5 3.5 M3.5 -3.5 L2.5 -2.5 M-2.5 2.5 L-3.5 3.5",
  broker: "M-5 -2 H4 M2 -4 L4 -2 L2 0 M5 2 H-4 M-2 0 L-4 2 L-2 4",
  api: "M-4.5 -4 H4.5 V2.5 H-4.5 Z M-1 2.5 V4.5 M-3 4.5 H3 M-1.5 -2 L1 -0.5 L-1.5 1",
  app: "M-4.5 -4 H4.5 V4 H-4.5 Z M-4.5 -2 H4.5",
  service: "M-4.5 2.5 a2.3 2.3 0 0 1 0.3 -4.6 a3 3 0 0 1 5.6 0.4 a2.1 2.1 0 0 1 2.6 4.2 Z M-1.5 0.5 H1.5 M0.5 -0.5 L1.5 0.5 L0.5 1.5",
  topic: "M-3 -4.5 H3 V4.5 H-3 Z M-3 -2.5 H3",
  table: "M-4.5 -4 H4.5 V4 H-4.5 Z M-4.5 -1.3 H4.5 M-4.5 1.3 H4.5 M-1.5 -4 V4",
  resource: "M0 -5 L4.5 -2.5 V2.5 L0 5 L-4.5 2.5 V-2.5 Z M0 0 L4.5 -2.5 M0 0 V5 M0 0 L-4.5 -2.5",
  system: "M-4.5 3 a2.5 2.5 0 0 1 0.5 -5 a3.2 3.2 0 0 1 6 0.6 a2.2 2.2 0 0 1 2.5 4.4 Z M0 -0.5 a1.2 1.2 0 1 0 0.01 0",
  network: "M0 -5 a5 5 0 1 0 0.01 0 M-5 0 H5 M0 -5 a2.5 5 0 0 0 0 10 a2.5 5 0 0 0 0 -10",
};

export function KindIcon({ kind, x, y, red }: { kind: Kind; x: number; y: number; red?: boolean }) {
  return (
    <g transform={`translate(${x},${y})`} aria-hidden>
      <circle r={9} fill={red ? "#d92d20" : "#2f6fb3"} />
      <path d={GLYPHS[kind]} fill="none" stroke="#fff" strokeWidth={1.2} strokeLinecap="round" strokeLinejoin="round" />
    </g>
  );
}

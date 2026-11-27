import { useMemo, useState } from "react";
import type { ModelNode } from "../api";

/** Vista Estructura: el modelo como árbol de contención, igual que el editor de Obeo Designer. */
export default function TreeView({ nodes, red, selected, onSelect }: {
  nodes: ModelNode[];
  red?: Set<string>;
  selected?: string | null;
  onSelect: (id: string) => void;
}) {
  const kids = useMemo(() => {
    const m = new Map<string, ModelNode[]>();
    for (const n of nodes) {
      if (!n.parent) continue;
      if (!m.has(n.parent)) m.set(n.parent, []);
      m.get(n.parent)!.push(n);
    }
    return m;
  }, [nodes]);
  const byId = useMemo(() => new Map(nodes.map((n) => [n.id, n])), [nodes]);
  const root = nodes.find((n) => !n.parent);
  if (!root) return null;
  return (
    <ul className="tree" role="tree">
      <TreeItem node={root} kids={kids} byId={byId} depth={0} red={red} selected={selected} onSelect={onSelect} />
    </ul>
  );
}

/** Nombre visible; los elementos sin nombre (enlaces, reglas) se describen por lo que relacionan. */
function describe(node: ModelNode, byId: Map<string, ModelNode>): string {
  if (node.name) return node.name;
  if (node.attrs.description) return String(node.attrs.description);
  const ends = Object.entries(node.refs)
    .filter(([k]) => k !== "supports" && k !== "previousLink")
    .flatMap(([, ids]) => ids.map((id) => byId.get(id)?.name).filter(Boolean));
  return ends.length ? ends.join(" → ") : "";
}

function TreeItem({ node, kids, byId, depth, red, selected, onSelect }: {
  node: ModelNode; kids: Map<string, ModelNode[]>; byId: Map<string, ModelNode>; depth: number;
  red?: Set<string>; selected?: string | null; onSelect: (id: string) => void;
}) {
  const children = kids.get(node.id) ?? [];
  const [open, setOpen] = useState(depth < 2);
  const label = describe(node, byId);
  return (
    <li role="treeitem" aria-expanded={children.length ? open : undefined}>
      <div
        className={`tree-row ${selected === node.id ? "sel" : ""} ${red?.has(node.id) ? "red" : ""}`}
        style={{ paddingLeft: 8 + depth * 16 }}
        onClick={() => onSelect(node.id)}
      >
        <button
          className="tree-toggle"
          onClick={(e) => { e.stopPropagation(); setOpen(!open); }}
          aria-label={open ? "Contraer" : "Expandir"}
          style={{ visibility: children.length ? "visible" : "hidden" }}
        >
          {open ? "▾" : "▸"}
        </button>
        <span className="tree-cls">{node.cls}</span>
        {label && <span className="tree-name">{label}</span>}
      </div>
      {open && children.length > 0 && (
        <ul role="group">
          {children.map((c) => (
            <TreeItem key={c.id} node={c} kids={kids} byId={byId} depth={depth + 1} red={red} selected={selected} onSelect={onSelect} />
          ))}
        </ul>
      )}
    </li>
  );
}

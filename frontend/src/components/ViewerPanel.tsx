import { useEffect, useMemo, useState } from "react";
import type { ModelNode, Stage, VersionData } from "../api";
import { buildLayout } from "../viewer/layout";
import Diagram, { RED } from "./Diagram";
import TreeView from "./TreeView";

type Tab = "arch" | "tree" | "validation" | "xmi";

interface Frame {
  stage: number; // -1 = modelo final de la versión
  visible: Set<string> | null;
  current: string | null;
  delay: number;
}

export default function ViewerPanel({ version, liveStage, building }: {
  version: VersionData | null;
  liveStage: Stage | null;
  building: boolean;
}) {
  const [tab, setTab] = useState<Tab>("arch");
  const [stageSel, setStageSel] = useState(-1);
  const [frames, setFrames] = useState<Frame[] | null>(null);
  const [frameIdx, setFrameIdx] = useState(0);
  const [selected, setSelected] = useState<string | null>(null);
  const [flow, setFlow] = useState("");

  const stages = version?.stages ?? [];
  useEffect(() => {
    setStageSel(-1);
    setFrames(null);
    setSelected(null);
    setFlow("");
  }, [version?.number]);

  // Reproducción: avanza fotograma por fotograma
  useEffect(() => {
    if (!frames) return;
    if (frameIdx >= frames.length) {
      setFrames(null);
      setStageSel(-1);
      return;
    }
    const t = setTimeout(() => setFrameIdx((i) => i + 1), frames[frameIdx].delay);
    return () => clearTimeout(t);
  }, [frames, frameIdx]);

  const live = building && liveStage ? liveStage : null;
  const frame = frames && frameIdx < frames.length ? frames[frameIdx] : null;
  const stageIndex = frame ? frame.stage : stageSel;
  const shownStage: Stage | null = live ?? (stageIndex >= 0 ? stages[stageIndex] ?? null : null);
  const nodes: ModelNode[] = shownStage?.model.nodes ?? version?.model.nodes ?? [];
  const red = useMemo(() => new Set(shownStage?.new ?? []), [shownStage]);
  const flows = useMemo(() => buildLayout(nodes).flows, [nodes]);
  const byId = useMemo(() => new Map(nodes.map((n) => [n.id, n])), [nodes]);
  const selNode = selected ? byId.get(selected) ?? null : null;

  const play = () => {
    const out: Frame[] = [];
    stages.forEach((s, i) => {
      const isNew = new Set(s.new);
      if (s.linkOrder.some((l) => isNew.has(l))) {
        const acc = new Set(s.linkOrder.filter((l) => !isNew.has(l)));
        out.push({ stage: i, visible: new Set(acc), current: null, delay: 1100 });
        for (const l of s.linkOrder.filter((l) => isNew.has(l))) {
          acc.add(l);
          out.push({ stage: i, visible: new Set(acc), current: l, delay: 650 });
        }
        out.push({ stage: i, visible: null, current: null, delay: 1400 });
      } else {
        out.push({ stage: i, visible: null, current: null, delay: 2000 });
      }
    });
    setSelected(null);
    setFlow("");
    setFrameIdx(0);
    setFrames(out);
  };

  const issues = version?.validation.issues ?? [];
  const hasModel = nodes.length > 0;

  return (
    <section className="panel viewer" aria-label="Visor del modelo">
      <div className="panel-head">
        <h2>Visor del modelo</h2>
      </div>
      <div className="tabs" role="tablist">
        <TabBtn active={tab === "arch"} onClick={() => setTab("arch")}>Arquitectura</TabBtn>
        <TabBtn active={tab === "tree"} onClick={() => setTab("tree")}>Estructura</TabBtn>
        <TabBtn active={tab === "validation"} onClick={() => setTab("validation")}>
          Validación{version ? ` (${version.validation.errors}/${version.validation.warnings})` : ""}
        </TabBtn>
        <TabBtn active={tab === "xmi"} onClick={() => setTab("xmi")}>XMI</TabBtn>
      </div>

      {(live || stages.length > 0) && (tab === "arch" || tab === "tree") && (
        <div className="stagebar" aria-label="Etapas del modelado">
          {live ? (
            <span className="stage-live">
              <span className="dot" /> Construyendo: <strong>{live.title}</strong>
            </span>
          ) : (
            <>
              <span className="stagebar-label">Etapas:</span>
              {stages.map((s, i) => (
                <button key={i} className={`stage-chip ${stageIndex === i ? "on" : ""}`} disabled={!!frames}
                  onClick={() => setStageSel(i)} title={s.note ?? undefined}>
                  {i + 1}. {s.title}
                </button>
              ))}
              <button className={`stage-chip ${stageIndex === -1 ? "on" : ""}`} disabled={!!frames} onClick={() => setStageSel(-1)}>
                Versión {version?.number}
              </button>
              <button className="play" onClick={frames ? () => setFrames(null) : play}>
                {frames ? "■ Detener" : "▶ Reproducir paso a paso"}
              </button>
            </>
          )}
        </div>
      )}

      {!hasModel ? (
        <div className="viewer-empty">
          <p>Aquí se dibujará el modelo cuando el agente lo genere o cuando abra un XMI.</p>
        </div>
      ) : tab === "arch" ? (
        <div className="arch">
          <div className="arch-toolbar">
            <label>
              Flujo:{" "}
              <select className="select light" value={flow} onChange={(e) => setFlow(e.target.value)} disabled={!!frames}>
                <option value="">Todos</option>
                {flows.map((f) => (
                  <option key={f.id} value={f.id}>{f.name}</option>
                ))}
              </select>
            </label>
            <div className="flow-legend">
              {flows.map((f) => (
                <span key={f.id} title={f.name}><i style={{ background: f.color }} />{f.name}</span>
              ))}
              {shownStage && <span className="red-legend"><i style={{ background: RED }} />Nuevo o cambiado en esta etapa</span>}
            </div>
          </div>
          <Diagram
            nodes={nodes}
            red={red}
            visibleLinks={frame?.visible ?? null}
            currentLink={frame?.current ?? null}
            flow={flow}
            selected={selected}
            onSelect={setSelected}
            overlay={shownStage?.note ? <div className="stage-note">{shownStage.note}</div> : null}
          />
          {selNode && <Details node={selNode} byId={byId} onClose={() => setSelected(null)} />}
        </div>
      ) : tab === "tree" ? (
        <div className="tree-wrap">
          <TreeView nodes={nodes} red={red} selected={selected} onSelect={setSelected} />
          {selNode && <Details node={selNode} byId={byId} onClose={() => setSelected(null)} />}
        </div>
      ) : tab === "validation" ? (
        <div className="validation">
          {version && (
            <div className={`validation-head ${version.validation.valid ? "ok" : "bad"}`}>
              {version.validation.valid
                ? "El modelo cumple el metamodelo Monitor-IoT y la revisión de coherencia."
                : `El modelo tiene ${version.validation.errors} errores. Corríjalos antes de usarlo en Obeo Designer.`}
            </div>
          )}
          {issues.length === 0 && <p className="muted">Sin errores ni advertencias.</p>}
          <ul>
            {issues.map((i, k) => (
              <li key={k} className={i.severity}>
                <span className="sev">{i.severity === "error" ? "Error" : "Advertencia"}</span>
                <div>
                  <div>{i.message}</div>
                  {i.element && <div className="muted small">{i.element}</div>}
                  {i.hint && <div className="hint">{i.hint}</div>}
                </div>
              </li>
            ))}
          </ul>
        </div>
      ) : (
        <pre className="xmi">{version?.xmi}</pre>
      )}
    </section>
  );
}

function TabBtn({ active, onClick, children }: { active: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button className={`tab ${active ? "active" : ""}`} role="tab" aria-selected={active} onClick={onClick}>
      {children}
    </button>
  );
}

/** RF-21: datos del elemento seleccionado. */
function Details({ node, byId, onClose }: { node: ModelNode; byId: Map<string, ModelNode>; onClose: () => void }) {
  const attrs = Object.entries(node.attrs).filter(([, v]) => v !== null && v !== "" && v !== undefined);
  const props = [...byId.values()].filter((n) => n.parent === node.id && n.cls === "Property");
  const refName = (id: string) => {
    const n = byId.get(id);
    return n ? n.name || String(n.attrs.description || n.cls) : id;
  };
  return (
    <aside className="details">
      <div className="details-head">
        <div>
          <div className="details-name">{node.name || String(node.attrs.description || "") || "(sin nombre)"}</div>
          <div className="details-cls">{node.cls}</div>
        </div>
        <button className="icon-btn small" onClick={onClose} aria-label="Cerrar detalle">×</button>
      </div>
      <dl>
        {attrs.map(([k, v]) => (
          <div key={k}>
            <dt>{k}</dt>
            <dd>{String(v)}</dd>
          </div>
        ))}
        {props.length > 0 && (
          <div>
            <dt>propiedades</dt>
            <dd>{props.map((p) => (p.attrs.value ? `${p.name} = ${p.attrs.value}` : p.name)).join(", ")}</dd>
          </div>
        )}
        {Object.entries(node.refs).map(([k, ids]) => (
          <div key={k}>
            <dt>{k}</dt>
            <dd>{ids.map(refName).join(", ")}</dd>
          </div>
        ))}
      </dl>
    </aside>
  );
}

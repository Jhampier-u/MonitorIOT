"""Etapas del modelado: una foto del modelo en cada paso del agente, con lo que cambió.

Sirve de retroalimentación visual: el visor dibuja cada etapa y marca en rojo lo que se
agregó o se modificó en ella (entidades, flujos, cada corrección y cada cambio pedido).

Como las referencias por posición cambian al agregar elementos, la comparación entre
etapas usa una "firma" estable de cada elemento (clase, nombre y contenedor; para los
elementos sin nombre, también los elementos que relacionan).
"""
from __future__ import annotations

from .model import Model
from .validator import LINK_ENDS

STAGE_TITLES = {
    "entities": "Entidades y propiedades",
    "flows": "Flujos de datos",
    "fix": "Corrección",
    "change": "Cambio pedido",
    "final": "Modelo final",
}


def make_stage(kind: str, model: Model, previous: dict | None, title: str | None = None,
               note: str | None = None) -> dict:
    model_json = model.to_json()
    nodes = model_json["nodes"]
    new_ids = diff_nodes(previous["model"]["nodes"] if previous else [], nodes)
    return {
        "kind": kind,
        "title": title or STAGE_TITLES.get(kind, kind),
        "note": note,
        "model": model_json,
        "new": new_ids,
        "linkOrder": link_order(nodes),
    }


def diff_nodes(before: list[dict], after: list[dict]) -> list[str]:
    """Ids (de `after`) de los elementos nuevos o con datos distintos respecto de `before`."""
    old_sigs, old_rel = _signatures(before)
    new_sigs, new_rel = _signatures(after)
    out = []
    for sig, n in new_sigs.items():
        prev = old_sigs.get(sig)
        if prev is None or _attrs(prev) != _attrs(n) or old_rel[sig] != new_rel[sig]:
            out.append(n["id"])
    return out


def link_order(nodes: list[dict]) -> list[str]:
    """Enlaces en el orden en que viaja el dato: flujo por flujo, siguiendo previousLink."""
    by_id = {n["id"]: n for n in nodes}
    flows = [n for n in nodes if n["cls"] == "DataFlow"]
    order: list[str] = []
    for f in flows:
        links = [l for l in f["refs"].get("isSupported", []) if l in by_id]
        done: set[str] = set()

        def visit(lid: str) -> None:
            if lid in done:
                return
            done.add(lid)
            for p in by_id[lid]["refs"].get("previousLink", []):
                if p in links:
                    visit(p)
            order.append(lid)

        for lid in links:
            visit(lid)
    for n in nodes:  # enlaces que no pertenecen a ningún flujo, al final
        if n["cls"] in LINK_ENDS and n["id"] not in order:
            order.append(n["id"])
    return order


def _signatures(nodes: list[dict]) -> tuple[dict[str, dict], dict[str, list[str]]]:
    """Firma estable de cada elemento y sus relaciones expresadas con firmas."""
    by_id = {n["id"]: n for n in nodes}
    cache: dict[str, str] = {}

    def base(nid: str | None) -> str:
        if nid is None:
            return ""
        if nid not in cache:
            n = by_id[nid]
            label = n["name"] or str(n["attrs"].get("description") or "")
            cache[nid] = f"{n['cls']}:{label}<{base(n['parent'])}"
        return cache[nid]

    out: dict[str, dict] = {}
    rels: dict[str, list[str]] = {}
    for n in nodes:
        sig = base(n["id"])
        rel = sorted(f"{k}={base(t)}" for k, ts in n["refs"].items() for t in ts if t in by_id)
        if not n["name"]:
            # sin nombre (enlaces, reglas...): se identifica por lo que relaciona
            sig += "{" + ";".join(r for r in rel if not r.startswith("previousLink=")) + "}"
        while sig in out:
            sig += "'"
        out[sig] = n
        rels[sig] = rel
    return out, rels


def _attrs(n: dict) -> dict:
    return {k: v for k, v in n["attrs"].items() if k != "id"}

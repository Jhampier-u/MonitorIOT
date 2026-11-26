"""Convierte un modelo en la especificación JSON que entiende el agente (inverso de builder.py).

Sirve para pedir cambios por chat sobre un modelo ya generado o sobre un XMI abierto
(RF-14, RF-23): el agente recibe el modelo actual en el mismo formato en que lo escribe.

De cada relación de doble sentido se escribe un solo lado; el generador completa el otro.
"""
from __future__ import annotations

import re

from .metamodel import EFeature, Metamodel
from .model import MObject, Model

# Clases cuyo lado de las relaciones bidireccionales se escribe (el del "conector").
_OWNER_FIRST = ("Link", "DataMappingRule", "Property", "IoTSystem")


def export_spec(model: Model) -> dict:
    mm = model.mm
    referenced = _referenced_objects(model)
    keys = _assign_keys(model, referenced)

    def node(obj: MObject, declared: str | None) -> dict:
        out: dict = {}
        if declared is None or obj.cls != declared:
            out["eClass"] = obj.cls
        if obj in keys:
            out["key"] = keys[obj]
        for f in mm.all_features(obj.cls):
            if f.kind == "attribute":
                if f.name in obj.attrs and obj.attrs[f.name] is not None:
                    out[f.name] = obj.attrs[f.name]
            elif f.containment:
                children = obj.get_refs(f.name)
                if children:
                    out[f.name] = [node(c, f.type) for c in children]
            elif _writes_side(mm, f):
                targets = [keys[t] for t in obj.get_refs(f.name) if t in keys]
                if targets:
                    out[f.name] = targets if f.many else targets[0]
        return out

    spec = node(model.root, None)
    spec.pop("eClass", None)
    return spec


def _writes_side(mm: Metamodel, f: EFeature) -> bool:
    if not f.opposite:
        return True
    opp_owner = f.type
    mine = any(mm.is_subtype(f.owner, c) for c in _OWNER_FIRST)
    theirs = any(mm.is_subtype(opp_owner, c) for c in _OWNER_FIRST)
    if mine != theirs:
        return mine
    return (f.owner, f.name) < (opp_owner, f.opposite)


def _referenced_objects(model: Model) -> set[MObject]:
    mm = model.mm
    out: set[MObject] = set()
    for obj in model.walk():
        for f in mm.all_features(obj.cls):
            if f.kind == "reference" and not f.containment:
                out.update(obj.get_refs(f.name))
                if obj.get_refs(f.name) and f.opposite:
                    out.add(obj)  # el otro lado lo nombrará
    return out


def _assign_keys(model: Model, needed: set[MObject]) -> dict[MObject, str]:
    keys: dict[MObject, str] = {}
    used: set[str] = set()
    counters: dict[str, int] = {}
    for obj in model.walk():
        if obj not in needed:
            continue
        base = _camel(obj.name) if obj.attrs.get("name") else ""
        if not base:
            counters[obj.cls] = counters.get(obj.cls, 0) + 1
            base = f"{obj.cls[0].lower()}{obj.cls[1:]}{counters[obj.cls]}"
        if obj.cls in ("DataTable", "DataColumn", "Property", "PropertyTemplate", "Service", "Topic", "API", "Application"):
            base = f"{base}{obj.cls}" if obj.cls not in ("DataColumn", "Property") else base
        if obj.cls == "DataColumn" and obj.container is not None:
            base = f"{_camel(obj.container.name)}.{base}"
        if obj.cls == "Property" and obj.container is not None:
            base = f"{_camel(obj.container.name)}.{base}"
        key, n = base, 2
        while key in used:
            key, n = f"{base}{n}", n + 1
        used.add(key)
        keys[obj] = key
    return keys


def _camel(text: str) -> str:
    parts = [p for p in re.split(r"[^A-Za-z0-9]+", text.strip()) if p]
    if not parts:
        return ""
    first = parts[0][0].lower() + parts[0][1:]
    return first + "".join(p[0].upper() + p[1:] for p in parts[1:])

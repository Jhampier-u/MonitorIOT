"""Agente Monitor-IoT: atiende los mensajes del chat y avanza por el workflow (RF-16).

Cada acción produce eventos que la interfaz recibe en tiempo real:
  {"type": "step", "id": 2, "status": "running" | "completed" | "error", "detail": {...}}
  {"type": "message", "role": "assistant", "content": "..."}
  {"type": "version", "version": {...}}
  {"type": "error", "message": "...", "retryable": bool}

Workflow (ERS, Figura 2):
  1. Entender el caso           -> decide si preguntar, generar, modificar o responder (RF-04, RF-05)
  2. Identificar (actividad 1)   -> elementos del caso (RF-07)
  3. Modelar entidades (act. 2)  -> primera parte de la especificación JSON (RF-08)
  4. Modelar flujos (act. 3)     -> flujos, reglas de mapeo y cadena de enlaces (RF-09)
  5. Validar y corregir          -> validador independiente; los errores vuelven al agente (RF-11 a RF-13)
  6. Entregar el resultado       -> XMI, versión nueva y resumen (RF-10, RF-15)

El agente nunca escribe el XMI: entrega una especificación JSON y el programa la convierte
(respuesta al riesgo R002).
"""
from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path
from typing import AsyncIterator

from ..builder import SpecError, build_model
from ..documents import MAX_CHARS_FOR_AGENT
from ..exporter import export_spec
from ..issues import Issue
from ..metamodel import get_metamodel
from ..model import Model
from ..sessions import Session
from ..stages import make_stage
from ..summary import describe_summary, summarize_model
from ..validator import validate
from ..xmi import read_xmi, write_xmi
from . import prompts
from .jsonutil import AgentFormatError, extract_json
from .llm import LLMClient, LLMError

EXAMPLES_DIR = Path(__file__).resolve().parent.parent / "knowledge" / "examples"
STEP_PAUSE = 0.35  # solo para el caso de ejemplo, que no espera al modelo de lenguaje
MAX_FIX_ATTEMPTS = 3
HISTORY_MESSAGES = 30

DEMO_REPLY = """Estoy en **modo demostración**: todavía no hay conexión con GLM 4.6 (falta configurar `GLM_API_KEY`).

Mientras tanto puede:
- Escribir **ejemplo** para cargar el caso del artículo de Monitor-IoT (adulto mayor que vive solo) y ver cómo se genera, valida y dibuja el modelo.
- Usar el botón **+** para abrir un XMI existente (.MonitorIoT o .xmi) y revisar su validación en el visor.

Su mensaje quedó guardado en la conversación."""

EXAMPLE_WORDS = re.compile(r"\b(ejemplo|demo|demostraci[oó]n|adulto mayor)\b", re.IGNORECASE)


class AgentFailure(Exception):
    """Fallo que se muestra al usuario; la conversación se conserva y se puede reintentar (RNF-13)."""

    def __init__(self, message: str, retryable: bool = True):
        super().__init__(message)
        self.retryable = retryable


def step(sid: int, status: str, detail: dict | None = None, error: str | None = None) -> dict:
    return {"type": "step", "id": sid, "status": status, "detail": detail, "error": error}


class MonitorIoTAgent:
    def __init__(self, llm: LLMClient | None):
        self.llm = llm

    @property
    def mode(self) -> str:
        return "glm" if self.llm else "demo"

    # ------------------------------------------------------------ entrada
    async def handle_message(self, session: Session, text: str, generate: bool = False,
                             retry: bool = False) -> AsyncIterator[dict]:
        if not retry:
            session.messages.append({"role": "user", "content": text})
        if self.llm is None:
            async for ev in self._demo(session, text):
                yield ev
            return

        session.reset_steps()
        yield _apply(session, step(1, "running"))
        try:
            decision = await self._ask_json(session, prompts.DECIDE)
        except AgentFailure as e:
            yield _apply(session, step(1, "error", error=str(e)))
            yield {"type": "error", "message": str(e), "retryable": e.retryable}
            return

        action = str(decision.get("action", "answer"))
        if generate:
            action = "generate"
        if action == "modify" and not session.versions:
            action = "generate"
        questions = _strings(decision.get("questions"))
        assumptions = _strings(decision.get("assumptions"))
        _remember(session, assumptions)
        interp = _interpretation(decision.get("interpretation"))
        items = dict(interp)
        items.update({k: v for k, v in (("Preguntas", questions), ("Supuestos", assumptions)) if v})
        yield _apply(session, step(1, "completed", {
            "text": decision.get("understanding") or "Caso interpretado.",
            "items": items,
        }))
        if interp and action != "answer":
            yield _say(session, _interpretation_text(decision.get("understanding"), interp), kind="interpretation")

        reply = str(decision.get("reply") or "").strip()
        if action in ("ask", "answer"):
            if questions and not all(q[:20] in reply for q in questions):
                reply = (reply + "\n\n" if reply else "") + "\n".join(f"- {q}" for q in questions)
            yield _say(session, reply or "¿Podría darme más detalles de su caso?")
            return

        if reply:
            yield _say(session, reply)
        try:
            if action == "modify":
                async for ev in self._modify(session):
                    yield ev
            else:
                async for ev in self._generate(session):
                    yield ev
        except AgentFailure as e:
            for s in session.steps:
                if s["status"] == "running":
                    yield _apply(session, step(s["id"], "error", s["detail"], str(e)))
            yield {"type": "error", "message": str(e), "retryable": e.retryable}

    # ------------------------------------------------------- generación
    async def _generate(self, session: Session) -> AsyncIterator[dict]:
        yield _apply(session, step(2, "running"))
        ident = await self._ask_json(session, prompts.IDENTIFY)
        _remember(session, _strings(ident.get("assumptions")))
        flows = ident.get("dataFlows") if isinstance(ident.get("dataFlows"), list) else []
        entities = _strings(ident.get("physicalEntities"))
        yield _apply(session, step(2, "completed", {
            "headline": f"{len(entities)} entidades físicas · {len(flows)} flujos",
            "items": {
                "Sistema": _strings([ident.get("system")]) + _strings(ident.get("subsystems")),
                "Entidades físicas": entities,
                "Edge": _strings(ident.get("edge")),
                "Fog": _strings(ident.get("fog")),
                "Cloud": _strings(ident.get("cloud")),
                "Redes": _strings(ident.get("networks")),
                "Propiedades": _strings(ident.get("properties")),
                "Flujos de datos": [str(f.get("name", f)) if isinstance(f, dict) else str(f) for f in flows],
            },
        }))
        identified = "IDENTIFIED ELEMENTS (activity 1):\n" + json.dumps(ident, ensure_ascii=False)

        yield _apply(session, step(3, "running"))
        ent = await self._ask_json(session, prompts.ENTITIES, identified)
        partial = ent.get("spec") if isinstance(ent.get("spec"), dict) else ent
        partial = {k: v for k, v in partial.items() if k not in ("containsDataFlow", "containsLink")}
        stages: list[dict] = []
        yield _apply(session, step(3, "completed", _partial_detail(partial)))
        ev = _stage(stages, "entities", partial)
        if ev:
            yield ev

        yield _apply(session, step(4, "running"))
        fl = await self._ask_json(session, prompts.FLOWS,
                                  identified + "\n\nPARTIAL SPECIFICATION:\n" + json.dumps(partial, ensure_ascii=False))
        spec = {**partial,
                "containsDataFlow": _list(fl.get("containsDataFlow")),
                "containsLink": _list(fl.get("containsLink"))}
        yield _apply(session, step(4, "completed", {
            "headline": f"{len(spec['containsDataFlow'])} flujos · {len(spec['containsLink'])} enlaces",
            "items": {"Flujos": [str(f.get("description", "Flujo")) for f in spec["containsDataFlow"] if isinstance(f, dict)]},
        }))
        ev = _stage(stages, "flows", spec)
        if ev:
            yield ev

        async for ev in self._validate_and_deliver(session, spec, "Modelo generado por el agente", [], stages):
            yield ev

    async def _modify(self, session: Session) -> AsyncIterator[dict]:
        latest = session.versions[-1]
        current, _ = read_xmi(latest.xmi, get_metamodel())
        current_spec = export_spec(current)
        for sid in (2, 3, 4):
            yield _apply(session, step(sid, "running" if sid == 2 else "pending",
                                       {"text": f"Aplicando el cambio sobre la versión {latest.number}."} if sid == 2 else None))
        res = await self._ask_json(session, prompts.MODIFY,
                                   "CURRENT MODEL SPECIFICATION (version %d):\n%s" % (latest.number, json.dumps(current_spec, ensure_ascii=False)))
        spec = res.get("spec") if isinstance(res.get("spec"), dict) else None
        if spec is None:
            raise AgentFailure("El agente no devolvió el modelo modificado. Puede reintentar.")
        changes = _strings(res.get("changes"))
        _remember(session, _strings(res.get("assumptions")))
        detail = {"headline": f"{len(changes)} cambios sobre la versión {latest.number}", "items": {"Cambios": changes}}
        yield _apply(session, step(2, "completed", detail))
        yield _apply(session, step(3, "completed", {"text": "Entidades y propiedades actualizadas."}))
        yield _apply(session, step(4, "completed", {"text": "Flujos de datos actualizados."}))
        stages: list[dict] = []
        ev = _stage(stages, "change", spec, previous={"model": latest.model_json},
                    note=f"Diferencias respecto de la versión {latest.number}")
        if ev:
            yield ev
        last_user = next((m["content"] for m in reversed(session.messages) if m["role"] == "user"), "")
        label = "Cambio: " + (last_user[:40] + ("…" if len(last_user) > 40 else ""))
        async for ev in self._validate_and_deliver(session, spec, label, changes, stages):
            yield ev

    # ------------------------------------------------ validar y entregar
    async def _validate_and_deliver(self, session: Session, spec: dict, label: str,
                                    changes: list[str], stages: list[dict]) -> AsyncIterator[dict]:
        yield _apply(session, step(5, "running"))
        fixes: list[str] = []
        model, errors = check_spec(spec)
        attempt = 0
        while errors and attempt < MAX_FIX_ATTEMPTS:
            attempt += 1
            yield _apply(session, step(5, "running", {
                "headline": f"Corrigiendo {len(errors)} errores (intento {attempt} de {MAX_FIX_ATTEMPTS})",
                "items": {"Errores encontrados": [e.message for e in errors[:10]]},
            }))
            res = await self._ask_json(
                session, prompts.FIX,
                "SPECIFICATION:\n" + json.dumps(spec, ensure_ascii=False)
                + "\n\nVALIDATOR ERRORS:\n" + "\n".join(f"- [{e.code}] {e.message} ({e.element or ''})" for e in errors[:40]),
                with_case=False,
            )
            if isinstance(res.get("spec"), dict):
                spec = res["spec"]
            if res.get("explanation"):
                fixes.append(str(res["explanation"]))
            model, errors = check_spec(spec)
            ev = _stage(stages, "fix", spec, title=f"Corrección {attempt}",
                        note=str(res.get("explanation") or "") or None)
            if ev:
                yield ev

        if model is None:
            msg = "No logré construir un modelo válido."
            yield _apply(session, step(5, "error", {"items": {"Errores": [e.message for e in errors[:10]]}}, msg))
            yield _say(session, msg + " Estos son los problemas que quedaron:\n"
                       + "\n".join(f"- {e.message}" for e in errors[:8])
                       + "\n\nPuede darme más detalles del caso o pedirme que lo intente de nuevo.")
            return

        version = session.add_version(model, "agent", label, stages=stages)
        val = version.validation
        headline = (f"Modelo válido · {val['warnings']} advertencias" if val["valid"]
                    else f"Quedan {val['errors']} errores")
        detail = {"headline": headline + (f" · {attempt} correcciones" if attempt else "")}
        if fixes:
            detail["items"] = {"Correcciones": fixes}
        if val["valid"]:
            yield _apply(session, step(5, "completed", detail))
        else:
            yield _apply(session, step(5, "error", detail, "El modelo no pasó la validación."))

        yield _apply(session, step(6, "running"))
        yield _apply(session, step(6, "completed", {"headline": f"Versión {version.number} lista para descargar"}))
        yield {"type": "version", "version": {"number": version.number}}
        yield _say(session, _final_message(session, version, changes))

    # ------------------------------------------------- modelo de lenguaje
    async def _ask_json(self, session: Session, task: str, extra: str = "", with_case: bool = True) -> dict:
        parts = [case_context(session)] if with_case else []
        if extra:
            parts.append(extra)
        parts.append(task)
        messages = [{"role": "system", "content": prompts.system_prompt()},
                    {"role": "user", "content": "\n\n".join(parts)}]
        for attempt in range(2):
            try:
                raw = await self.llm.chat(messages, json_mode=True)
            except LLMError as e:
                raise AgentFailure(str(e)) from e
            try:
                return extract_json(raw)
            except AgentFormatError:
                if attempt == 1:
                    raise AgentFailure("El modelo de lenguaje no respondió en el formato esperado. Puede reintentar.")
                messages += [{"role": "assistant", "content": raw[:4000]},
                             {"role": "user", "content": "Your answer was not a valid JSON object. Answer again with ONLY the JSON object."}]
        raise AssertionError("unreachable")

    # -------------------------------------------------- caso de ejemplo
    async def _demo(self, session: Session, text: str) -> AsyncIterator[dict]:
        if EXAMPLE_WORDS.search(text):
            async for ev in self.run_example(session):
                yield ev
            return
        session.reset_steps()
        yield _apply(session, step(1, "running"))
        await asyncio.sleep(STEP_PAUSE)
        yield _apply(session, step(1, "completed", {"text": "Modo demostración: sin conexión con GLM 4.6."}))
        yield _say(session, DEMO_REPLY)

    async def run_example(self, session: Session, name: str = "emergency_case") -> AsyncIterator[dict]:
        """Recorre el workflow completo con un caso de la base de conocimiento, sin modelo de lenguaje."""
        spec = json.loads((EXAMPLES_DIR / f"{name}.json").read_text(encoding="utf-8"))
        description = (EXAMPLES_DIR / f"{name}.txt").read_text(encoding="utf-8").strip()
        session.reset_steps()
        session.messages.append({"role": "user", "content": description, "kind": "example"})
        yield {"type": "message", "role": "user", "content": description, "kind": "example"}

        yield _apply(session, step(1, "running"))
        await asyncio.sleep(STEP_PAUSE)
        interp_file = EXAMPLES_DIR / f"{name}.interp.json"
        interp = _interpretation(json.loads(interp_file.read_text(encoding="utf-8"))) if interp_file.exists() else {}
        understanding = "Caso ilustrativo del artículo de Monitor-IoT (Apéndice C de la ERS)."
        yield _apply(session, step(1, "completed", {"text": understanding, "items": interp}))
        if interp:
            yield _say(session, _interpretation_text(understanding, interp), kind="interpretation")

        yield _apply(session, step(2, "running"))
        await asyncio.sleep(STEP_PAUSE)
        try:
            model = build_model(spec, get_metamodel())
        except SpecError as e:
            yield _apply(session, step(2, "error", {"issues": [i.to_dict() for i in e.issues]}, "La especificación del modelo tiene errores."))
            yield {"type": "error", "message": "No se pudo construir el modelo del ejemplo.", "retryable": False}
            return
        s = summarize_model(model)
        yield _apply(session, step(2, "completed", {
            "headline": f"{len(s['physicalEntities'])} entidades físicas · {len(s['flows'])} flujos",
            "items": {
                "Sistemas": s["systems"],
                "Entidades físicas": s["physicalEntities"],
                "Flujos de datos": [f["description"] for f in s["flows"]],
            },
        }))

        stages: list[dict] = []
        yield _apply(session, step(3, "running"))
        await asyncio.sleep(STEP_PAUSE)
        yield _apply(session, step(3, "completed", _summary_detail(s)))
        yield _stage(stages, "entities", {k: v for k, v in spec.items() if k not in ("containsDataFlow", "containsLink")})

        yield _apply(session, step(4, "running"))
        await asyncio.sleep(STEP_PAUSE)
        yield _apply(session, step(4, "completed", _flows_detail(s)))
        yield _stage(stages, "flows", spec)

        yield _apply(session, step(5, "running"))
        await asyncio.sleep(STEP_PAUSE)
        version = session.add_version(model, "example", "Caso de ejemplo", stages=stages)
        val = version.validation
        if val["valid"]:
            yield _apply(session, step(5, "completed", {"headline": f"Modelo válido · {val['warnings']} advertencias"}))
        else:
            yield _apply(session, step(5, "error", {"headline": f"{val['errors']} errores"}, "El modelo no pasó la validación."))

        yield _apply(session, step(6, "running"))
        await asyncio.sleep(STEP_PAUSE)
        yield _apply(session, step(6, "completed", {"headline": f"Versión {version.number} lista para descargar"}))
        yield {"type": "version", "version": {"number": version.number}}
        yield _say(session, "Generé el modelo del caso de ejemplo y lo validé contra el metamodelo Monitor-IoT.\n\n"
                   + describe_summary(version.summary))


# ===================================================================== apoyo
def check_spec(spec: dict) -> tuple[Model | None, list[Issue]]:
    """Construye y valida una especificación tal como se entregará (escrita y releída como XMI)."""
    mm = get_metamodel()
    try:
        model = build_model(spec, mm)
    except SpecError as e:
        return None, e.issues
    delivered, read_issues = read_xmi(write_xmi(model), mm)
    errors = [i for i in read_issues + validate(delivered) if i.severity == "error"]
    return model, errors


def case_context(session: Session) -> str:
    """Todo lo que el agente sabe del caso: conversación, documentos y modelo actual (RF-06)."""
    parts = ["CONVERSATION WITH THE USER (oldest first):"]
    for m in session.messages[-HISTORY_MESSAGES:]:
        if m["role"] == "user":
            parts.append(f"User: {m['content']}")
        elif m["role"] == "assistant":
            content = m["content"]
            parts.append(f"Assistant: {content[:1500]}{'…' if len(content) > 1500 else ''}")
        else:
            parts.append(f"[{m['content']}]")
    if session.documents:
        parts.append("\nDOCUMENTS UPLOADED BY THE USER:")
        for d in session.documents:
            text = d["text"]
            cut = "\n[…document truncated…]" if len(text) > MAX_CHARS_FOR_AGENT else ""
            parts.append(f"--- {d['name']} ---\n{text[:MAX_CHARS_FOR_AGENT]}{cut}")
    if session.versions:
        v = session.versions[-1]
        state = "valid" if v.validation["valid"] else f"INVALID ({v.validation['errors']} errors)"
        parts.append(f"\nCURRENT MODEL: version {v.number}, {state}.\n{describe_summary(v.summary)}")
    else:
        parts.append("\nCURRENT MODEL: none yet.")
    if session.assumptions:
        parts.append("\nASSUMPTIONS ALREADY MADE:\n" + "\n".join(f"- {a}" for a in session.assumptions))
    return "\n".join(parts)


def _final_message(session: Session, version, changes: list[str]) -> str:
    val = version.validation
    lines = []
    if val["valid"]:
        lines.append(f"Listo: la **versión {version.number}** del modelo pasó la validación contra el metamodelo Monitor-IoT.")
    else:
        lines.append(f"Generé la **versión {version.number}**, pero **no pasó la validación** ({val['errors']} errores). "
                     "Revise la pestaña Validación; puede pedirme que lo corrija o darme más detalles.")
    if changes:
        lines += ["", "**Cambios aplicados**"] + [f"- {c}" for c in changes]
    lines += ["", describe_summary(version.summary)]
    if session.assumptions:
        lines += ["", "**Supuestos que tomé** (puede pedirme que cambie cualquiera)"] + [f"- {a}" for a in session.assumptions[-8:]]
    if any(n["cls"] == "DataBase" and (n["attrs"].get("user") or n["attrs"].get("password"))
           for n in version.model_json["nodes"]):
        lines += ["", "Nota: el XMI incluye usuario y contraseña de las bases de datos. Usé valores de ejemplo; "
                  "no escriba credenciales reales en el modelo."]
    return "\n".join(lines)


def _partial_detail(partial: dict) -> dict:
    try:
        return _summary_detail(summarize_model(build_model(partial, get_metamodel())))
    except SpecError as e:
        return {"headline": "Modelo parcial con errores; se corregirán en el paso 5",
                "items": {"Errores": [i.message for i in e.issues[:6]]}}


def _summary_detail(s: dict) -> dict:
    r = s["resources"]
    return {
        "headline": f"{sum(len(v) for v in s['layers'].values())} nodos · {s['properties']} propiedades",
        "items": {
            "Edge": s["layers"]["edge"], "Fog": s["layers"]["fog"], "Cloud": s["layers"]["cloud"],
            "Bases de datos": r["databases"], "Servicios": r["services"], "Tópicos": r["topics"],
            "Redes": s["networks"], "Categorías": s["categories"],
        },
    }


def _flows_detail(s: dict) -> dict:
    return {
        "headline": f"{len(s['flows'])} flujos · {s['links']} enlaces",
        "items": {f["description"]: [
            "agregación" if f["type"] == "DataAggregationFlow" else "recolección",
            "síncrono" if f["communication"] == "Synchronous" else "asíncrono",
            f"cada {f['every']}", f"{f['links']} enlaces", f"{f['rules']} reglas de mapeo",
        ] for f in s["flows"]},
    }


def _strings(value) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(v).strip() for v in value if v is not None and str(v).strip()]


def _list(value) -> list:
    return value if isinstance(value, list) else []


def _remember(session: Session, assumptions: list[str]) -> None:
    for a in assumptions:
        if a not in session.assumptions:
            session.assumptions.append(a)


def _apply(session: Session, ev: dict) -> dict:
    for s in session.steps:
        if s["id"] == ev["id"]:
            s.update(status=ev["status"], detail=ev["detail"], error=ev["error"])
    return ev


def _say(session: Session, content: str, kind: str | None = None) -> dict:
    msg = {"role": "assistant", "content": content}
    if kind:
        msg["kind"] = kind
    session.messages.append(msg)
    return {"type": "message", **msg}


INTERPRETATION_LABELS = {
    "objetivo": "Objetivo",
    "monitoreo": "Qué se monitorea",
    "dispositivos": "Dispositivos y nodos",
    "comunicacion": "Comunicación",
    "almacenamiento": "Almacenamiento",
    "frecuencias": "Frecuencias",
    "faltantes": "Información que falta",
}


def _interpretation(raw) -> dict[str, list[str]]:
    """Interpretación del caso en secciones con etiquetas en español (solo las que tienen contenido)."""
    if not isinstance(raw, dict):
        return {}
    out = {}
    for key, label in INTERPRETATION_LABELS.items():
        value = raw.get(key)
        items = _strings(value) if isinstance(value, list) else _strings([value])
        if items:
            out[label] = items
    return out


def _interpretation_text(understanding, interp: dict[str, list[str]]) -> str:
    lines = ["**Así interpreté su caso**"]
    if understanding:
        lines.append(str(understanding))
    for label, items in interp.items():
        lines.append(f"- **{label}:** " + "; ".join(items))
    return "\n".join(lines)


def _stage(stages: list[dict], kind: str, spec: dict, title: str | None = None,
           note: str | None = None, previous: dict | None = None) -> dict | None:
    """Registra la foto del modelo en una etapa y devuelve el evento para la interfaz.
    Si la especificación todavía no se puede construir, la etapa se omite."""
    try:
        model = build_model(spec, get_metamodel())
    except SpecError:
        return None
    prev = previous if previous is not None else (stages[-1] if stages else None)
    stage = make_stage(kind, model, prev, title, note)
    stage["index"] = len(stages)
    stages.append(stage)
    return {"type": "stage", "stage": stage}

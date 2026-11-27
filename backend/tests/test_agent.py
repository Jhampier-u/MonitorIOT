"""Pruebas del agente con un modelo de lenguaje simulado que responde según la tarea pedida."""
import asyncio
import copy
import io
import json
from pathlib import Path

import pytest

from app.agent.agent import MonitorIoTAgent
from app.agent.jsonutil import AgentFormatError, extract_json
from app.agent.llm import LLMError
from app.builder import build_model
from app.documents import DocumentError, extract_text
from app.exporter import export_spec
from app.metamodel import get_metamodel
from app.sessions import SessionStore
from app.validator import validate
from app.xmi import read_xmi

EXAMPLE = json.loads((Path(__file__).resolve().parent.parent / "app" / "knowledge" / "examples" / "emergency_case.json")
                     .read_text(encoding="utf-8"))
FLOW_KEYS = ("containsDataFlow", "containsLink")


def partial_spec():
    return {k: v for k, v in copy.deepcopy(EXAMPLE).items() if k not in FLOW_KEYS}


def flows_part():
    return {k: copy.deepcopy(EXAMPLE[k]) for k in FLOW_KEYS}


class FakeLLM:
    """Responde según la tarea; `script` permite cambiar la respuesta de una tarea concreta."""

    name = "fake-glm"

    def __init__(self, **script):
        self.script = script
        self.calls: list[str] = []
        self.prompts: list[str] = []

    async def chat(self, messages, temperature=0.3, json_mode=False):
        prompt = messages[-1]["content"]
        task = next(t for t in ("DECIDE", "IDENTIFY", "ENTITIES", "FLOWS", "FIX", "MODIFY", "RETRY")
                    if _marker(t) in prompt)
        self.calls.append(task)
        self.prompts.append(prompt)
        answer = self.script.get(task)
        if isinstance(answer, list):  # respuestas sucesivas
            answer = answer.pop(0) if answer else None
        if isinstance(answer, Exception):
            raise answer
        if answer is not None:
            return answer if isinstance(answer, str) else json.dumps(answer)
        return json.dumps(DEFAULTS[task]())


def _marker(task):
    return {
        "DECIDE": "TASK: decide the next action",
        "IDENTIFY": "TASK: Activity 1",
        "ENTITIES": "TASK: Activity 2",
        "FLOWS": "TASK: Activity 3",
        "FIX": "TASK: the specification below has errors",
        "MODIFY": "TASK: apply the change",
        "RETRY": "Your answer was not a valid JSON object",
    }[task]


DEFAULTS = {
    "DECIDE": lambda: {"action": "generate", "reply": "Entendido, voy a modelar su caso.",
                       "questions": [], "assumptions": ["Los datos se guardan en PostgreSQL"],
                       "understanding": "Monitoreo de un adulto mayor."},
    "IDENTIFY": lambda: {"system": "Emergency", "subsystems": ["HealthCare"], "physicalEntities": ["House", "Bedroom"],
                         "edge": ["RaspberryPi3 : IoTGateway"], "fog": ["HPProliantMicroserver : FogNode"],
                         "cloud": ["GoogleCloud : CloudNode"], "networks": ["LAN"], "properties": ["Bedroom.temperature"],
                         "dataFlows": [{"name": "House environment"}], "assumptions": []},
    "ENTITIES": lambda: {"spec": partial_spec()},
    "FLOWS": flows_part,
    "FIX": lambda: {"spec": copy.deepcopy(EXAMPLE), "explanation": "Encadené los enlaces del flujo."},
    "MODIFY": lambda: {"spec": copy.deepcopy(EXAMPLE), "changes": ["Sin cambios"], "assumptions": []},
    "RETRY": lambda: DEFAULTS["DECIDE"](),
}


def run(agent, session, text, **kw):
    async def collect():
        return [ev async for ev in agent.handle_message(session, text, **kw)]
    return asyncio.run(collect())


@pytest.fixture
def session():
    return SessionStore().create()


def test_asks_when_information_is_missing(session):
    llm = FakeLLM(DECIDE={"action": "ask", "reply": "Necesito algunos datos.",
                          "questions": ["¿Cada cuánto se envían los datos?"], "assumptions": [], "understanding": "x"})
    events = run(MonitorIoTAgent(llm), session, "Quiero monitorear mi casa")
    assert llm.calls == ["DECIDE"]
    assert not session.versions
    assert "¿Cada cuánto se envían los datos?" in session.messages[-1]["content"]
    assert session.steps[0]["status"] == "completed" and session.steps[1]["status"] == "pending"
    assert events[0]["type"] == "step" and events[0]["status"] == "running"  # RNF-01: primer paso inmediato


def test_generates_a_valid_model_following_the_workflow(session):
    llm = FakeLLM()
    events = run(MonitorIoTAgent(llm), session, "Monitorear a un adulto mayor...")
    assert llm.calls == ["DECIDE", "IDENTIFY", "ENTITIES", "FLOWS"]
    assert [s["status"] for s in session.steps] == ["completed"] * 6
    assert len(session.versions) == 1 and session.versions[0].validation["valid"]
    assert session.versions[0].source == "agent"
    assert any(e["type"] == "version" for e in events)
    final = session.messages[-1]["content"]
    assert "Supuestos que tomé" in final and "Los datos se guardan en PostgreSQL" in final
    assert "contraseña" in final  # RNF-16: aviso de credenciales escritas en el XMI


def test_validation_errors_go_back_to_the_agent(session):
    broken = flows_part()
    for link in broken["containsLink"]:
        link.pop("previousLink", None)  # cadenas cortadas
    llm = FakeLLM(FLOWS=broken)
    events = run(MonitorIoTAgent(llm), session, "Genera el modelo")
    assert llm.calls.count("FIX") == 1
    assert session.versions[-1].validation["valid"]
    running5 = [e for e in events if e.get("id") == 5 and e["status"] == "running" and e["detail"]]
    assert "Corrigiendo" in running5[0]["detail"]["headline"]


def test_gives_up_after_three_corrections_and_explains(session):
    broken = flows_part()
    for link in broken["containsLink"]:
        link.pop("previousLink", None)
    still_broken = {**partial_spec(), **broken}
    llm = FakeLLM(FLOWS=broken, FIX=[{"spec": still_broken}] * 3)
    run(MonitorIoTAgent(llm), session, "Genera el modelo")
    assert llm.calls.count("FIX") == 3
    v = session.versions[-1]
    assert not v.validation["valid"]
    assert session.steps[4]["status"] == "error"
    assert "no pasó la validación" in session.messages[-1]["content"]


def test_modifies_the_current_model(session):
    agent = MonitorIoTAgent(FakeLLM())
    run(agent, session, "Genera el modelo")
    changed = copy.deepcopy(EXAMPLE)
    changed["containsDataFlow"][0]["flowExecutionTimeInterval"] = 5
    agent.llm = FakeLLM(DECIDE={"action": "modify", "reply": "Cambio la frecuencia.", "questions": [], "assumptions": []},
                        MODIFY={"spec": changed, "changes": ["Frecuencia del ambiente: cada 5 minutos"]})
    run(agent, session, "Que el ambiente se mida cada 5 minutos")
    assert agent.llm.calls == ["DECIDE", "MODIFY"]
    assert len(session.versions) == 2 and session.versions[1].validation["valid"]
    assert session.versions[1].label.startswith("Cambio:")
    flows = session.versions[1].summary["flows"]
    assert flows[0]["every"] == "5 Minute"
    # el agente recibió el modelo actual exportado como especificación
    modify_prompt = agent.llm.prompts[1]
    assert "CURRENT MODEL SPECIFICATION (version 1)" in modify_prompt
    assert '"name": "TemperatureSensor"' in modify_prompt


def test_llm_failure_keeps_conversation_and_allows_retry(session):
    agent = MonitorIoTAgent(FakeLLM(DECIDE=LLMError("GLM no responde. Puede reintentar.")))
    events = run(agent, session, "Mi caso IoT")
    assert events[-1] == {"type": "error", "message": "GLM no responde. Puede reintentar.", "retryable": True}
    assert session.steps[0]["status"] == "error"
    assert session.messages[-1] == {"role": "user", "content": "Mi caso IoT"}
    agent.llm = FakeLLM()
    run(agent, session, "Mi caso IoT", retry=True)
    assert [m["content"] for m in session.messages if m["role"] == "user"] == ["Mi caso IoT"]
    assert session.versions


def test_recovers_from_a_non_json_answer(session):
    llm = FakeLLM(DECIDE=["Claro, aquí tiene mi análisis sin JSON"])
    run(MonitorIoTAgent(llm), session, "Genera")
    assert llm.calls[:2] == ["DECIDE", "RETRY"]
    assert session.versions


def test_generate_button_forces_generation(session):
    llm = FakeLLM(DECIDE={"action": "ask", "reply": "¿Dónde se guardan los datos?", "questions": [], "assumptions": []})
    run(MonitorIoTAgent(llm), session, "Genera el modelo", generate=True)
    assert "IDENTIFY" in llm.calls and session.versions


def test_documents_are_part_of_the_context(session):
    session.documents.append({"id": "d1", "name": "caso.txt", "chars": 20, "text": "Greenhouse with soil sensors"})
    llm = FakeLLM()
    captured = []
    original = llm.chat

    async def spy(messages, **kw):
        captured.append(messages[-1]["content"])
        return await original(messages, **kw)

    llm.chat = spy
    run(MonitorIoTAgent(llm), session, "Usa el documento")
    assert "Greenhouse with soil sensors" in captured[0] and "caso.txt" in captured[0]


def test_extract_json_variants():
    assert extract_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert extract_json('Respuesta: {"a": {"b": "}"}} fin') == {"a": {"b": "}"}}
    with pytest.raises(AgentFormatError):
        extract_json("sin json")


def test_exporter_round_trip_keeps_the_model():
    mm = get_metamodel()
    model = build_model(copy.deepcopy(EXAMPLE), mm)
    again = build_model(export_spec(model), mm)
    assert validate(again) == []
    assert model.stats() == again.stats()


def test_document_extraction():
    assert "hola" in extract_text("caso.txt", "hola caso IoT".encode("utf-8"))
    import docx
    d = docx.Document()
    d.add_paragraph("A greenhouse with humidity sensors")
    buf = io.BytesIO()
    d.save(buf)
    assert "greenhouse" in extract_text("caso.docx", buf.getvalue())
    with pytest.raises(DocumentError):
        extract_text("caso.pdf", b"no es un pdf")
    with pytest.raises(DocumentError):
        extract_text("foto.png", b"x")


def test_uploaded_xmi_can_be_modified(session):
    mm = get_metamodel()
    D = Path("C:/MONITOR IOT/MONITOR IOT/MONITOR IOT/workspace/org.eclipse.tesismetamodelo.design/ModeloP.MonitorIoT")
    if not D.exists():
        pytest.skip("modelo original no disponible")
    model, issues = read_xmi(D.read_bytes(), mm)
    session.add_version(model, "upload", "ModeloP", issues)
    spec = export_spec(read_xmi(session.versions[-1].xmi, mm)[0])
    agent = MonitorIoTAgent(FakeLLM(DECIDE={"action": "modify", "reply": "ok", "questions": [], "assumptions": []},
                                    MODIFY={"spec": spec, "changes": ["Ninguno"]}))
    run(agent, session, "Corrige el modelo")
    assert len(session.versions) == 2


# ------------------------------------------------- etapas e interpretación
def _names(stage, ids):
    by_id = {n["id"]: n for n in stage["model"]["nodes"]}
    return {f'{by_id[i]["cls"]}:{by_id[i]["name"] or by_id[i]["attrs"].get("description") or ""}' for i in ids}


def test_stages_mark_what_each_step_adds(session):
    run(MonitorIoTAgent(FakeLLM()), session, "Genera el modelo")
    stages = session.versions[-1].stages
    assert [s["kind"] for s in stages] == ["entities", "flows"]
    entities, flows = stages
    assert len(entities["new"]) == len(entities["model"]["nodes"])  # todo es nuevo en la primera etapa
    added = _names(flows, flows["new"])
    assert "DataFlow:Heart rate data collection" in added
    assert "PhysicalEntity:House" not in added  # lo que no cambió no se marca
    assert "Sensor:TemperatureSensor" in added  # ahora forma parte de un flujo
    links = {n["id"] for n in flows["model"]["nodes"] if n["cls"].startswith("Link")}
    assert links <= set(flows["new"]) and set(flows["linkOrder"]) == links


def test_link_order_follows_the_data(session):
    run(MonitorIoTAgent(FakeLLM()), session, "Genera el modelo")
    flows = session.versions[-1].stages[-1]
    by_id = {n["id"]: n for n in flows["model"]["nodes"]}
    order = flows["linkOrder"]
    for i, lid in enumerate(order):
        for prev in by_id[lid]["refs"].get("previousLink", []):
            assert order.index(prev) < i


def test_correction_and_change_stages(session):
    broken = flows_part()
    for link in broken["containsLink"]:
        link.pop("previousLink", None)
    agent = MonitorIoTAgent(FakeLLM(FLOWS=broken))
    run(agent, session, "Genera el modelo")
    fix = session.versions[-1].stages[-1]
    assert fix["kind"] == "fix" and fix["title"] == "Corrección 1"
    assert all(_names(fix, [i]).pop().startswith("Link") for i in fix["new"])  # la corrección tocó solo enlaces

    changed = copy.deepcopy(EXAMPLE)
    changed["containsDataFlow"][0]["flowExecutionTimeInterval"] = 5
    agent.llm = FakeLLM(DECIDE={"action": "modify", "reply": "ok", "questions": [], "assumptions": []},
                        MODIFY={"spec": changed, "changes": ["cada 5 minutos"]})
    run(agent, session, "Cada 5 minutos")
    change = session.versions[-1].stages[0]
    assert change["kind"] == "change"
    assert _names(change, change["new"]) == {"DataFlow:House environment data collection"}


def test_interpretation_is_shown(session):
    llm = FakeLLM(DECIDE={"action": "ask", "reply": "¿Dónde se guardan los datos?", "questions": [], "assumptions": [],
                          "understanding": "Monitoreo de una bodega.",
                          "interpretation": {"objetivo": "Cuidar vacunas", "monitoreo": ["Bodega: temperatura"],
                                             "faltantes": ["Lugar de almacenamiento"]}})
    run(MonitorIoTAgent(llm), session, "Bodega de vacunas")
    card = next(m for m in session.messages if m.get("kind") == "interpretation")
    assert "**Objetivo:** Cuidar vacunas" in card["content"] and "Información que falta" in card["content"]
    assert session.steps[0]["title"] == "Interpretar el caso"
    assert session.steps[0]["detail"]["items"]["Qué se monitorea"] == ["Bodega: temperatura"]

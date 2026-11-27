"""Especialización del agente: instrucciones, conocimiento del metamodelo y casos de ejemplo (RF-27, RF-28).

La técnica elegida es "instrucciones con ejemplos" (in-context learning): no requiere ajuste fino
de GLM 4.6 y se actualiza sin rehacer el sistema (RNF-17):
- la referencia del metamodelo se genera desde tesismetamodelo.ecore cada vez que arranca;
- los casos de ejemplo son los archivos de knowledge/examples (descripción .txt + modelo .json).
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from ..metamodel import Metamodel, get_metamodel

EXAMPLES_DIR = Path(__file__).resolve().parent.parent / "knowledge" / "examples"


def metamodel_reference(mm: Metamodel) -> str:
    """Resumen compacto del metamodelo: cada clase concreta con todos sus datos y relaciones."""
    lines = ["ENUMERATIONS (use exactly these literals):"]
    for e in mm.enums.values():
        lines.append(f"- {e.name}: {' | '.join(e.literals)} (default {e.default})")
    lines.append("")
    lines.append("CLASSES (only concrete classes can be instantiated; inherited features included):")
    for name, ec in mm.classes.items():
        if ec.abstract:
            continue
        supers = mm.all_supertypes(name)
        head = f"* {name}" + (f" (is a {', '.join(supers)})" if supers else "")
        lines.append(head)
        attrs, contains, refs = [], [], []
        for f in mm.all_features(name):
            card = "[*]" if f.many else ""
            req = " REQUIRED" if f.lower > 0 else ""
            if f.kind == "attribute":
                default = mm.default_value(f)
                d = f"={default}" if default not in (None, 0, False) else ""
                attrs.append(f"{f.name}:{f.type}{d}")
            elif f.containment:
                options = mm.concrete_subtypes(f.type)
                opt = f" one of {'/'.join(options)}" if options != [f.type] else ""
                contains.append(f"{f.name} -> {f.type}{card}{opt}{req}")
            else:
                opp = f" (inverse {f.type}.{f.opposite})" if f.opposite else ""
                refs.append(f"{f.name} -> {f.type}{card}{opp}{req}")
        if attrs:
            lines.append(f"    attributes: {', '.join(attrs)}")
        if contains:
            lines.append(f"    contains: {'; '.join(contains)}")
        if refs:
            lines.append(f"    references: {'; '.join(refs)}")
    return "\n".join(lines)


GUIDELINES = """\
MONITOR-IOT DESIGN PROCESS (Erazo-Garzon et al., IEEE Access 2022)
Activity 1 - Identify: the IoT system and subsystems, physical entities (places, objects, people), computing nodes
per layer (edge: sensors, actuators, tags, gateways; fog: local servers; cloud: cloud nodes) with their resources,
networks and protocols, the properties to monitor and the data flows.
Activity 2 - Model subsystems, entities and properties: entity hierarchy, nodes and resources, networks with
protocols, entity categories with property templates, and properties (Telemetry, State or Metadata).
Activity 3 - Model data flows: type (DataCollectionFlow or DataAggregationFlow), communication (Synchronous or
Asynchronous), frequency (flowExecutionTimeInterval + unitOfTime), data mapping rules and the ordered chain of links.

MODELLING RULES (follow them strictly)
1. Root containsEntity holds the top-level PhysicalEntity objects, every CloudNode and every Network.
   FogNode, IoTGateway, Sensor, Actuator and Tag go inside the PhysicalEntity where they are physically located
   (containsComputingNode). A HumanUser is a PhysicalEntity (e.g. inside a House) and can contain the devices it wears.
2. A monitored property (temperature of a room, heart rate of a person) is a Property of the monitored
   PhysicalEntity, not of the sensor. Device or node metadata (serial number, CPU load) belongs to the device/node.
3. EVERY Property needs isBasedOn -> a PropertyTemplate defined inside an EntityCategory (containsEntityCategory).
   Group the entities with the category (EntityCategory.groups). Templates carry propertyType, dataType and
   isMeasured -> MeasurementUnit (containsMeasurementUnit) when the property has a unit.
4. Each Sensor/Actuator/Tag is controlled by a gateway: IoTGateway.controls -> device. The gateway holds one API per
   device (with ReturnVariables that return the PropertyTemplate) and an Application that reads the APIs.
5. Fog and cloud nodes hold resources: DataBase (containsDataTable -> DataTable -> composedOfDataColumn, at least one
   column per table; add a MetaData column of dataType Date for the timestamp), Middleware with Services
   (REST endpoints with method and Parameters), Broker with Topics (Topic.incluyes -> the transported Properties),
   NetworkInterface (connects -> Network).
6. Networks contain their Protocols (HTTP, MQTT, PostgreSQL...). Middleware/Broker usesProtocol, DataBase usesProtocol.
7. Data flows (only DataCollectionFlow and DataAggregationFlow are in scope):
   - Synchronous collection chain: LinkAPIToIoTDevice -> LinkAppToAPI -> LinkAppToService -> LinkServiceToDataTable(type Insert).
   - Asynchronous collection chain: LinkAPIToIoTDevice -> LinkAppToAPI -> LinkAppToTopic(type Push)
     -> LinkServiceToTopic(type Pull) -> LinkServiceToDataTable(type Insert).
   - Aggregation chain: LinkServiceToDataTable(type Select, source table) -> LinkServiceToDataTable(type Insert, target table).
   - Every link has supports -> its DataFlow and previousLink -> the link(s) right before it (none for the first ones).
     Consecutive links must share an element. Each flow ends in exactly one LinkServiceToDataTable Insert.
   - Collection flows contain PropertyToDataColumn rules (relatesSpecificProperty -> Property, relatesColumn ->
     DataColumn) for every monitored property. Aggregation flows contain DataColumnToDataColumn rules with
     aggregationOperation (Count, Sum, Mean, Minimum, Maximum, StandardDeviation, Variance).
8. Names and descriptions in ENGLISH, CamelCase names without spaces (TemperatureSensor, HouseEnvironment).
9. Database credentials: never invent real credentials; use example_user / example_password.
10. Use exact metamodel names, even odd ones: incluyes, hasLinkServiceToDatable, linkService.

SPECIFICATION FORMAT (how you write a model)
The model is a JSON tree that mirrors containment. Each object:
- "eClass": the concrete class (may be omitted only when it equals the declared type of the containment);
- "key": optional unique identifier, needed when other objects reference it;
- attributes by their metamodel name with plain JSON values (numbers for EInt, true/false for EBoolean);
- containment features as lists of child objects;
- non-containment references as a key or a list of keys.
For bidirectional references (those with an inverse) write ONE side only; the program completes the other side.
Do not write ids or positional references (//@...): the program computes them.
"""


@lru_cache
def examples() -> list[tuple[str, dict]]:
    out = []
    for spec_file in sorted(EXAMPLES_DIR.glob("*.json")):
        txt = spec_file.with_suffix(".txt")
        if txt.exists():
            out.append((txt.read_text(encoding="utf-8").strip(), json.loads(spec_file.read_text(encoding="utf-8"))))
    return out


@lru_cache
def system_prompt() -> str:
    mm = get_metamodel()
    parts = [
        "You are the Monitor-IoT Assistant, an expert in the Monitor-IoT domain-specific language for modelling "
        "IoT monitoring architectures across the edge, fog and cloud layers. You turn a user's description of an IoT "
        "case into a Monitor-IoT model.",
        "The user interface is in Spanish: every text you address to the user (fields named reply, questions, "
        "assumptions, explanation) MUST be in Spanish, short and simple. Model content (names, descriptions) MUST be in English.",
        "Always answer with ONE JSON object and nothing else.",
        GUIDELINES,
        "METAMODEL REFERENCE (generated from tesismetamodelo.ecore)\n" + metamodel_reference(mm),
    ]
    for i, (desc, spec) in enumerate(examples(), 1):
        parts.append(
            f"EXAMPLE CASE {i}\nDescription:\n{desc}\nCorrect model specification:\n"
            + json.dumps(spec, ensure_ascii=False, separators=(",", ":"))
        )
    return "\n\n".join(parts)


# ---------------------------------------------------------------- tareas
DECIDE = """\
TASK: decide the next action for the latest user message.
- "ask": important information is missing to model the case (for example how often data is sent, where it is
  stored, how devices communicate). Ask at most 3 concrete questions in "questions".
- "generate": there is enough information to build a NEW model (or the user asked to generate it). For details the
  user did not give, choose reasonable values and list them in "assumptions".
- "modify": a model already exists and the user asks for a change to it (add a sensor, change a frequency...).
- "answer": the user asks a general question or says something that needs no modelling.
If the user explicitly asks to generate the model, choose "generate" (or "modify" if they ask for a change).
Also INTERPRET the case (in Spanish, short items) so the user can check that you understood it:
objetivo (goal of the monitoring), monitoreo (what entities and properties are monitored), dispositivos
(devices and nodes per layer: edge, fog, cloud), comunicacion (how data travels: protocols, synchronous or
asynchronous), almacenamiento (where data is stored), frecuencias (how often each flow runs) and faltantes
(information still missing). Leave a list empty when the case says nothing about it.
Return: {"action": "ask|generate|modify|answer", "reply": "<message for the user in Spanish>",
"questions": ["..."], "assumptions": ["<Spanish: dato supuesto y valor elegido>"],
"understanding": "<Spanish: one-paragraph summary of the case as you understand it>",
"interpretation": {"objetivo": "...", "monitoreo": ["..."], "dispositivos": ["..."], "comunicacion": ["..."],
"almacenamiento": ["..."], "frecuencias": ["..."], "faltantes": ["..."]}}"""

IDENTIFY = """\
TASK: Activity 1 - identify the elements of the case. Do not write the model yet.
Return: {"system": "<IoTSystem name>", "subsystems": ["..."], "physicalEntities": ["Name (place/object/person)"],
"edge": ["Name : Class"], "fog": ["Name : Class"], "cloud": ["Name : Class"], "resources": ["Name : Class on Node"],
"networks": ["Name (technology, protocols)"], "properties": ["entity.property (Telemetry|State|Metadata, unit)"],
"dataFlows": [{"name": "...", "type": "DataCollectionFlow|DataAggregationFlow",
"communication": "Synchronous|Asynchronous", "every": "<number> <unitOfTime>", "path": "element -> element -> table"}],
"assumptions": ["<Spanish>"]}"""

ENTITIES = """\
TASK: Activity 2 - write the first part of the model specification using the identified elements: model name,
description and author, containsIoTSystem (with subsystems and isComposedOf), containsMeasurementUnit,
containsEntityCategory (with property templates and groups) and containsEntity (physical entities with their
properties, nodes, resources, tables and columns, services, brokers and topics, APIs, applications, network
interfaces, and the networks with their protocols). Give a "key" to every object a data flow will need
(devices, APIs, applications, services, topics, tables, columns, properties).
Do NOT write containsDataFlow or containsLink yet.
Return: {"spec": {<partial specification>}}"""

FLOWS = """\
TASK: Activity 3 - write the data flows for the partial specification below. Use only keys that exist in it.
Return: {"containsDataFlow": [...], "containsLink": [...]}
Each DataFlow has key, description, dataFlowType, communicationType, flowExecutionTimeInterval, unitOfTime and
containsDataMappingRule. Each link has eClass, supports, previousLink (except the first ones), both ends and type
where it applies."""

FIX = """\
TASK: the specification below has errors reported by the Monitor-IoT validator. Correct ALL of them and keep
everything else unchanged. Return the COMPLETE corrected specification.
Return: {"spec": {<complete specification>}, "explanation": "<Spanish: what you corrected>"}"""

MODIFY = """\
TASK: apply the change requested by the user to the current model specification below. Keep every element that
the user did not ask to change (same keys, names and values), and keep the model valid: new properties need
templates, new devices need a gateway, API, application and links, and new monitored data must reach a table
through a complete data flow. Return the COMPLETE updated specification.
Return: {"spec": {<complete specification>}, "changes": ["<Spanish: change made>"],
"assumptions": ["<Spanish>"]}"""

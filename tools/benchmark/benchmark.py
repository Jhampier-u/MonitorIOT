"""Comparación de modelos de lenguaje para el agente Monitor-IoT (RF-29, RNF-22).

Ejecuta el agente completo (interpretar → identificar → entidades → flujos → validar y corregir)
sobre los casos de prueba de backend/app/knowledge/test_cases, que son distintos de los casos de
ejemplo usados para especializar al agente. Por cada modelo y caso registra:
  - si el XMI final es válido, cuántos errores tenía antes de corregir y cuántas correcciones hizo;
  - cuántos flujos y dispositivos modeló frente a los esperados;
  - tiempo total, número de llamadas y fallos del modelo.

Uso (desde la raíz del repositorio):
  python tools/benchmark/benchmark.py ollama:glm4:9b ollama:qwen3:8b ...
  python tools/benchmark/benchmark.py openai:glm-4.6        (usa GLM_API_KEY / GLM_BASE_URL del entorno)
Los resultados se agregan a docs/benchmark/resultados.json y se resumen en docs/benchmark/resultados.md.
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.agent.agent import MonitorIoTAgent, check_spec  # noqa: E402
from app.agent.llm import LLMError, OllamaClient, OpenAICompatibleClient  # noqa: E402
from app.sessions import SessionStore  # noqa: E402

CASES = ROOT / "backend" / "app" / "knowledge" / "test_cases"
OUT = ROOT / "docs" / "benchmark"


class CountingLLM:
    """Envuelve el cliente para contar llamadas, tiempo y fallos."""

    def __init__(self, inner):
        self.inner = inner
        self.name = inner.name
        self.calls = 0
        self.failures = 0
        self.seconds = 0.0

    async def chat(self, messages, temperature=0.3, json_mode=False):
        self.calls += 1
        t = time.time()
        try:
            return await self.inner.chat(messages, temperature=temperature, json_mode=json_mode)
        except LLMError:
            self.failures += 1
            raise
        finally:
            self.seconds += time.time() - t


def make_client(spec: str):
    provider, model = spec.split(":", 1)
    if provider == "ollama":
        think = False if model.startswith("qwen3") else None
        return OllamaClient(model, num_ctx=int(os.getenv("OLLAMA_NUM_CTX", "32768")), timeout=1800, think=think)
    return OpenAICompatibleClient(os.environ["GLM_API_KEY"], os.getenv("GLM_BASE_URL", "https://api.z.ai/api/paas/v4"), model)


async def run_case(spec: str, case: str, expected: dict) -> dict:
    llm = CountingLLM(make_client(spec))
    agent = MonitorIoTAgent(llm)
    session = SessionStore().create()
    text = (CASES / f"{case}.txt").read_text(encoding="utf-8").strip()
    first_errors = None
    fixes = 0
    error_msg = None
    t0 = time.time()
    async for ev in agent.handle_message(session, text, generate=True):
        if ev["type"] == "step" and ev["id"] == 5 and ev["status"] == "running" and ev["detail"]:
            fixes += 1
            if first_errors is None:
                first_errors = len(ev["detail"]["items"]["Errores encontrados"])
        if ev["type"] == "error":
            error_msg = ev["message"]
    result = {
        "model": spec, "case": case, "seconds": round(time.time() - t0, 1),
        "llm_calls": llm.calls, "llm_failures": llm.failures, "error": error_msg,
        "built": bool(session.versions), "valid": False, "first_errors": first_errors or 0,
        "fix_attempts": fixes, "final_errors": None, "flows": 0, "aggregation": 0, "devices": 0,
        "expected": expected,
    }
    if session.versions:
        v = session.versions[-1]
        s = v.summary
        result.update(
            valid=v.validation["valid"],
            final_errors=v.validation["errors"],
            warnings=v.validation["warnings"],
            flows=len(s["flows"]),
            aggregation=sum(1 for f in s["flows"] if f["type"] == "DataAggregationFlow"),
            devices=sum(1 for n in v.model_json["nodes"] if n["cls"] in ("Sensor", "Actuator", "Tag")),
            elements=s["elements"],
        )
    return result


def write_report(results: list[dict]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "resultados.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = [
        "# Resultados de la comparación de modelos",
        "",
        "Generado por `tools/benchmark/benchmark.py`. Cada fila es una ejecución completa del agente.",
        "",
        "| Modelo | Caso | XMI válido | Errores antes de corregir | Correcciones | Flujos (esperados) | Dispositivos (esperados) | Llamadas | Tiempo |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in results:
        e = r["expected"]
        status = "✅" if r["valid"] else ("❌ no se pudo construir" if not r["built"] else f"❌ {r['final_errors']} errores")
        if r["error"] and not r["built"]:
            status = f"❌ {r['error'][:60]}"
        lines.append(
            f"| {r['model']} | {r['case']} | {status} | {r['first_errors']} | {r['fix_attempts']} | "
            f"{r['flows']} ({e['flows']}) | {r['devices']} ({e['devices']}) | {r['llm_calls']} | {r['seconds'] / 60:.1f} min |"
        )
    lines += ["", "## Resumen por modelo", "", "| Modelo | XMI válidos | Tiempo promedio | Correcciones promedio |", "|---|---|---|---|"]
    for model in dict.fromkeys(r["model"] for r in results):
        rs = [r for r in results if r["model"] == model]
        ok = sum(r["valid"] for r in rs)
        lines.append(f"| {model} | {ok}/{len(rs)} ({100 * ok / len(rs):.0f} %) | "
                     f"{sum(r['seconds'] for r in rs) / len(rs) / 60:.1f} min | {sum(r['fix_attempts'] for r in rs) / len(rs):.1f} |")
    (OUT / "resultados.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


async def main(models: list[str]) -> None:
    expected = json.loads((CASES / "expected.json").read_text(encoding="utf-8"))
    path = OUT / "resultados.json"
    results = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    for model in models:
        for case in expected:
            if any(r["model"] == model and r["case"] == case for r in results):
                continue  # ya medido
            print(f"→ {model} / {case}", flush=True)
            r = await run_case(model, case, expected[case])
            print(f"  válido={r['valid']} correcciones={r['fix_attempts']} tiempo={r['seconds']}s error={r['error']}", flush=True)
            results.append(r)
            write_report(results)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:]))

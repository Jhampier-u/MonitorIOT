"""Servidor que imita la API de GLM 4.6 (POST /chat/completions) para probar el agente sin clave.

Responde con el modelo de lenguaje simulado de las pruebas (backend/tests/test_agent.py): siempre
modela el caso del adulto mayor. Si el último mensaje del usuario es corto, primero hace preguntas.
NO es un agente real: sirve para probar la interfaz, el workflow y la tubería de validación.

Uso (desde la raíz del repositorio):
    python -m uvicorn mock_glm:app --app-dir tools/mock-glm --port 8099
y en backend/.env:
    GLM_API_KEY=simulado
    GLM_BASE_URL=http://127.0.0.1:8099
    GLM_MODEL=glm-4.6-simulado
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from fastapi import FastAPI, Request  # noqa: E402
from tests.test_agent import FakeLLM  # noqa: E402

app = FastAPI(title="GLM simulado")


@app.post("/chat/completions")
async def completions(req: Request):
    body = await req.json()
    prompt = body["messages"][-1]["content"]
    script = {}
    if "TASK: decide" in prompt:
        last_user = prompt.split("User: ")[-1].split("\n")[0]
        if len(last_user) < 60 and "Genera" not in last_user:
            script["DECIDE"] = {
                "action": "ask",
                "reply": "Para modelar su caso necesito dos datos:",
                "questions": ["¿Cada cuánto deben enviar datos los sensores?",
                              "¿Dónde quiere guardar los datos: en un servidor local o en la nube?"],
                "assumptions": [],
                "understanding": "Caso aún incompleto.",
            }
    await asyncio.sleep(1.0)  # simula la latencia del modelo
    content = await FakeLLM(**script).chat(body["messages"])
    return {"choices": [{"message": {"role": "assistant", "content": content}}]}

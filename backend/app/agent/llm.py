"""Capa intermedia hacia el modelo de lenguaje (respuesta a los riesgos R001 y R011).

El agente solo conoce la interfaz `LLMClient`. Hay dos implementaciones:
- `OpenAICompatibleClient`: GLM en Z.ai, OpenRouter o cualquier API compatible con OpenAI.
- `OllamaClient`: modelos abiertos que corren en la propia máquina con Ollama (GLM-4 9B, Qwen...).
Cambiar de proveedor o de modelo es cuestión de configurar variables de entorno, sin tocar el agente.
"""
from __future__ import annotations

import os
from typing import Protocol

import httpx


class LLMError(Exception):
    """Fallo del modelo de lenguaje; el mensaje es apto para mostrarse al usuario (RNF-13)."""


class LLMClient(Protocol):
    name: str

    async def chat(self, messages: list[dict], temperature: float = 0.3, json_mode: bool = False) -> str: ...


class OpenAICompatibleClient:
    def __init__(self, api_key: str, base_url: str, model: str, timeout: float = 300.0,
                 max_tokens: int = 32000, thinking: str | None = None):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.name = model
        self.timeout = timeout
        self.max_tokens = max_tokens
        self.thinking = thinking  # "enabled" | "disabled" | None (valor por defecto del proveedor)

    async def chat(self, messages: list[dict], temperature: float = 0.3, json_mode: bool = False) -> str:
        body: dict = {"model": self.model, "messages": messages, "temperature": temperature,
                      "max_tokens": self.max_tokens}
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        if self.thinking:
            body["thinking"] = {"type": self.thinking}
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                r = await client.post(
                    f"{self.base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {self.api_key}"},
                    json=body,
                )
        except httpx.TimeoutException as e:
            raise LLMError("El modelo de lenguaje tardó demasiado en responder. Puede reintentar.") from e
        except httpx.HTTPError as e:
            raise LLMError("No se pudo conectar con el modelo de lenguaje. Revise la conexión y reintente.") from e
        if r.status_code == 401:
            raise LLMError("La clave de acceso a GLM 4.6 no es válida. Revise GLM_API_KEY en el archivo .env.")
        if r.status_code == 429:
            raise LLMError("Se alcanzó el límite de uso del modelo de lenguaje. Espere un momento y reintente.")
        if r.status_code >= 400:
            raise LLMError(f"El modelo de lenguaje devolvió un error ({r.status_code}): {r.text[:200]}. Puede reintentar.")
        try:
            content = r.json()["choices"][0]["message"]["content"]
            if not content:
                raise LLMError("El modelo de lenguaje devolvió una respuesta vacía. Puede reintentar.")
            return content
        except (KeyError, IndexError, ValueError) as e:
            raise LLMError("La respuesta del modelo de lenguaje no tiene el formato esperado.") from e


class OllamaClient:
    """Modelo local servido por Ollama (API nativa, que permite fijar el tamaño de contexto)."""

    def __init__(self, model: str, base_url: str = "http://127.0.0.1:11434", num_ctx: int = 32768,
                 timeout: float = 900.0, think: bool | None = None):
        self.model = model
        self.name = model
        self.base_url = base_url.rstrip("/")
        self.num_ctx = num_ctx
        self.timeout = timeout
        self.think = think  # solo para modelos con razonamiento (qwen3...); None = no enviar

    async def chat(self, messages: list[dict], temperature: float = 0.3, json_mode: bool = False) -> str:
        body: dict = {"model": self.model, "messages": messages, "stream": False,
                      "options": {"temperature": temperature, "num_ctx": self.num_ctx}}
        if json_mode:
            body["format"] = "json"
        if self.think is not None:
            body["think"] = self.think
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                r = await client.post(f"{self.base_url}/api/chat", json=body)
        except httpx.TimeoutException as e:
            raise LLMError("El modelo local tardó demasiado en responder. Puede reintentar.") from e
        except httpx.HTTPError as e:
            raise LLMError("No se pudo conectar con Ollama. Verifique que esté abierto y reintente.") from e
        if r.status_code >= 400:
            raise LLMError(f"Ollama devolvió un error ({r.status_code}): {r.text[:200]}")
        content = (r.json().get("message") or {}).get("content", "")
        if not content:
            raise LLMError("El modelo local devolvió una respuesta vacía. Puede reintentar.")
        return content


def get_llm_client() -> LLMClient | None:
    """Devuelve el cliente configurado, o None si no hay ninguno (modo demostración)."""
    if os.getenv("LLM_PROVIDER", "").strip().lower() == "ollama":
        think = os.getenv("OLLAMA_THINK", "").strip().lower()
        return OllamaClient(
            model=os.getenv("OLLAMA_MODEL", "glm4:9b"),
            base_url=os.getenv("OLLAMA_URL", "http://127.0.0.1:11434"),
            num_ctx=int(os.getenv("OLLAMA_NUM_CTX", "32768")),
            timeout=float(os.getenv("OLLAMA_TIMEOUT", "900")),
            think=None if not think else think == "true",
        )
    key = os.getenv("GLM_API_KEY", "").strip()
    if not key:
        return None
    return OpenAICompatibleClient(
        api_key=key,
        base_url=os.getenv("GLM_BASE_URL", "https://api.z.ai/api/paas/v4"),
        model=os.getenv("GLM_MODEL", "glm-4.6"),
        timeout=float(os.getenv("GLM_TIMEOUT", "300")),
        max_tokens=int(os.getenv("GLM_MAX_TOKENS", "32000")),
        thinking=os.getenv("GLM_THINKING", "").strip() or None,
    )

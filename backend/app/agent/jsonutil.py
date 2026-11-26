"""Extrae el objeto JSON de la respuesta de un modelo de lenguaje."""
from __future__ import annotations

import json
import re


class AgentFormatError(ValueError):
    pass


_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL)


def extract_json(text: str) -> dict:
    """Acepta JSON puro, dentro de un bloque ```json``` o rodeado de texto."""
    candidates = [m.group(1) for m in _FENCE.finditer(text)] + [text]
    for cand in candidates:
        start = cand.find("{")
        while start != -1:
            end = _matching_brace(cand, start)
            if end is None:
                break
            try:
                value = json.loads(cand[start : end + 1])
                if isinstance(value, dict):
                    return value
            except json.JSONDecodeError:
                pass
            start = cand.find("{", start + 1)
    raise AgentFormatError("La respuesta del modelo de lenguaje no contiene un JSON válido.")


def _matching_brace(s: str, start: int) -> int | None:
    depth = 0
    in_str = False
    esc = False
    for i in range(start, len(s)):
        c = s[i]
        if in_str:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                in_str = False
        elif c == '"':
            in_str = True
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return i
    return None

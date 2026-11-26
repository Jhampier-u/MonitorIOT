"""Extracción de texto de los documentos del caso: PDF, DOCX y TXT (RF-02, RF-03)."""
from __future__ import annotations

import io
from pathlib import Path

SUPPORTED = {".pdf", ".docx", ".txt"}
MAX_DOCUMENTS = 10  # RNF-04
MAX_BYTES = 20 * 1024 * 1024  # RNF-04
MAX_CHARS_FOR_AGENT = 40_000  # por documento, para no desbordar el contexto del modelo


class DocumentError(ValueError):
    """El documento no se pudo leer; el mensaje es apto para el usuario."""


def extract_text(filename: str, data: bytes) -> str:
    ext = Path(filename).suffix.lower()
    if ext not in SUPPORTED:
        raise DocumentError(f"'{filename}' no es PDF, DOCX ni TXT.")
    try:
        if ext == ".pdf":
            text = _pdf(data)
        elif ext == ".docx":
            text = _docx(data)
        else:
            text = _txt(data)
    except DocumentError:
        raise
    except Exception as e:  # archivos dañados o protegidos
        raise DocumentError(f"No se pudo leer '{filename}'. Puede estar dañado o protegido con contraseña.") from e
    text = "\n".join(line.rstrip() for line in text.splitlines()).strip()
    if not text:
        raise DocumentError(
            f"'{filename}' no contiene texto que se pueda extraer (por ejemplo, un PDF escaneado como imagen)."
        )
    return text


def _pdf(data: bytes) -> str:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    if reader.is_encrypted:
        raise DocumentError("El PDF está protegido con contraseña.")
    return "\n\n".join(page.extract_text() or "" for page in reader.pages)


def _docx(data: bytes) -> str:
    import docx

    doc = docx.Document(io.BytesIO(data))
    parts = [p.text for p in doc.paragraphs]
    for table in doc.tables:
        for row in table.rows:
            parts.append(" | ".join(cell.text.strip() for cell in row.cells))
    return "\n".join(parts)


def _txt(data: bytes) -> str:
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    raise DocumentError("No se reconoce la codificación del archivo de texto.")

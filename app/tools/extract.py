"""Extracción de texto de entregas (PDF, DOCX, TXT, MD) para Quiz Wooclap."""

from __future__ import annotations

import io
from typing import Any


def extraer_texto(nombre: str, data: bytes) -> str:
    """Extrae texto de un archivo subido.

    Soporta: .pdf, .docx, .doc, .txt, .md
    """
    ext = (nombre.rsplit(".", 1)[-1] if "." in nombre else "").lower()

    if ext in ("txt", "md"):
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError:
            return data.decode("utf-8", errors="replace")

    if ext == "pdf":
        return _extraer_pdf(data)

    if ext in ("docx", "doc"):
        return _extraer_docx(data)

    raise ValueError(f"Formato no soportado: .{ext}")


def _extraer_pdf(data: bytes) -> str:
    try:
        import fitz  # PyMuPDF
    except ImportError:
        try:
            import pdfplumber
        except ImportError:
            raise ValueError("No se pudo extraer texto del PDF: falta PyMuPDF o pdfplumber")
        texto = ""
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            for pagina in pdf.pages:
                t = pagina.extract_text()
                if t:
                    texto += t + "\n"
        return texto.strip()

    texto = ""
    with fitz.open(stream=data, filetype="pdf") as doc:
        for pagina in doc:
            texto += pagina.get_text() + "\n"
    return texto.strip()


def _extraer_docx(data: bytes) -> str:
    try:
        from docx import Document
    except ImportError:
        raise ValueError("No se pudo extraer texto del DOCX: falta python-docx")
    doc = Document(io.BytesIO(data))
    partes = [p.text for p in doc.paragraphs if p.text.strip()]
    for tabla in doc.tables:
        for fila in tabla.rows:
            celdas = [c.text.strip() for c in fila.cells]
            if any(celdas):
                partes.append("\t".join(celdas))
    return "\n".join(partes).strip()

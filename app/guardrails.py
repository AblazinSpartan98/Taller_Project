"""Guardrails de entrada y medición (diseno-agente.md §4). Sin red y sin dependencias."""
from __future__ import annotations

import datetime
import json
import re
import unicodedata
from pathlib import Path

RUTA_USO = Path(__file__).resolve().parents[1] / "logs" / "uso.jsonl"
# G-13: solo estos campos llegan al log; nunca texto, número de control ni token.
CAMPOS_USO = ("modo", "modelo", "tokens", "tools", "stop_reason", "vueltas", "costo", "bloqueado")

_DATOS = [re.compile(r"\b\d{6,}\b"), re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"),
          re.compile(r"\b\d{2,3}[\s-]?\d{3,4}[\s-]?\d{4}\b")]
_CRISIS = ("quiero morir", "matarme", "suicid", "hacerme dano", "no quiero vivir", "quitarme la vida")

POR_MINUTO = 6
POR_SESION = 40


def tapar_datos(texto: str) -> str:
    """G-3: números de ≥ 6 dígitos, correos y teléfonos → [dato oculto]."""
    for patron in _DATOS:
        texto = patron.sub("[dato oculto]", texto)
    return texto


def _plano(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn")


def es_crisis(texto: str) -> bool:
    """G-5: señal de crisis determinista, sin depender del modelo."""
    plano = _plano(texto)
    return any(frase in plano for frase in _CRISIS)


def limite(sesion: dict, ahora: float) -> str | None:
    """G-2: devuelve el mensaje del 429 si se pasa del límite; si no, anota el mensaje y devuelve None."""
    marcas = sesion.setdefault("marcas", [])
    if len(marcas) >= POR_SESION:
        return "Llegaste al límite de mensajes de esta sesión. Sal y vuelve a ingresar para seguir."
    if sum(ahora - m < 60 for m in marcas) >= POR_MINUTO:
        return "Vas muy rápido. Espera un minuto y vuelve a escribir."
    marcas.append(ahora)
    return None


def registrar_uso(datos: dict, ruta: Path = RUTA_USO) -> None:
    """G-13: una línea por turno en logs/uso.jsonl con solo los CAMPOS_USO."""
    linea = {"hora": datetime.datetime.now().isoformat(timespec="seconds")}
    linea.update({k: datos[k] for k in CAMPOS_USO if k in datos})
    ruta.parent.mkdir(exist_ok=True)
    with ruta.open("a", encoding="utf-8") as f:
        f.write(json.dumps(linea, ensure_ascii=False) + "\n")

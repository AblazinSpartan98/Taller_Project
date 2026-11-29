"""Tools del agente (plan AGT, diseño §3): funciones puras y deterministas, sin red. El modelo decide qué
necesita; aquí se resuelve. Errores de validación → ValueError con mensaje corto que el modelo puede corregir."""
from __future__ import annotations

import copy
import datetime
import json
from pathlib import Path

_APP = Path(__file__).resolve().parent
_ESTRATEGIAS = json.loads((_APP / "estrategias.json").read_text(encoding="utf-8"))
_APOYO = json.loads((_APP / "apoyo.json").read_text(encoding="utf-8"))

SITUACIONES = ["preparar_examen", "proyecto_o_entrega", "concentracion", "entender_tema", "programacion_y_errores",
               "memorizar", "poca_conexion", "motivacion_y_presion"]
CLAVES_MEMORIA = ["materia", "fecha_examen", "dificultad", "meta"]
MOTIVOS = ["crisis", "bienestar_emocional", "tramite_escolar", "calificaciones"]
HAY_CONTENIDO_DE_EJEMPLO = any(f.get("ejemplo") for f in _ESTRATEGIAS["fichas"]) or any(
    c.get("ejemplo") for contactos in _APOYO["motivos"].values() for c in contactos)

_DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]


def buscar_estrategias(situacion: str, tema: str | None, excluir_ids: list[str], claves: list[str] = ()) -> dict:
    """Filtra por situación y quita las excluidas. Primero van las fichas cuya situación principal (la primera) es la
    pedida; dentro de cada grupo, más coincidencias con el perfil; empate: orden del archivo. La pregunta manda y el
    perfil solo ajusta (Carlos, 2026-11-29, AGT-3: con perfiles reales el perfil dominaba la batería §4)."""
    if situacion not in SITUACIONES:
        raise ValueError(f"situacion debe ser una de: {', '.join(SITUACIONES)}.")
    candidatas = [f for f in _ESTRATEGIAS["fichas"] if situacion in f["situaciones"] and f["id"] not in excluir_ids]
    # sorted es estable: a igual clave se conserva el orden del archivo
    candidatas = sorted(candidatas, key=lambda f: (f["situaciones"][0] != situacion,
                                                   -sum(c in f["ajuste_por_perfil"] for c in claves)))
    fichas = [{"id": f["id"], "titulo": f["titulo"], "cuando_usar": f["cuando_usar"], "accion": f["accion"],
               "justificacion": f["justificacion"], "fuente": f["fuente"], "ejemplo": f["ejemplo"],
               "ajuste": [texto for clave, texto in f["ajuste_por_perfil"].items() if clave in claves]}
              for f in candidatas[:3]]
    return {"situacion": situacion, "tema": tema, "fichas": fichas}


def _sesion(fecha: datetime.date, tema: str, tipo: str, minutos: int) -> dict:
    return {"fecha": fecha.isoformat(), "dia_semana": _DIAS[fecha.weekday()], "tema": tema, "tipo": tipo,
            "minutos": minutos}


def crear_plan_de_estudio(materia: str, fecha_limite: str, horas_por_semana: int, temas: list[str],
                          hoy: datetime.date | None = None) -> dict:
    """Calendario distribuido hasta la fecha límite (diseño §3.2). Ninguna sesión cae en la fecha límite."""
    hoy = hoy or datetime.date.today()
    if not str(materia).strip():
        raise ValueError("materia no puede ir vacía.")
    try:
        limite = datetime.date.fromisoformat(fecha_limite)
    except (TypeError, ValueError):
        raise ValueError("fecha_limite debe tener el formato AAAA-MM-DD.") from None
    dias = (limite - hoy).days
    if dias < 1:
        raise ValueError("fecha_limite debe ser una fecha futura.")
    if dias > 120:
        raise ValueError("fecha_limite debe estar a 120 días o menos.")
    if isinstance(horas_por_semana, bool) or not isinstance(horas_por_semana, int) or not 1 <= horas_por_semana <= 30:
        raise ValueError("horas_por_semana debe ser un entero de 1 a 30.")
    temas = [str(t).strip() for t in temas or [] if str(t).strip()]
    if not 1 <= len(temas) <= 12:
        raise ValueError("temas debe tener de 1 a 12 temas.")

    dia = lambda i: hoy + datetime.timedelta(days=i)  # noqa: E731
    presupuesto = horas_por_semana * 60 * dias / 7  # minutos disponibles hasta la fecha límite
    ultimo = dias - 1  # último día de estudio: solo repaso ligero
    sesiones = []
    emergencia = dias < 3
    if emergencia:
        # shortcut: el esquema no trae dificultad por tema; se toma lo último del curso como lo más pesado.
        # Si el esquema agrega dificultad, ordenar por ella.
        minutos = int(min(40, max(25, presupuesto / len(temas))))
        for i, tema in enumerate(reversed(temas)):
            sesiones.append(_sesion(dia(i % max(1, ultimo)), tema, "practicar", minutos))
    else:
        minutos = int(min(90, max(25, presupuesto / (3 * len(temas)))))
        tope = max(0, ultimo - 4)  # aprender a más tardar aquí, para que el repaso (+3) quepa antes del último día
        for i, tema in enumerate(temas):
            a = round(i * tope / max(1, len(temas) - 1))
            p = a + 1  # a los 1–2 días; como a ≤ tope, siempre cae antes del último día
            r = min(a + 3, ultimo - 1)  # repaso a los 3–7 días, sin pisar el último día
            sesiones.append(_sesion(dia(a), tema, "aprender", minutos))
            sesiones.append(_sesion(dia(p), tema, "practicar", minutos))
            if r > p:  # con 3 días no cabe: lo cubre el repaso ligero del último día
                sesiones.append(_sesion(dia(r), tema, "repasar", minutos))
    if ultimo >= 1:
        sesiones.append(_sesion(dia(ultimo), "Todos los temas", "repaso ligero", min(30, minutos)))
    sesiones.sort(key=lambda s: s["fecha"])  # estable: dentro del día conserva el orden de los temas
    total = sum(s["minutos"] for s in sesiones)
    resumen = (f"{'Plan de emergencia' if emergencia else 'Plan distribuido'} de {materia}: {len(sesiones)} sesiones, "
               f"{total} minutos en {dias} día(s) antes del {limite.isoformat()}.")
    return {"materia": materia, "fecha_limite": limite.isoformat(), "emergencia": emergencia, "sesiones": sesiones,
            "resumen": resumen}


def recordar(clave: str, valor: str, memoria: dict) -> dict:
    """Guarda un dato en la memoria de la sesión (solo claves del enum, valor ≤ 200 caracteres)."""
    if clave not in CLAVES_MEMORIA:
        raise ValueError(f"clave debe ser una de: {', '.join(CLAVES_MEMORIA)}.")
    if len(valor) > 200:
        raise ValueError("valor debe tener 200 caracteres o menos.")
    memoria[clave] = valor
    return {"guardado": clave}


def derivar_apoyo(motivo: str) -> dict:
    """Contactos del motivo; los de ejemplo llevan una nota visible (G-14)."""
    if motivo not in MOTIVOS:
        raise ValueError(f"motivo debe ser uno de: {', '.join(MOTIVOS)}.")
    contactos = copy.deepcopy(_APOYO["motivos"][motivo])
    for c in contactos:
        if c.get("ejemplo"):
            c["nota"] = "contacto de ejemplo"
    return {"motivo": motivo, "contactos": contactos}


def ejecutar(nombre: str, entrada: dict, sesion: dict) -> dict:
    """Despacha una tool. `sesion` aporta `perfil` (profile_json con `estructurado`) y `memoria` (dict)."""
    try:
        if nombre == "buscar_estrategias":
            claves = sesion.get("perfil", {}).get("estructurado", {}).get("claves", [])
            return buscar_estrategias(entrada["situacion"], entrada["tema"], entrada["excluir_ids"], claves)
        if nombre == "crear_plan_de_estudio":
            return crear_plan_de_estudio(entrada["materia"], entrada["fecha_limite"], entrada["horas_por_semana"],
                                         entrada["temas"])
        if nombre == "recordar":
            return recordar(entrada["clave"], entrada["valor"], sesion.setdefault("memoria", {}))
        if nombre == "derivar_apoyo":
            return derivar_apoyo(entrada["motivo"])
        return {"error": f"Herramienta desconocida: {nombre}."}
    except ValueError as e:
        return {"error": str(e)}


# Esquemas literales de diseno-agente.md §3 (strict: todos los campos en required; opcionales aceptan null).
HERRAMIENTAS = [
    {
        "name": "buscar_estrategias",
        "description": "Busca en la base de estrategias de estudio revisada del ITVER. Úsala antes de recomendar cualquier estrategia o hábito. Devuelve hasta 3 fichas con cuándo usarlas, la acción concreta, la justificación y la fuente.",
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "situacion": {"type": "string", "enum": ["preparar_examen", "proyecto_o_entrega", "concentracion", "entender_tema", "programacion_y_errores", "memorizar", "poca_conexion", "motivacion_y_presion"], "description": "La situación principal del alumno."},
                "tema": {"type": ["string", "null"], "description": "Materia o tema, si se conoce (p. ej. 'cálculo integral')."},
                "excluir_ids": {"type": "array", "items": {"type": "string"}, "description": "Fichas ya recomendadas en esta sesión."},
            },
            "required": ["situacion", "tema", "excluir_ids"],
            "additionalProperties": False,
        },
    },
    {
        "name": "crear_plan_de_estudio",
        "description": "Calcula un calendario de estudio distribuido hasta una fecha de examen o entrega, con sesiones de aprender, practicar y repasar. Úsala cuando el alumno quiera organizar su estudio. No calcules fechas tú.",
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "materia": {"type": "string"},
                "fecha_limite": {"type": "string", "description": "Fecha del examen o entrega, AAAA-MM-DD."},
                "horas_por_semana": {"type": "integer", "description": "Horas disponibles por semana, de 1 a 30."},
                "temas": {"type": "array", "items": {"type": "string"}, "description": "De 1 a 12 temas, en el orden del curso."},
            },
            "required": ["materia", "fecha_limite", "horas_por_semana", "temas"],
            "additionalProperties": False,
        },
    },
    {
        "name": "recordar",
        "description": "Guarda un dato que el alumno dijo, para no volver a preguntarlo en esta sesión.",
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "clave": {"type": "string", "enum": ["materia", "fecha_examen", "dificultad", "meta"]},
                "valor": {"type": "string", "description": "Máximo 200 caracteres."},
            },
            "required": ["clave", "valor"],
            "additionalProperties": False,
        },
    },
    {
        "name": "derivar_apoyo",
        "description": "Devuelve contactos de apoyo del ITVER y nacionales. Úsala si el alumno expresa angustia fuerte o pensamientos de hacerse daño, o si pide algo que solo resuelve una persona de la escuela.",
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "motivo": {"type": "string", "enum": ["crisis", "bienestar_emocional", "tramite_escolar", "calificaciones"]},
            },
            "required": ["motivo"],
            "additionalProperties": False,
        },
    },
]

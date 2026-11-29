"""Genera la base local de perfiles desde la exportación XLSX de la encuesta."""
from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path

ESTRATEGIAS = Path(__file__).resolve().parents[1] / "app" / "estrategias.json"
_FUERZA = {1: "marcada", 2: "leve", 4: "leve", 5: "marcada"}


def _dimension(valor, polo_bajo: str, polo_alto: str) -> dict:
    """Escala 1-5: 1-2 polo bajo, 4-5 polo alto, 3 (o vacío) mixto."""
    if valor in (1, 2, 4, 5):
        return {"polo": polo_bajo if valor < 3 else polo_alto, "fuerza": _FUERZA[int(valor)]}
    return {"polo": "mixto", "fuerza": None}


def estructurar(row) -> dict:
    """Perfil estructurado (plan AGT §3): polo y fuerza de las escalas 11 y 12 + claves de estrategias.json."""
    dimensiones = {"visual_verbal": _dimension(row[13], "visual", "verbal"),
                   "secuencial_global": _dimension(row[14], "secuencial", "global")}
    claves = [d["polo"] for d in dimensiones.values() if d["polo"] != "mixto"]
    if row[5] in ("Casi siempre", "Siempre"):
        claves.append("estudia_ultimo_momento")
    if "celular" in str(row[7]).lower():
        claves.append("distraccion_celular")
    if row[25] in ("De acuerdo", "Totalmente de acuerdo"):
        claves.append("bloqueo_por_presion")
    if row[22] == "Mantener el mismo método, pero intentar dedicarle más horas":
        claves.append("repite_metodo")
    if "intermitente" in str(row[10]).lower():
        claves.append("conexion_intermitente")
    if str(row[10]).startswith("Dependo"):
        claves.append("sin_equipo_propio")
    if str(row[9]).startswith("Estudiando"):
        claves.append("prefiere_solo")
    elif str(row[9]).startswith("En pares"):
        claves.append("prefiere_companeros")
    if row[20] in ("Efectivo", "Muy efectivo"):
        claves.append("videotutoriales")
    permitidas = set(json.loads(ESTRATEGIAS.read_text(encoding="utf-8"))["claves_de_perfil"])
    if not set(claves) <= permitidas:
        raise ValueError(f"Claves de perfil fuera de la lista cerrada: {sorted(set(claves) - permitidas)}")
    return {"dimensiones": dimensiones, "claves": claves}


def build(source: Path, target: Path) -> int:
    import openpyxl  # aquí y no arriba: las pruebas de estructurar() corren sin el venv del importador

    book = openpyxl.load_workbook(source, read_only=True, data_only=True)
    rows = [row for row in book.active.values if any(value is not None for value in row)]
    if not rows or len(rows[0]) < 31:
        raise ValueError("El archivo no tiene el formato esperado de la encuesta (31 columnas).")
    records = []
    for row in rows[1:]:
        control = str(int(row[1])) if isinstance(row[1], (int, float)) else str(row[1]).strip()
        if not control.isdigit():
            raise ValueError("Número de control inválido en la encuesta.")

        habitos = [f"Dedica {str(row[3]).lower()} al estudio autónomo por semana."]
        if row[5] in ("Casi siempre", "Siempre"):
            habitos.append("Suele concentrar el estudio uno o dos días antes de la evaluación.")
        if row[4] in ("Nunca", "Rara vez"):
            habitos.append("Practica poco el estudio distribuido.")
        habitos.append(f"Su distracción principal: {str(row[7]).lower()}.")
        if row[22] == "Mantener el mismo método, pero intentar dedicarle más horas":
            habitos.append("Ante una calificación baja, tiende a mantener el método de estudio y aumentar horas.")
        if row[25] in ("De acuerdo", "Totalmente de acuerdo"):
            habitos.append("La presión de las entregas puede generar bloqueo y procrastinación.")

        preferencias = []
        if row[13] in (1, 2):
            preferencias.append("Prefiere diagramas o esquemas para materias teóricas.")
        elif row[13] in (4, 5):
            preferencias.append("Prefiere explicaciones habladas o textuales para materias teóricas.")
        if row[14] in (4, 5):
            preferencias.append("Prefiere una visión general antes de profundizar.")
        elif row[14] in (1, 2):
            preferencias.append("Prefiere avanzar por temas en orden.")
        if row[20] in ("Efectivo", "Muy efectivo"):
            preferencias.append("Considera útiles los videotutoriales prácticos paso a paso.")
        preferencias.append("Prefiere " + ("estudiar solo." if str(row[9]).startswith("Estudiando") else "estudiar con compañeros." if str(row[9]).startswith("En pares") else "empezar solo y después consultar con compañeros."))

        profile = {
            "semestre": str(row[0]),
            "habitos": habitos,
            "preferencias": preferencias,
            "recursos": [str(row[10]) + "."],
            "estructurado": estructurar(row),
        }
        records.append((control, json.dumps(profile, ensure_ascii=False)))

    if len({control for control, _ in records}) != len(records):
        raise ValueError("Hay números de control duplicados.")
    target.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(target) as con:
        con.execute("DROP TABLE IF EXISTS profiles")
        con.execute("CREATE TABLE profiles (control TEXT PRIMARY KEY, profile_json TEXT NOT NULL)")
        con.executemany("INSERT INTO profiles VALUES (?, ?)", records)
        con.commit()
    return len(records)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("xlsx", type=Path, help="Ruta al Excel original de respuestas")
    args = parser.parse_args()
    target = Path(__file__).resolve().parents[1] / "app" / "profiles.db"
    count = build(args.xlsx, target)
    print(f"Base local creada con {count} perfiles en {target}")

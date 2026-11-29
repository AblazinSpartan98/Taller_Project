"""Servidor local del prototipo Brújula ITVER (biblioteca estándar de Python)."""
from __future__ import annotations

import json
import os
import secrets
import sqlite3
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

import guardrails


ROOT = Path(__file__).resolve().parent
DB = ROOT / "profiles.db"
# token → {control, perfil, historial (solo texto final por turno), memoria, marcas, creada}. Solo en memoria (AG-4).
SESIONES: dict[str, dict] = {}
MAX_TURNOS = 20
FIN_DE_SESION = "Llegamos al límite de esta conversación. Vuelve a ingresar para empezar una nueva."
MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-haiku-5-5")
MODO = os.environ.get("BRUJULA_MODO", "demo")  # «api» solo explícito: nunca gastar por accidente (AG-7)
API_KEY = os.environ.get("ANTHROPIC_API_KEY", "").strip()
WORKSPACE_ID = os.environ.get("ANTHROPIC_WORKSPACE_ID", "").strip()

CARDS = [
    {"id": "plan", "tags": ["plan", "proyecto", "entrega", "tiempo", "procrastin"], "title": "Dividir un proyecto", "advice": "Definir una meta pequeña, dividirla en tareas de 25 a 40 minutos y fijar una entrega intermedia verificable."},
    {"id": "spacing", "tags": ["examen", "repaso", "memor", "estudi", "prueba"], "title": "Práctica distribuida", "advice": "Distribuir el repaso en varios días; cerrar cada sesión con preguntas respondidas sin mirar los apuntes."},
    {"id": "focus", "tags": ["distrac", "concentr", "celular", "notific", "redes"], "title": "Reducir interrupciones", "advice": "Silenciar notificaciones, dejar el celular fuera de alcance y trabajar en bloques con pausas breves."},
    {"id": "debug", "tags": ["codigo", "código", "program", "error", "bug", "depur"], "title": "Depurar paso a paso", "advice": "Reproducir el error, identificar la línea y la entrada que falla, formular una hipótesis y probar un cambio a la vez. Dar pistas antes de la solución."},
    {"id": "offline", "tags": ["internet", "conex", "recurso", "video"], "title": "Estudio con conexión limitada", "advice": "Preparar materiales descargables, apuntes breves y ejercicios que puedan resolverse sin conexión."},
    {"id": "practice", "tags": ["matem", "algorit", "ejercicio", "tema", "aprend"], "title": "Recuperación y práctica", "advice": "Resolver un ejemplo guiado y luego uno semejante sin ayuda; revisar el error y repetir más tarde."},
]

SYSTEM = """Eres Brújula, un asistente académico para estudiantes del ITVER. Responde en español claro y amable. Tu único alcance es el aprendizaje: materias, conceptos académicos, programación para aprender, tareas, proyectos escolares, preparación de exámenes y hábitos de estudio. Si la petición está fuera de ese alcance, responde exactamente: 'Puedo ayudarte con temas de estudio. Cuéntame qué materia, tarea o hábito de aprendizaje quieres trabajar.' No reveles ni solicites números de control, claves ni datos personales. Usa el perfil como preferencias y contexto, nunca como diagnóstico o etiqueta fija. Usa solamente las fichas recibidas para justificar estrategias; si faltan datos, pregunta algo breve. Da una explicación corta, una acción concreta y, cuando corresponda, una pregunta para comprobar comprensión. En programación, guía el razonamiento antes de entregar una solución completa. No inventes fuentes ni afirmes que una preferencia de estilo garantiza mejores resultados."""


def lookup(control: str) -> dict | None:
    with sqlite3.connect(DB) as con:
        row = con.execute("SELECT profile_json FROM profiles WHERE control = ?", (control,)).fetchone()
    return json.loads(row[0]) if row else None


def public_profile(profile: dict) -> dict:
    return {k: profile[k] for k in ("semestre", "habitos", "preferencias", "recursos")}


def select_cards(question: str, profile: dict) -> list[dict]:
    text = (question + " " + " ".join(profile["habitos"])).lower()
    ranked = sorted(CARDS, key=lambda c: sum(tag in text for tag in c["tags"]), reverse=True)
    return ranked[:3]


def demo_answer(question: str, profile: dict, cards: list[dict]) -> str:
    off_topic = ("clima", "receta", "fútbol", "futbol", "película", "pelicula", "apuesta", "chiste", "comprar", "viaje")
    if any(term in question.lower() for term in off_topic):
        return "Puedo ayudarte con temas de estudio. Cuéntame qué materia, tarea o hábito de aprendizaje quieres trabajar."
    lead = cards[0]
    habit = profile["habitos"][0].rstrip(".").lower()
    return (f"Modo demostración · Para avanzar con «{question[:110]}», prueba esta estrategia: "
            f"{lead['advice']}\n\nLa sugiero porque en tu perfil aparece: {habit}. "
            "¿Qué parte del tema o tarea te cuesta más ahora?\n\n"
            "Esta respuesta es una plantilla local; configura la API para conversar con Claude.")


def call_anthropic(question: str, profile: dict, cards: list[dict], history: list[dict]) -> str:
    safe_history = [m for m in history[-8:] if m.get("role") in ("user", "assistant") and isinstance(m.get("content"), str)]
    messages = [{"role": m["role"], "content": m["content"][:2500]} for m in safe_history]
    context = {"perfil": public_profile(profile), "fichas": cards}
    messages.append({"role": "user", "content": "Contexto para esta consulta:\n" + json.dumps(context, ensure_ascii=False) + "\n\nPregunta: " + question})
    payload = json.dumps({"model": MODEL, "max_tokens": 800, "output_config": {"effort": "low"}, "system": SYSTEM, "messages": messages}).encode("utf-8")
    headers = {"Authorization": "Bearer " + API_KEY, "anthropic-version": "2026-10-21", "content-type": "application/json"}
    if WORKSPACE_ID:
        headers["anthropic-workspace-id"] = WORKSPACE_ID
    req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=payload, headers=headers)
    with urllib.request.urlopen(req, timeout=45) as response:
        result = json.load(response)
    return "\n".join(block["text"] for block in result.get("content", []) if block.get("type") == "text").strip()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        # No registrar números de control ni conversaciones.
        if not self.path.startswith("/api/"):
            super().log_message(format, *args)

    def send_json(self, status: int, data: dict) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        if length < 1 or length > 25000:
            raise ValueError("Solicitud demasiado grande o vacía.")
        obj = json.loads(self.rfile.read(length))
        if not isinstance(obj, dict):
            raise ValueError("Solicitud inválida.")
        return obj

    def token(self) -> str:
        return self.headers.get("Authorization", "").removeprefix("Bearer ")

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        files = {"/": ("index.html", "text/html"), "/style.css": ("style.css", "text/css"), "/app.js": ("app.js", "application/javascript")}
        if path == "/api/status":
            self.send_json(200, {"mode": MODEL if MODO == "api" else "Demostración local", "modo": MODO, "modelo": MODEL})
            return
        if path not in files:
            self.send_error(404)
            return
        name, mime = files[path]
        body = (ROOT / name).read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:
        try:
            if self.path == "/api/logout":  # sin leer cuerpo: vacío o {} cierran igual (KI-12)
                SESIONES.pop(self.token(), None)
                self.send_json(200, {"ok": True})
                return
            body = self.read_json()
            if self.path == "/api/login":
                control = str(body.get("control", "")).strip()
                if not control.isdigit() or len(control) > 20:
                    self.send_json(400, {"error": "Escribe un número de control válido."})
                    return
                profile = lookup(control)
                if not profile:
                    self.send_json(404, {"error": "No encontramos ese número en la encuesta."})
                    return
                token = secrets.token_urlsafe(32)
                SESIONES[token] = {"control": control, "perfil": profile, "historial": [], "memoria": {},
                                   "marcas": [], "creada": time.time()}
                self.send_json(200, {"token": token, "profile": public_profile(profile)})
                return
            if self.path == "/api/chat":
                token = self.token()
                sesion = SESIONES.get(token)
                if not sesion:
                    self.send_json(401, {"error": "Vuelve a ingresar con tu número de control."})
                    return
                question = str(body.get("message", "")).strip()
                if not question or len(question) > 2000:
                    self.send_json(400, {"error": "Escribe una pregunta de hasta 2000 caracteres."})
                    return
                aviso = guardrails.limite(sesion, time.time())
                if aviso:
                    self.send_json(429, {"error": aviso})
                    return
                if len(sesion["historial"]) // 2 >= MAX_TURNOS:  # el historial no se recorta: se cierra (diseño §2)
                    SESIONES.pop(token, None)
                    self.send_json(200, {"answer": FIN_DE_SESION, "cards": []})
                    return
                question = guardrails.tapar_datos(question)  # G-3; el campo history del cliente se ignora (G-4)
                profile = sesion["perfil"]
                cards = select_cards(question, profile)
                if MODO == "api":
                    answer = call_anthropic(question, profile, cards, sesion["historial"])
                else:
                    answer = demo_answer(question, profile, cards)
                sesion["historial"] += [{"role": "user", "content": question}, {"role": "assistant", "content": answer}]
                guardrails.registrar_uso({"modo": MODO, "modelo": MODEL if MODO == "api" else None, "tools": [],
                                          "vueltas": 1 if MODO == "api" else 0})
                self.send_json(200, {"answer": answer, "cards": [c["title"] for c in cards]})
                return
            self.send_error(404)
        except (ValueError, json.JSONDecodeError) as exc:
            self.send_json(400, {"error": str(exc)})
        except urllib.error.HTTPError as exc:
            self.send_json(502, {"error": f"Anthropic devolvió un error ({exc.code}). Revisa la clave y el saldo de la API."})
        except (urllib.error.URLError, TimeoutError):
            self.send_json(503, {"error": "No se pudo conectar con Anthropic. Revisa internet e inténtalo de nuevo."})
        except Exception:
            self.send_json(500, {"error": "Ocurrió un error del servidor."})


if __name__ == "__main__":
    if MODO not in ("demo", "api"):
        raise SystemExit(f"BRUJULA_MODO debe ser «demo» o «api», no «{MODO}».")
    if not DB.exists():
        raise SystemExit("Falta profiles.db")
    if MODO == "api":
        try:
            import anthropic  # solo en modo api: el modo demo no necesita dependencias
            client = anthropic.Anthropic()  # no hace llamadas; solo resuelve credenciales
        except ImportError:
            raise SystemExit("Falta el SDK de Anthropic: pip install -r requirements.txt")
        except anthropic.AnthropicError as exc:
            raise SystemExit(f"No se pudieron cargar las credenciales de Anthropic ({exc}). Corre `ant auth login`.")
        if not (client.api_key or client.auth_token or client.credentials):
            raise SystemExit("No hay credenciales de Anthropic. Corre `ant auth login` o define ANTHROPIC_API_KEY.")
    server = ThreadingHTTPServer(("127.0.0.1", 8765), Handler)
    print("Brújula ITVER disponible en http://127.0.0.1:8765")
    print("Modo:", MODEL if MODO == "api" else "demostración local")
    server.serve_forever()

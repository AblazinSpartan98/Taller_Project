"""Servidor local del prototipo Brújula ITVER (biblioteca estándar de Python)."""
from __future__ import annotations

import json
import os
import secrets
import sqlite3
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse


def cargar_env(ruta: Path) -> None:
    """Lee CLAVE=valor de un .env local sin pisar variables ya definidas en la terminal."""
    if not ruta.is_file():
        return
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if linea.startswith("export "):
            linea = linea[7:].lstrip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        clave, valor = (parte.strip() for parte in linea.split("=", 1))
        if len(valor) >= 2 and valor[0] == valor[-1] and valor[0] in "'\"":
            valor = valor[1:-1]
        os.environ.setdefault(clave, valor)


cargar_env(Path(__file__).resolve().parent.parent / ".env")  # antes de importar agente: lee el modelo al cargar

import agente  # noqa: E402
import guardrails  # noqa: E402
import herramientas  # noqa: E402


ROOT = Path(__file__).resolve().parent
DB = ROOT / "profiles.db"
# token → {control, perfil, historial (solo texto final por turno), memoria, marcas, creada}. Solo en memoria (AG-4).
SESIONES: dict[str, dict] = {}
MAX_TURNOS = 20
FIN_DE_SESION = "Llegamos al límite de esta conversación. Vuelve a ingresar para empezar una nueva."
MODEL = agente.MODELO
MODO = os.environ.get("BRUJULA_MODO", "demo")  # «api» solo explícito: nunca gastar por accidente (AG-7)


def lookup(control: str) -> dict | None:
    with sqlite3.connect(DB) as con:
        row = con.execute("SELECT profile_json FROM profiles WHERE control = ?", (control,)).fetchone()
    return json.loads(row[0]) if row else None


def public_profile(profile: dict) -> dict:
    return {k: profile[k] for k in ("semestre", "habitos", "preferencias", "recursos")}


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
                    self.send_json(200, {"answer": FIN_DE_SESION, "fichas": []})
                    return
                question = guardrails.tapar_datos(question)  # G-3; el campo history del cliente se ignora (G-4)
                try:
                    respuesta = agente.responder(sesion, sesion["perfil"], question)
                except PermissionError:  # G-15: el payload traía el número de control y no se envió
                    guardrails.registrar_uso({"modo": MODO, "modelo": MODEL, "bloqueado": "control"})
                    self.send_json(500, {"error": "Ocurrió un error del servidor."})
                    return
                if guardrails.es_crisis(question):  # G-5: contactos de crisis siempre, diga lo que diga el modelo
                    respuesta["contactos"] = herramientas.derivar_apoyo("crisis")["contactos"]
                guardrails.registrar_uso(respuesta.pop("uso"))
                self.send_json(200, respuesta)
                return
            self.send_error(404)
        except (ValueError, json.JSONDecodeError) as exc:
            self.send_json(400, {"error": str(exc)})
        except agente.FalloAPI as exc:  # G-12: los reintentos del SDK ya se agotaron
            self.send_json(exc.codigo, {"error": exc.mensaje})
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
        agente.cliente = client  # sin esto el agente responde en demo
    server = ThreadingHTTPServer(("127.0.0.1", 8765), Handler)
    print("Brújula ITVER disponible en http://127.0.0.1:8765")
    print("Modo:", MODEL if MODO == "api" else "demostración local")
    server.serve_forever()

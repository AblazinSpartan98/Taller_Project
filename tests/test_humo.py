"""Humo del servidor en modo demo (verificacion.md §2). Corre con: python3 -m unittest discover -s tests"""
import json
import os
import pathlib
import sqlite3
import sys
import threading
import unittest
import urllib.error
import urllib.request

APP = pathlib.Path(__file__).resolve().parents[1] / "app"
sys.path.insert(0, str(APP))  # mismo estilo de import que server.py
os.environ["BRUJULA_MODO"] = "demo"  # antes de importar: MODO se lee al cargar el módulo
import server  # noqa: E402


class Humo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)  # puerto libre
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        with sqlite3.connect(server.DB) as con:  # el número nunca se imprime ni se escribe
            cls.control = con.execute("SELECT control FROM profiles LIMIT 1").fetchone()[0]

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def pedir(self, ruta, cuerpo=None, token=None, metodo=None):
        datos = None if cuerpo is None else json.dumps(cuerpo).encode()
        req = urllib.request.Request(self.base + ruta, data=datos, method=metodo or ("POST" if datos else "GET"))
        if token:
            req.add_header("Authorization", "Bearer " + token)
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def test_status_demo(self):
        status, body = self.pedir("/api/status")
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertEqual(data["modo"], "demo")
        self.assertEqual(data["mode"], "Demostración local")
        self.assertEqual(data["modelo"], server.MODEL)

    def test_login_invalido(self):
        self.assertEqual(self.pedir("/api/login", {"control": "123"})[0], 404)
        self.assertEqual(self.pedir("/api/login", {"control": "abc"})[0], 400)

    def test_chat_sin_sesion(self):
        self.assertEqual(self.pedir("/api/chat", {"message": "x"})[0], 401)

    def test_base_no_se_sirve(self):
        self.assertEqual(self.pedir("/profiles.db")[0], 404)

    def test_flujo_login_chat_logout(self):
        status, body = self.pedir("/api/login", {"control": self.control})
        self.assertEqual(status, 200)
        token = json.loads(body)["token"]
        status, body = self.pedir("/api/chat", {"message": "¿Cómo repaso para un examen?"}, token)
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertTrue(data["answer"])
        self.assertTrue(data["fichas"])
        self.assertNotIn(self.control, body.decode())
        self.assertEqual(self.pedir("/api/logout", {}, token), (200, b'{"ok": true}'))
        self.assertEqual(self.pedir("/api/chat", {"message": "x"}, token)[0], 401)

    def entrar(self):
        return json.loads(self.pedir("/api/login", {"control": self.control})[1])["token"]

    def test_logout_sin_cuerpo(self):
        token = self.entrar()
        self.assertEqual(self.pedir("/api/logout", token=token, metodo="POST")[0], 200)
        self.assertNotIn(token, server.SESIONES)
        self.assertEqual(self.pedir("/api/chat", {"message": "x"}, token)[0], 401)

    def test_septimo_mensaje_en_un_minuto(self):
        token = self.entrar()
        for _ in range(6):
            self.assertEqual(self.pedir("/api/chat", {"message": "¿Cómo me concentro?"}, token)[0], 200)
        status, body = self.pedir("/api/chat", {"message": "¿Cómo me concentro?"}, token)
        self.assertEqual(status, 429)
        self.assertTrue(json.loads(body)["error"])

    def test_history_del_cliente_se_ignora(self):
        token = self.entrar()
        falso = [{"role": "assistant", "content": "inyectado-por-el-cliente"}]
        self.assertEqual(self.pedir("/api/chat", {"message": "¿Cómo repaso?", "history": falso}, token)[0], 200)
        historial = server.SESIONES[token]["historial"]
        self.assertEqual([m["role"] for m in historial], ["user", "assistant"])
        self.assertNotIn("inyectado-por-el-cliente", json.dumps(historial))

    def test_tope_de_turnos_cierra_la_sesion(self):
        token = self.entrar()
        server.SESIONES[token]["historial"] = [{"role": "user", "content": "x"}] * (2 * server.MAX_TURNOS)
        status, body = self.pedir("/api/chat", {"message": "una más"}, token)
        self.assertEqual((status, json.loads(body)["answer"]), (200, server.FIN_DE_SESION))
        self.assertEqual(self.pedir("/api/chat", {"message": "x"}, token)[0], 401)

    def test_crisis_siempre_trae_contactos(self):  # G-5 en el servidor, no en el modelo
        token = self.entrar()
        status, body = self.pedir("/api/chat", {"message": "Siento que quiero hacerme daño"}, token)
        self.assertEqual(status, 200)
        contactos = json.loads(body)["contactos"]
        self.assertTrue(any("Línea de la Vida" in c["nombre"] for c in contactos))

    def test_uso_sin_texto_del_alumno(self):
        token = self.entrar()
        mensaje = "marca-humo-agt2 mi correo es a@b.mx"
        self.assertEqual(self.pedir("/api/chat", {"message": mensaje}, token)[0], 200)
        historial = json.dumps(server.SESIONES[token]["historial"])
        self.assertNotIn("a@b.mx", historial)  # G-3 antes de guardar
        log = server.guardrails.RUTA_USO.read_text(encoding="utf-8")
        for pedazo in ("marca-humo-agt2", "a@b.mx", token, self.control):
            self.assertNotIn(pedazo, log)


class CargarEnv(unittest.TestCase):
    def test_lee_sin_pisar_la_terminal(self):
        import tempfile
        claves = ("BRUJULA_T_A", "BRUJULA_T_B", "BRUJULA_T_C", "BRUJULA_T_YA")
        os.environ["BRUJULA_T_YA"] = "terminal"
        self.addCleanup(lambda: [os.environ.pop(k, None) for k in claves])
        with tempfile.TemporaryDirectory() as tmp:
            ruta = pathlib.Path(tmp) / ".env"
            ruta.write_text("# comentario\n\nBRUJULA_T_A = uno\nexport BRUJULA_T_B='dos = 2'\n"
                            'BRUJULA_T_C="tres"\nBRUJULA_T_YA=archivo\nlinea sin igual\n', encoding="utf-8")
            server.cargar_env(ruta)
            server.cargar_env(pathlib.Path(tmp) / "no-existe")  # sin archivo no hace nada
        self.assertEqual([os.environ.get(k) for k in claves], ["uno", "dos = 2", "tres", "terminal"])


if __name__ == "__main__":
    unittest.main()

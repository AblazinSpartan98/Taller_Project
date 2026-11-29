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

    def pedir(self, ruta, cuerpo=None, token=None):
        datos = None if cuerpo is None else json.dumps(cuerpo).encode()
        req = urllib.request.Request(self.base + ruta, data=datos, method="POST" if datos else "GET")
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
        self.assertTrue(data["cards"])
        self.assertNotIn(self.control, body.decode())
        self.assertEqual(self.pedir("/api/logout", {}, token), (200, b'{"ok": true}'))
        self.assertEqual(self.pedir("/api/chat", {"message": "x"}, token)[0], 401)


if __name__ == "__main__":
    unittest.main()

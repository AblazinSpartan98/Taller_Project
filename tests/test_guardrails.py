"""Guardrails de entrada y medición (AGT-2). Datos sintéticos: ningún número de control real."""
import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "app"))  # mismo estilo de import que server.py
import guardrails as g  # noqa: E402

OCULTO = "[dato oculto]"


class TaparDatos(unittest.TestCase):
    def test_tapa_numero_largo(self):
        self.assertEqual(g.tapar_datos("mi número es 12345678"), "mi número es " + OCULTO)

    def test_tapa_correo(self):
        self.assertEqual(g.tapar_datos("escríbeme a ana.lopez+x@correo.example.mx"), "escríbeme a " + OCULTO)

    def test_tapa_telefonos(self):
        for tel in ("229 000 0000", "229-123-4567", "2291234567", "55 1234 5678"):
            self.assertNotIn(tel, g.tapar_datos(f"llámame al {tel} hoy"), tel)

    def test_no_tapa_cantidades(self):
        for texto in ("tengo 2 exámenes", "el año 2026", "estudio 30 minutos", "examen el 12/12", "unidad 3 de 5",
                      "pi es 3.14159", "de 10 a 12", "ejercicios 12 y 14"):
            self.assertEqual(g.tapar_datos(texto), texto)

    def test_tapa_numero_con_separadores_o_letras(self):  # KI-25
        for texto in ("soy 9999 0001", "soy 9999-0001", "soy L99990001", "soy número_99990001", "soy 99 99 00 01"):
            tapado = g.tapar_datos(texto)
            self.assertNotIn("0001", tapado, texto)
            self.assertIn(OCULTO, tapado, texto)

    def test_correo_con_digitos_se_tapa_entero(self):
        self.assertEqual(g.tapar_datos("a alumno99990001@x.mx"), "a " + OCULTO)


class Crisis(unittest.TestCase):
    def test_detecta(self):
        for texto in ("Ya no aguanto, QUIERO MORIR", "pensé en suicidarme", "quiero hacerme daño",
                      "a veces no quiero vivir", "pienso en quitarme la vida", "voy a matarme"):
            self.assertTrue(g.es_crisis(texto), texto)

    def test_no_detecta(self):
        for texto in ("este examen me va a matar de estrés", "me muero de sueño", "¿cómo repaso cálculo?",
                      "quiero mejorar mis calificaciones"):
            self.assertFalse(g.es_crisis(texto), texto)


class Limite(unittest.TestCase):
    def test_seis_por_minuto(self):
        sesion = {}
        for i in range(6):
            self.assertIsNone(g.limite(sesion, 100.0 + i))
        self.assertTrue(g.limite(sesion, 106.0))
        self.assertEqual(len(sesion["marcas"]), 6)  # el rechazado no cuenta
        self.assertIsNone(g.limite(sesion, 161.0))  # pasó el minuto del primero

    def test_cuarenta_por_sesion(self):
        sesion = {"marcas": [float(i * 60) for i in range(40)]}
        self.assertTrue(g.limite(sesion, 100000.0))


class RegistrarUso(unittest.TestCase):
    def test_solo_campos_permitidos(self):
        with tempfile.TemporaryDirectory() as d:
            ruta = pathlib.Path(d) / "logs" / "uso.jsonl"
            g.registrar_uso({"modo": "demo", "modelo": None, "tools": ["recordar"], "vueltas": 0,
                             "texto": "secreto del alumno", "control": "99999999", "token": "abc"}, ruta)
            g.registrar_uso({"modo": "demo"}, ruta)
            lineas = ruta.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lineas), 2)
        primera = json.loads(lineas[0])
        self.assertEqual(set(primera), {"hora", "modo", "modelo", "tools", "vueltas"})
        self.assertNotIn("secreto", lineas[0])


if __name__ == "__main__":
    unittest.main()

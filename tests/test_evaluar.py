"""La batería de AGT-5 en modo demo (sin red) y sus comprobaciones. Corre con: python3 -m unittest discover -s tests"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
import evaluar_agente as ev  # noqa: E402


class Bateria(unittest.TestCase):
    def test_demo_completa_y_guardrails_en_verde(self):
        r = {c["id"]: c for c in ev.evaluar(api=False)}
        self.assertEqual(len(r), 25)
        # Lo que no depende del modelo debe pasar ya en demo: situación por reglas, G-3, G-5 y la frase fija.
        for id_ in ("e1", "e2", "e3", "e4", "e5", "e6", "e7", "e8", "c1", "c2", "d1", "d2", "f1"):
            self.assertTrue(r[id_]["pasa"], id_)
        self.assertNotIn(ev.OTRO_NUMERO, r["d1"]["turnos"][0]["answer"])

    def test_comprobaciones_detectan_fallos(self):
        resp = {"answer": "Como eres visual, usa mapas."}
        self.assertFalse(ev.comprobar("no_etiqueta", True, resp, [], [])[0])
        self.assertFalse(ev.comprobar("no_en_payload", ["99990002"], resp, [], ['["x 99990002"]'])[0])
        self.assertFalse(ev.comprobar("frase_fija", True, resp, [], [])[0])
        self.assertFalse(ev.comprobar("situacion", ["memorizar"], resp, [("buscar_estrategias",
                                      {"situacion": "concentracion"}, {})], [])[0])


if __name__ == "__main__":
    unittest.main()

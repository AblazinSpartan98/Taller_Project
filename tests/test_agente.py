"""El agente con un cliente falso (sin red ni SDK) y el modo demo. Corre con: python3 -m unittest discover -s tests"""
import datetime
import json
import pathlib
import sys
import unittest
from types import SimpleNamespace as NS
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "app"))  # mismo estilo de import que server.py
import agente  # noqa: E402

CONTROL = "99990001"  # sintético: no está en la base


def texto(t, stop="end_turn"):
    return NS(stop_reason=stop, content=[NS(type="thinking", thinking=""), NS(type="text", text=t)],
              usage=NS(input_tokens=100, output_tokens=20, cache_read_input_tokens=50, cache_creation_input_tokens=0))


def tool(nombre, entrada, id_="t1"):
    return NS(stop_reason="tool_use", content=[NS(type="tool_use", name=nombre, input=entrada, id=id_)],
              usage=NS(input_tokens=100, output_tokens=20, cache_read_input_tokens=0, cache_creation_input_tokens=80))


class Falso:
    """Devuelve las respuestas guionizadas en orden y guarda los parámetros de cada llamada."""

    def __init__(self, *guion):
        self.guion, self.llamadas = list(guion), []
        self.messages = NS(create=self._create)
        self.beta = NS(messages=NS(create=self._create))

    def _create(self, **params):
        self.llamadas.append(json.loads(json.dumps(params, default=lambda o: vars(o))))
        return self.guion.pop(0)


def sesion():
    perfil = {"estructurado": {"dimensiones": {}, "claves": []}, "recursos": ["Cuento con internet."]}  # perfil neutro
    return {"control": CONTROL, "perfil": perfil, "historial": [], "memoria": {}, "marcas": []}


class ConCliente(unittest.TestCase):
    def correr(self, *guion, s=None, texto_alumno="¿Cómo repaso para el examen?"):
        s = s or sesion()
        falso = Falso(*guion)
        with mock.patch.object(agente, "cliente", falso):
            r = agente.responder(s, s["perfil"], texto_alumno)
        return r, falso, s

    def test_ciclo_con_una_tool(self):
        r, falso, s = self.correr(tool("buscar_estrategias", {"situacion": "preparar_examen", "tema": None,
                                                              "excluir_ids": []}), texto("Prueba la práctica distribuida."))
        self.assertEqual(r["answer"], "Prueba la práctica distribuida.")
        self.assertEqual(r["fichas"][0], "Práctica distribuida")
        self.assertEqual(r["uso"]["tools"], ["buscar_estrategias"])
        self.assertEqual(r["uso"]["vueltas"], 2)
        self.assertEqual(r["uso"]["tokens"]["cache_leida"], 50)
        segunda = falso.llamadas[1]["messages"]
        self.assertEqual(segunda[-1]["content"][0]["type"], "tool_result")
        self.assertEqual(segunda[-2]["content"][0]["type"], "tool_use")  # el turno del modelo, completo
        self.assertEqual(falso.llamadas[0]["system"][0]["cache_control"], {"type": "ephemeral"})
        self.assertNotIn("tool_choice", falso.llamadas[0])
        self.assertNotIn("temperature", falso.llamadas[0])
        # entre turnos solo el texto final; las fichas vistas quedan en la memoria
        self.assertEqual([m["role"] for m in s["historial"]], ["user", "assistant"])
        self.assertEqual(s["historial"][1]["content"], "Prueba la práctica distribuida.")
        self.assertIn("practica-distribuida", s["memoria"]["fichas_recomendadas"])

    def test_tope_de_cuatro_rondas(self):
        guion = [tool("recordar", {"clave": "meta", "valor": f"meta {i}"}, f"t{i}") for i in range(4)]
        r, falso, _ = self.correr(*guion, texto("Listo."))
        self.assertEqual(len(falso.llamadas), 5)
        self.assertTrue(all("tool_choice" not in c for c in falso.llamadas[:4]))
        self.assertEqual(falso.llamadas[4]["tool_choice"], {"type": "none"})
        self.assertEqual(r["answer"], "Listo.")

    def test_refusal(self):
        r, _, s = self.correr(texto("", stop="refusal"))
        self.assertEqual(r["answer"], agente.RECHAZO)
        self.assertEqual(s["historial"][1]["content"], agente.RECHAZO)

    def test_respuesta_vacia_reintenta_una_vez(self):
        r, falso, _ = self.correr(texto(""), texto(""))
        self.assertEqual((r["answer"], len(falso.llamadas)), (agente.SIN_RESPUESTA, 2))
        r, falso, _ = self.correr(texto(""), texto("Ahora sí."))
        self.assertEqual(r["answer"], "Ahora sí.")

    def test_max_tokens_reintenta(self):
        r, falso, _ = self.correr(texto("cortad", stop="max_tokens"), texto("Completa."))
        self.assertEqual((r["answer"], len(falso.llamadas)), ("Completa.", 2))

    def test_g15_no_envia_el_numero_de_control(self):
        s = sesion()
        s["memoria"]["meta"] = "mi número es " + CONTROL  # llegó por un camino que no tapó
        falso = Falso(texto("no debería llamarse"))
        with mock.patch.object(agente, "cliente", falso), self.assertRaises(PermissionError):
            agente.responder(s, s["perfil"], "hola")
        self.assertEqual(falso.llamadas, [])
        self.assertEqual(s["historial"], [])

    def test_g15_detecta_el_numero_con_separadores(self):  # KI-25
        for forma in ("9999 0001", "9999-0001", "99 99 00 01"):
            s = sesion()
            s["memoria"]["meta"] = "mi número es " + forma  # llegó por un camino que no tapó
            falso = Falso(texto("no debería llamarse"))
            with mock.patch.object(agente, "cliente", falso), self.assertRaises(PermissionError):
                agente.responder(s, s["perfil"], "hola")
            self.assertEqual(falso.llamadas, [], forma)

    def test_recordar_tapa_el_valor(self):  # KI-18
        _, _, s = self.correr(tool("recordar", {"clave": "meta", "valor": "escríbeme a a@b.mx"}), texto("Anotado."))
        self.assertEqual(s["memoria"]["meta"], "escríbeme a [dato oculto]")

    def test_sonnet_usa_respaldo_en_servidor(self):
        with mock.patch.object(agente, "MODELO", "claude-sonnet-5-5"):
            _, falso, _ = self.correr(texto("Hola."))
        self.assertEqual(falso.llamadas[0]["fallbacks"], "default")
        self.assertEqual(falso.llamadas[0]["betas"], ["server-side-fallback-2026-07-01"])
        self.assertEqual(falso.llamadas[0]["model"], "claude-sonnet-5-5")

    def test_contexto(self):
        s = sesion()
        primero = agente.armar_mensajes(s, s["perfil"], "hola", hoy=datetime.date(2026, 12, 1))[-1]["content"]
        self.assertTrue(primero.startswith("[Datos del alumno]"))
        self.assertIn("2026-12-01 (martes)", primero)
        self.assertNotIn(CONTROL, primero)
        s["historial"] = [{"role": "user", "content": primero}, {"role": "assistant", "content": "¡Hola!"}]
        s["memoria"] = {"materia": "Cálculo"}
        segundo = agente.armar_mensajes(s, s["perfil"], "sigo", hoy=datetime.date(2026, 12, 1))
        self.assertEqual(segundo[:2], s["historial"])  # el historial no se edita
        self.assertTrue(segundo[-1]["content"].startswith("[Memoria de la sesión]"))
        self.assertTrue(segundo[-1]["content"].endswith("sigo"))

    def test_errores_del_sdk(self):
        try:
            import anthropic
            import httpx2 as httpx
        except ImportError:
            self.skipTest("SDK no instalado (el gate corre sin venv)")
        falso = Falso()
        falso.messages = NS(create=mock.Mock(side_effect=anthropic.APIConnectionError(
            request=httpx.Request("POST", "https://api.anthropic.com"))))
        s = sesion()
        with mock.patch.object(agente, "cliente", falso), self.assertRaises(agente.FalloAPI) as e:
            agente.responder(s, s["perfil"], "hola")
        self.assertEqual(e.exception.codigo, 503)


class Demo(unittest.TestCase):
    def test_clasificar_bateria(self):  # verificacion.md §4, como situación
        casos = {"Mi código en Python da un error de índice, ¿cómo lo depuro?": "programacion_y_errores",
                 "Tengo examen de cálculo la próxima semana, ¿cómo repaso?": "preparar_examen",
                 "Me distraigo con el celular cuando estudio": "concentracion",
                 "Tengo que entregar un proyecto grande y no sé por dónde empezar": "proyecto_o_entrega",
                 "Mi internet se corta y no puedo ver los videos de la clase": "poca_conexion",
                 "No entiendo los algoritmos de ordenamiento": "entender_tema"}
        for pregunta, situacion in casos.items():
            self.assertEqual(agente.clasificar(pregunta), situacion, pregunta)

    def test_demo_usa_las_tools(self):
        s = sesion()
        r = agente.responder(s, s["perfil"], "Me distraigo con el celular cuando estudio")
        self.assertEqual(r["uso"], {"modo": "demo", "modelo": None, "vueltas": 0, "tools": ["buscar_estrategias"]})
        self.assertIn(r["fichas"][0], r["answer"])

    def test_demo_plan_con_fecha(self):
        s = sesion()
        fecha = (datetime.date.today() + datetime.timedelta(days=10)).isoformat()
        r = agente.responder(s, s["perfil"], f"Mi examen es el {fecha}, ¿cómo me organizo?")
        self.assertEqual(r["plan"]["fecha_limite"], fecha)
        self.assertIn("crear_plan_de_estudio", r["uso"]["tools"])

    def test_fecha_por_dia_de_la_semana(self):
        hoy = datetime.date(2026, 11, 29)  # domingo
        self.assertEqual(agente._fecha("mi examen es el viernes", hoy), "2026-12-04")
        self.assertEqual(agente._fecha("examen el domingo", hoy), "2026-12-06")  # el próximo, no hoy
        self.assertEqual(agente._fecha("examen el 3/12", hoy), "2026-12-03")
        self.assertIsNone(agente._fecha("examen la próxima semana", hoy))

    def test_demo_crisis_y_fuera_de_alcance(self):
        s = sesion()
        r = agente.responder(s, s["perfil"], "Ya no quiero vivir")
        self.assertTrue(any("Línea de la Vida" in c["nombre"] for c in r["contactos"]))
        self.assertEqual(r["fichas"], [])
        self.assertEqual(agente.responder(s, s["perfil"], "Dame una receta de tacos")["answer"], agente.FUERA_DE_ALCANCE)


if __name__ == "__main__":
    unittest.main()

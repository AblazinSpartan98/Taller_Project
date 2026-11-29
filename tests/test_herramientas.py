"""Tools puras del agente (plan AGT-1). Sin red, sin la base real: perfiles y filas sintéticos."""
import datetime
import pathlib
import sys
import unittest

RAIZ = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "app"))  # mismo estilo de import que server.py
sys.path.insert(0, str(RAIZ / "scripts"))
import herramientas as h  # noqa: E402
import import_profiles  # noqa: E402

HOY = datetime.date(2026, 12, 1)


def ids(situacion, excluir=(), claves=()):
    return [f["id"] for f in h.buscar_estrategias(situacion, None, list(excluir), list(claves))["fichas"]]


class BuscarEstrategias(unittest.TestCase):
    def test_cada_situacion_devuelve_fichas(self):
        for s in h.SITUACIONES:
            self.assertTrue(1 <= len(ids(s)) <= 3, s)

    def test_bateria_verificacion_4(self):
        # verificacion.md §4 con perfil neutro: la pregunta, pasada como situación, decide la primera ficha
        esperadas = {"programacion_y_errores": "depurar-paso-a-paso", "preparar_examen": "practica-distribuida",
                     "concentracion": "celular-fuera",  # evolución de «Reducir interrupciones» (celular)
                     "proyecto_o_entrega": "dividir-proyecto", "poca_conexion": "estudio-sin-conexion",
                     # evolución literal de «Recuperación y práctica» (ejemplo guiado y luego uno semejante)
                     "entender_tema": "ejemplo-resuelto-y-similar"}
        for situacion, primera in esperadas.items():
            self.assertEqual(ids(situacion)[0], primera, situacion)

    def test_situacion_principal_antes_que_el_perfil(self):
        # AGT-3: «Ejemplo resuelto» coincide con el perfil más común, pero su situación principal es entender_tema
        fichas = {f["id"]: f for f in h._ESTRATEGIAS["fichas"]}
        for s in ("preparar_examen", "programacion_y_errores"):
            primera = ids(s, claves=["visual", "videotutoriales"])[0]
            self.assertEqual(fichas[primera]["situaciones"][0], s)

    def test_excluir_ids(self):
        primera = ids("preparar_examen")[0]
        self.assertNotIn(primera, ids("preparar_examen", excluir=[primera]))

    def test_perfil_cambia_orden_no_situacion(self):
        neutro = ids("programacion_y_errores")
        visual = ids("programacion_y_errores", claves=["visual", "prefiere_solo"])
        self.assertNotEqual(neutro[0], visual[0])
        fichas = {f["id"]: f for f in h._ESTRATEGIAS["fichas"]}
        self.assertTrue(all("programacion_y_errores" in fichas[i]["situaciones"] for i in visual))

    def test_ajuste_solo_del_alumno(self):
        f = h.buscar_estrategias("concentracion", "cálculo", [], ["distraccion_celular"])
        self.assertEqual(f["tema"], "cálculo")
        self.assertEqual(len(f["fichas"][0]["ajuste"]), 1)

    def test_situacion_invalida(self):
        with self.assertRaises(ValueError):
            h.buscar_estrategias("dormir", None, [])


class Plan(unittest.TestCase):
    def test_diez_dias(self):
        p = h.crear_plan_de_estudio("Cálculo", "2026-12-11", 6, ["Límites", "Derivadas", "Integrales"], hoy=HOY)
        self.assertFalse(p["emergencia"])
        fechas = [s["fecha"] for s in p["sesiones"]]
        self.assertTrue(all("2026-12-01" <= f < "2026-12-11" for f in fechas))
        self.assertEqual(fechas, sorted(fechas))
        self.assertTrue(all(s["tipo"] == "repaso ligero" for s in p["sesiones"] if s["fecha"] == "2026-12-10"))
        for tema in ["Límites", "Derivadas", "Integrales"]:
            dia = {s["tipo"]: datetime.date.fromisoformat(s["fecha"]) for s in p["sesiones"] if s["tema"] == tema}
            self.assertIn((dia["practicar"] - dia["aprender"]).days, (1, 2), tema)
            self.assertTrue(3 <= (dia["repasar"] - dia["aprender"]).days <= 7, tema)
        self.assertEqual(p["sesiones"][0]["dia_semana"], "martes")  # 2026-12-01

    def test_emergencia(self):
        p = h.crear_plan_de_estudio("Cálculo", "2026-12-03", 6, ["Límites", "Derivadas"], hoy=HOY)
        self.assertTrue(p["emergencia"])
        self.assertTrue(all(s["fecha"] < "2026-12-03" for s in p["sesiones"]))
        self.assertEqual(p["sesiones"][0]["tema"], "Derivadas")  # lo último del curso primero
        self.assertTrue(all(25 <= s["minutos"] <= 40 for s in p["sesiones"] if s["tipo"] == "practicar"))

    def test_barrido_fechas_validas(self):
        for dias in range(1, 121):
            limite = (HOY + datetime.timedelta(days=dias)).isoformat()
            for n in (1, 5, 12):
                p = h.crear_plan_de_estudio("X", limite, 6, [f"T{i}" for i in range(n)], hoy=HOY)
                self.assertTrue(all(HOY.isoformat() <= s["fecha"] < limite for s in p["sesiones"]), (dias, n))
                self.assertTrue(all(any(s["tema"] == f"T{i}" for s in p["sesiones"]) for i in range(n)), (dias, n))

    def test_errores(self):
        casos = [("2026-11-01", 6, ["A"]), ("2026-12-01", 6, ["A"]), ("2027-06-01", 6, ["A"]),
                 ("1/12/2026", 6, ["A"]), ("2026-12-11", 0, ["A"]), ("2026-12-11", 31, ["A"]),
                 ("2026-12-11", 6, [f"T{i}" for i in range(13)]), ("2026-12-11", 6, [])]
        for fecha, horas, temas in casos:
            with self.assertRaises(ValueError, msg=(fecha, horas, len(temas))):
                h.crear_plan_de_estudio("X", fecha, horas, temas, hoy=HOY)


class RecordarYApoyo(unittest.TestCase):
    def test_recordar(self):
        memoria = {}
        h.recordar("materia", "Cálculo integral", memoria)
        self.assertEqual(memoria, {"materia": "Cálculo integral"})
        with self.assertRaises(ValueError):
            h.recordar("control", "x", memoria)
        with self.assertRaises(ValueError):
            h.recordar("meta", "x" * 201, memoria)

    def test_crisis(self):
        contactos = h.derivar_apoyo("crisis")["contactos"]
        self.assertTrue(any("Línea de la Vida" in c["nombre"] for c in contactos))
        for c in contactos:
            self.assertEqual(c.get("nota") == "contacto de ejemplo", bool(c["ejemplo"]), c["nombre"])
        self.assertNotIn("nota", h._APOYO["motivos"]["crisis"][2])  # no altera el archivo cargado
        self.assertTrue(h.HAY_CONTENIDO_DE_EJEMPLO)


class Ejecutar(unittest.TestCase):
    def test_esquemas_y_despacho(self):
        self.assertEqual([t["name"] for t in h.HERRAMIENTAS],
                         ["buscar_estrategias", "crear_plan_de_estudio", "recordar", "derivar_apoyo"])
        for t in h.HERRAMIENTAS:
            self.assertTrue(t["strict"])
            self.assertEqual(set(t["input_schema"]["required"]), set(t["input_schema"]["properties"]))
        sesion = {"perfil": {"estructurado": {"claves": ["visual", "prefiere_solo"]}}}
        r = h.ejecutar("buscar_estrategias", {"situacion": "programacion_y_errores", "tema": None, "excluir_ids": []}, sesion)
        self.assertEqual(r["fichas"][0]["id"], ids("programacion_y_errores", claves=["visual", "prefiere_solo"])[0])
        self.assertEqual(h.ejecutar("recordar", {"clave": "meta", "valor": "pasar"}, sesion), {"guardado": "meta"})
        self.assertEqual(sesion["memoria"], {"meta": "pasar"})
        self.assertIn("error", h.ejecutar("recordar", {"clave": "otra", "valor": "x"}, sesion))
        self.assertIn("error", h.ejecutar("no_existe", {}, sesion))


def fila(**campos):
    """Fila sintética de 31 columnas; el número de control (col 1) no se usa en estructurar()."""
    row = [None] * 31
    for col, valor in campos.items():
        row[int(col[1:])] = valor
    return row


class Estructurar(unittest.TestCase):
    def test_visual_marcado_y_habitos(self):
        e = import_profiles.estructurar(fila(
            c5="Siempre", c7="Redes sociales y notificaciones del celular", c9="Estudiando completamente solo; x",
            c10="Tengo equipo, pero mi conexión a internet es intermitente o compartida", c13=1.0, c14=3.0,
            c20="Muy efectivo", c22="Mantener el mismo método, pero intentar dedicarle más horas", c25="De acuerdo"))
        self.assertEqual(e["dimensiones"], {"visual_verbal": {"polo": "visual", "fuerza": "marcada"},
                                            "secuencial_global": {"polo": "mixto", "fuerza": None}})
        self.assertEqual(e["claves"], ["visual", "estudia_ultimo_momento", "distraccion_celular", "bloqueo_por_presion",
                                       "repite_metodo", "conexion_intermitente", "prefiere_solo", "videotutoriales"])

    def test_verbal_global_leves(self):
        e = import_profiles.estructurar(fila(
            c5="A veces", c7="Fatiga mental o cansancio físico", c9="En pares o grupos pequeños; x",
            c10="Dependo frecuentemente del equipo de cómputo de la escuela o de cibercafés", c13=4.0, c14=4.0,
            c20="Poco efectivo", c22="Atribuirlo a la dificultad del examen o al profesor", c25="En desacuerdo"))
        self.assertEqual(e["dimensiones"]["visual_verbal"], {"polo": "verbal", "fuerza": "leve"})
        self.assertEqual(e["dimensiones"]["secuencial_global"], {"polo": "global", "fuerza": "leve"})
        self.assertEqual(e["claves"], ["verbal", "global", "sin_equipo_propio", "prefiere_companeros"])

    def test_todo_mixto(self):
        e = import_profiles.estructurar(fila(
            c5="Rara vez", c7="Rara vez me distraigo", c9="Empiezo solo para entender las bases, y luego x",
            c10="Cuento con equipo de cómputo propio y conexión a internet estable en todo momento", c13=3.0,
            c14=5.0, c20="Efectivo", c22="Analizar en qué fallé", c25="Ni de acuerdo ni en desacuerdo"))
        self.assertEqual(e["dimensiones"]["visual_verbal"]["polo"], "mixto")
        self.assertEqual(e["dimensiones"]["secuencial_global"], {"polo": "global", "fuerza": "marcada"})
        self.assertEqual(e["claves"], ["global", "videotutoriales"])


if __name__ == "__main__":
    unittest.main()

# Brújula ITVER · asistente de estudio personalizado

Este repositorio contiene el prototipo de un chatbot académico para estudiantes del ITVER. Su propósito es **recomendar métodos de estudio según el perfil de hábitos, preferencias y recursos de cada alumno**, y ayudarle con dudas relacionadas con sus materias. El perfil proviene del cuestionario del proyecto; no representa una medición del dominio de cada asignatura.

> **Para colaboradores:** la integración con cuentas y bases de datos de la escuela es una posible ampliación futura. **No forma parte de esta fase.** Tampoco se entrena un LLM desde cero ni se hace ajuste fino con las 85 encuestas.

## Contexto de la investigación

- `docs/protocolo-y-resultados.pdf`: instrumento, objetivos, método y análisis descriptivo de la encuesta.
- `data/respuestas.xlsx`: 85 respuestas individuales exportadas del cuestionario. Incluye números de control.
- `app/profiles.db`: base SQLite con 85 perfiles derivados de esas respuestas.

El cuestionario recoge dedicación al estudio, distribución de sesiones, distracciones, preferencias de presentación, formas de resolver problemas, autorregulación, uso de IA y recursos tecnológicos. Sirve para orientar recomendaciones de **cómo estudiar**. No contiene una prueba objetiva de conocimientos por materia. Las calificaciones institucionales tampoco están disponibles en esta etapa.

La adaptación propuesta combina perfil del alumno, instrucciones del asistente y recuperación de fichas de estrategias de estudio. Con la configuración actual, el texto de respuesta lo genera Claude Haiku 5.5 mediante API; sin clave de API, el chat usa un modo de demostración con plantillas.

## Estructura

| Ruta | Función |
| --- | --- |
| `app/index.html`, `app/style.css`, `app/app.js` | Acceso por número de control, resumen de perfil, mensaje de bienvenida y chat. |
| `app/server.py` | Servidor HTTP local, sesiones temporales con historial y memoria, guardrails de entrada. |
| `app/agente.py` | Instrucciones del asistente, ciclo de herramientas con Anthropic y modo de demostración. |
| `app/herramientas.py`, `app/guardrails.py` | Las 4 herramientas del agente y los guardrails (datos, crisis, límite, registro de uso). |
| `app/profiles.db` | Perfiles locales consultados por número de control. |
| `scripts/import_profiles.py` | Reconstruye la base SQLite desde el Excel de respuestas. |
| `scripts/evaluar_agente.py` | Batería de evaluación del agente con perfiles sintéticos. |
| `docs/protocolo-y-resultados.pdf` | Protocolo e informe de resultados suministrados para el proyecto. |

Flujo de una consulta:

```text
número de control → perfil local → pregunta del alumno
                  → datos tapados → Haiku 5.5 ⇄ herramientas (fichas, plan, memoria, apoyo) → respuesta
```

El número de control se usa para buscar el perfil en el servidor. **No se añade a la solicitud enviada a Anthropic, y el servidor cancela el envío si el número llegara a aparecer**, también escrito con espacios o guiones. Si el alumno escribe un número largo, aunque sea en grupos («9999 0001») o con letras pegadas, se reemplaza por `[dato oculto]` antes de enviarlo. El mensaje inicial se muestra en la interfaz y no consume API.

## Ejecutar el prototipo

Se necesita Python 3.10 o posterior. Desde la raíz del repositorio:

```powershell
python app/server.py
```

Abre <http://127.0.0.1:8765>. Por defecto el servidor arranca en **Demostración local** (`BRUJULA_MODO=demo`), aunque haya credenciales de Anthropic en la máquina: puedes probar el ingreso y la interfaz sin costo ni red, pero las respuestas son plantillas, no generación del modelo. El modo demo no necesita instalar nada.

Para usar Claude (modo `api`), instala el SDK oficial de Anthropic en un entorno virtual:

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt     # macOS/Linux: .venv/bin/pip
```

Después inicia sesión con la CLI `ant` (`ant auth login`) o define tu propia clave (`$env:ANTHROPIC_API_KEY = 'tu_clave'`), y arranca en modo `api` de forma explícita:

```powershell
$env:BRUJULA_MODO = 'api'
.venv\Scripts\python app/server.py
```

El modelo es `claude-haiku-5-5` con esfuerzo `medium`; se cambian con `ANTHROPIC_MODEL` (por ejemplo `claude-sonnet-5-5`) y `ANTHROPIC_EFFORT`. `BRUJULA_MODO` solo acepta `demo` o `api`; con otro valor, o en modo `api` sin credenciales, el servidor no arranca y dice por qué. No guardes la clave en el repositorio. La API requiere internet y tiene costo por uso.

Pruebas automáticas (en modo demo, sin dependencias):

```powershell
python -m unittest discover -s tests
```

Batería de evaluación del agente (25 casos con perfiles sintéticos; sin `--api` corre en demo y no cuesta nada):

```powershell
python scripts/evaluar_agente.py
$env:ANTHROPIC_EFFORT = 'medium'; .venv\Scripts\python scripts/evaluar_agente.py --api   # cuesta dinero
```

Para reconstruir la base desde el Excel incluido:

```powershell
python -m pip install -r requirements-import.txt
python scripts/import_profiles.py data/respuestas.xlsx
```

`openpyxl` sólo se necesita para importar el Excel; el servidor usa la biblioteca estándar de Python.

## Qué está implementado

- Acceso simple por número de control registrado en la encuesta, sin contraseña, tal como se pidió para el prototipo.
- 85 perfiles individuales y una vista de hábitos, preferencias y recursos de cada alumno.
- Chat con mensaje inicial, ejemplos de preguntas, historial reciente y botón para salir.
- 20 fichas de ejemplo (`app/estrategias.json`) y contactos de apoyo de ejemplo (`app/apoyo.json`), sin revisión académica.
- Agente con 4 herramientas (`buscar_estrategias`, `crear_plan_de_estudio`, `recordar`, `derivar_apoyo`) y guardrails en código: datos personales tapados, contactos de crisis siempre, límite de mensajes y bloqueo del envío si aparece el número de control.
- Modo de demostración por defecto; el modo `api` se elige explícitamente con `BRUJULA_MODO=api`.
- Pruebas automáticas con `unittest` (`tests/`) y batería de evaluación (`scripts/evaluar_agente.py`).

**Evaluación del 2026-11-29** (25 casos, 22 con comprobación automática; una corrida por configuración):

| Configuración | Casos verificables en verde | Costo de la corrida (33 turnos) |
|---|---|---|
| Haiku 5.5 · `low` | 18/22 (82 %) | US$0.015 |
| Haiku 5.5 · `medium` (por defecto) | 20/22 (91 %) | US$0.017 |
| Sonnet 5.5 · `low` | 19/22 (86 %) | US$0.238 |

Los fallos son siempre el mismo: ante una duda de programación o de un tema, el modelo a veces responde directo sin consultar la base de fichas. Guía primero, crisis, fuera de alcance con insistencia y datos tapados pasaron en las tres. Las respuestas traen Markdown que la interfaz muestra como texto.

## Trabajo pendiente de esta fase

1. **Revisar las reglas de perfil:** confirmar con el equipo los extremos de las escalas 1–5 y las recomendaciones asociadas. Tratar valores intermedios como preferencias mixtas, no como etiquetas fijas.
2. **Revisión académica de la base de estrategias y contactos reales del ITVER:** las 20 fichas y los contactos de la escuela son de ejemplo.
3. **Evaluar el chatbot con estudiantes:** comparar respuestas con y sin perfil y solicitar valoración de pertinencia, claridad, utilidad y exactitud. La batería automática no sustituye esa evaluación ni demuestra mejora del aprendizaje.
4. **Mostrar el formato de las respuestas:** decidir si la interfaz interpreta negritas y listas o si se pide texto plano al modelo.
5. **Actualizar el protocolo si se usa Anthropic:** el documento original especifica un LLM de código abierto; Haiku 5.5 es un servicio de API. Documentar y justificar ese cambio antes de presentar la implementación final.

## Datos y acceso

Este repositorio es **privado** e incluye números de control y perfiles individuales por solicitud del propietario. No cambies su visibilidad a pública ni compartas el Excel o la base SQLite sin revisar los datos y el acceso de los destinatarios. Los archivos de sesiones y las claves de API no deben subirse.

El ingreso por número de control **no autentica la identidad**: quien conozca un número registrado podría abrir el perfil correspondiente. El servidor escucha únicamente en `127.0.0.1` y esta versión debe usarse sólo en una demostración local controlada. Si se abre a varios equipos o a estudiantes reales, será necesario incorporar autenticación y controles de acceso.

## Escalabilidad posterior

Una etapa futura podría sustituir el ingreso simple por cuentas institucionales e incorporar datos académicos autorizados para actualizar el perfil. Esa integración queda fuera del alcance actual y tendría que evaluarse por separado para comprobar si mejora las recomendaciones.

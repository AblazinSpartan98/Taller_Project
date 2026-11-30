# Brújula ITVER · asistente de estudio personalizado

Este repositorio contiene el prototipo de un chatbot académico para estudiantes del ITVER. Su propósito es **recomendar métodos de estudio según el perfil de hábitos, preferencias y recursos de cada alumno**, y ayudarle con dudas relacionadas con sus materias. El perfil proviene del cuestionario del proyecto; no representa una medición del dominio de cada asignatura.

> **Para colaboradores:** la integración con cuentas y bases de datos de la escuela es una posible ampliación futura. **No forma parte de esta fase.** Tampoco se entrena un LLM desde cero ni se hace ajuste fino con las 85 encuestas.

**Contenido:** [Instalación y ejecución local](#instalación-y-ejecución-local) · [Manual de uso](#manual-de-uso) · [Funciones del agente](#funciones-del-agente) · [Pruebas y evaluación](#pruebas-y-evaluación) · [Estructura](#estructura) · [Trabajo pendiente](#trabajo-pendiente-de-esta-fase) · [Datos y acceso](#datos-y-acceso)

## Contexto de la investigación

- `docs/protocolo-y-resultados.pdf`: instrumento, objetivos, método y análisis descriptivo de la encuesta.
- `data/respuestas.xlsx`: 85 respuestas individuales exportadas del cuestionario. Incluye números de control.
- `app/profiles.db`: base SQLite con 85 perfiles derivados de esas respuestas.

El cuestionario recoge dedicación al estudio, distribución de sesiones, distracciones, preferencias de presentación, formas de resolver problemas, autorregulación, uso de IA y recursos tecnológicos. Sirve para orientar recomendaciones de **cómo estudiar**. No contiene una prueba objetiva de conocimientos por materia. Las calificaciones institucionales tampoco están disponibles en esta etapa.

La adaptación propuesta combina perfil del alumno, instrucciones del asistente y recuperación de fichas de estrategias de estudio. Con la configuración actual, el texto de respuesta lo genera Claude Haiku 5.5 mediante API; sin clave de API, el chat usa un modo de demostración con plantillas.

---

## Instalación y ejecución local

### Requisitos

| Necesitas | Para qué | Cómo comprobarlo |
| --- | --- | --- |
| Python 3.10 o posterior | Servidor (solo biblioteca estándar) | `python3 --version` (Windows: `python --version`) |
| Git | Descargar el repositorio | `git --version` |
| Un navegador actual | Usar la app | Chrome, Edge, Firefox o Safari |
| Acceso al repositorio privado | Clonarlo | Pídelo al propietario |

El **modo demostración no necesita instalar nada más** ni conexión a internet (salvo las tipografías, que tienen respaldo del sistema). El modo con Claude requiere además el SDK de Anthropic y credenciales (ver [Modo con Claude](#2-modo-con-claude-opcional-cuesta-dinero)).

### 1. Modo demostración (gratis, sin red)

**macOS / Linux**

```bash
git clone <url-del-repositorio> Taller_Project
cd Taller_Project
python3 app/server.py
```

**Windows (PowerShell)**

```powershell
git clone <url-del-repositorio> Taller_Project
cd Taller_Project
python app/server.py
```

Abre <http://127.0.0.1:8765>. La barra superior debe decir **Demostración**. El servidor arranca en demostración por defecto (`BRUJULA_MODO=demo`) aunque haya credenciales de Anthropic en la máquina: nunca gasta por accidente. Las respuestas son plantillas armadas con las mismas herramientas que usa el modelo.

Para detener el servidor: `Ctrl + C` en la terminal.

**Número de control para probar.** El acceso pide un número registrado en la encuesta. Para obtener uno de la base local sin escribirlo en ningún archivo:

```bash
python3 -c "import sqlite3; print(sqlite3.connect('app/profiles.db').execute('select control from profiles limit 1').fetchone()[0])"
```

(En Windows usa `python` en lugar de `python3`.)

### 2. Modo con Claude (opcional, cuesta dinero)

Instala el SDK oficial de Anthropic en un entorno virtual:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt          # Windows: .venv\Scripts\pip install -r requirements.txt
```

Lo más cómodo es un archivo `.env` en la raíz del repositorio, que `app/server.py` lee al arrancar (en cualquier sistema). Copia `.env.example` como `.env` y pon tu clave:

```
BRUJULA_MODO=api
ANTHROPIC_API_KEY=tu_clave
```

`.env` está en `.gitignore`, así que la clave se queda solo en tu máquina. Lo que definas en la terminal gana sobre el archivo: con `.env` en modo `api`, `BRUJULA_MODO=demo python3 app/server.py` arranca en demo sin gastar.

Si no quieres archivo, inicia sesión con la CLI `ant` (`ant auth login`) o define tu clave en la terminal, y arranca en modo `api` de forma explícita:

```bash
export ANTHROPIC_API_KEY='tu_clave'                # Windows: $env:ANTHROPIC_API_KEY = 'tu_clave'
BRUJULA_MODO=api .venv/bin/python app/server.py    # Windows: $env:BRUJULA_MODO = 'api'; .venv\Scripts\python app/server.py
```

| Variable | Valores | Por defecto |
| --- | --- | --- |
| `BRUJULA_MODO` | `demo` o `api` | `demo` |
| `ANTHROPIC_MODEL` | p. ej. `claude-haiku-5-5`, `claude-sonnet-5-5` | `claude-haiku-5-5` |
| `ANTHROPIC_EFFORT` | `low`, `medium`, … | `medium` |
| `ANTHROPIC_API_KEY` | tu clave (o la sesión de `ant`) | — |

Con un `BRUJULA_MODO` distinto de `demo` o `api`, o en modo `api` sin credenciales, el servidor no arranca y dice por qué. **No guardes la clave en ningún archivo versionado** (solo en `.env`). Con Haiku 5.5 un turno cuesta alrededor de US$0.0005.

### 3. Reconstruir la base de perfiles (opcional)

`app/profiles.db` ya viene incluida. Solo si cambias el Excel o las reglas de perfil:

```bash
python3 -m pip install -r requirements-import.txt  # openpyxl; mejor dentro de un entorno virtual
python3 scripts/import_profiles.py data/respuestas.xlsx
```

Esto **sobrescribe** `app/profiles.db`.

### Problemas comunes

| Síntoma | Causa y solución |
| --- | --- |
| `Address already in use` al arrancar | Ya hay un servidor en el puerto 8765. Ciérralo (`Ctrl + C` en su terminal) o en macOS/Linux: `pkill -f app/server.py` |
| `python3: command not found` | En Windows el comando es `python`. Si tampoco existe, instala Python 3.10+ desde python.org |
| «Tu sesión terminó. Vuelve a ingresar.» | Las sesiones viven en memoria: al reiniciar el servidor se pierden. Vuelve a escribir tu número |
| «No encontramos ese número en la encuesta.» | El número no está entre las 85 respuestas de la encuesta |
| La barra dice **Sin conexión** | El navegador no alcanza el servidor: revisa que siga corriendo y que la dirección sea `127.0.0.1:8765` |
| El servidor no arranca en modo `api` | Faltan el SDK (`requirements.txt` en `.venv`) o las credenciales; el mensaje lo indica |

---

## Manual de uso

### Acceso

1. Escribe el **número de control** que registraste en la encuesta y pulsa **Entrar al chat**.
2. El servidor busca tu perfil en la base local y abre una sesión temporal. El número **no se envía al modelo de IA**.

El ingreso no lleva contraseña: es un prototipo para demostración local (ver [Datos y acceso](#datos-y-acceso)).

### Tu perfil de estudio

Muestra hasta siete datos de tu encuesta: semestre, hábitos, preferencias y recursos. El asistente los usa para ajustar sus sugerencias, nunca para etiquetarte; siempre puedes pedir otra forma de aprender un tema.

- **En computadora** aparece como panel a la izquierda del chat.
- **En teléfono o ventana angosta** (menos de 820 px) se abre con el botón **Tu perfil** y se cierra con la ×, tocando fuera del panel o con `Esc`.

### Chat de estudio

- Escribe tu duda y pulsa **Enter** para enviar (**Shift + Enter** hace salto de línea). Máximo 2000 caracteres por mensaje.
- Al inicio hay tres sugerencias para empezar: planear un examen, entender programación y mejorar la concentración.
- El asistente solo atiende **temas de estudio**: materias, tareas, hábitos, organización y dudas de código. Lo demás lo redirige con amabilidad.
- Si escribes datos personales largos (números de 6 o más dígitos, correos), se reemplazan por `[dato oculto]` antes de enviarse.

### Plan de estudio

Si pides organizarte para un examen o una entrega, la respuesta incluye una tarjeta **Tu plan de estudio**: una ruta de días con el tema, el tipo de sesión (aprender, practicar, repasar) y los minutos de cada una. Con menos de tres días aparece como **Plan de emergencia**. Las fechas las calcula el código, no el modelo.

### Contactos de apoyo

Si un mensaje expresa angustia fuerte o pensamientos de hacerse daño, la respuesta muestra primero la tarjeta **Personas que pueden ayudarte** con teléfonos que se pueden marcar desde el celular. También aparece si pides algo que solo resuelve una persona de la escuela (trámites, calificaciones). Los contactos del ITVER son **de ejemplo** y lo indican; los de crisis nacionales son reales.

### Límites de la sesión

| Límite | Qué pasa |
| --- | --- |
| Más de 6 mensajes en un minuto | «Vas muy rápido. Espera un minuto y vuelve a escribir.» |
| 40 mensajes por sesión | Hay que salir y volver a ingresar |
| 20 turnos de conversación | La sesión se cierra para no alargar el contexto; vuelve a ingresar |

### Salir

**Salir** (arriba a la derecha) cierra la sesión en el servidor y borra los datos de la pestaña.

---

## Funciones del agente

Brújula es un agente con un ciclo de herramientas: el modelo decide qué necesita y el código lo resuelve de forma determinista, sin red. En modo demostración se usan las mismas herramientas con reglas en lugar del modelo.

```text
número de control → perfil local → pregunta del alumno
                  → datos tapados → Haiku 5.5 ⇄ herramientas (fichas, plan, memoria, apoyo) → respuesta
```

### Herramientas

| Herramienta | Qué hace | Detalles |
| --- | --- | --- |
| `buscar_estrategias` | Devuelve hasta 3 fichas de estrategias de estudio para la situación del alumno, con cuándo usarlas, la acción concreta, por qué funciona, la fuente y el ajuste a su perfil | 8 situaciones: preparar examen, proyecto o entrega, concentración, entender un tema, programación y errores, memorizar, poca conexión, motivación y presión. 20 fichas en `app/estrategias.json`. La pregunta manda; el perfil solo ordena. No repite fichas ya dadas en la sesión |
| `crear_plan_de_estudio` | Calcula un calendario distribuido hasta la fecha del examen o entrega, con sesiones de aprender, practicar y repasar | Materia, fecha límite (hasta 120 días), horas por semana (1 a 30) y hasta 12 temas. Ninguna sesión cae el día límite. La interfaz lo muestra como tarjeta |
| `recordar` | Guarda un dato que el alumno dijo para no volver a preguntarlo | Solo `materia`, `fecha_examen`, `dificultad` y `meta`, hasta 200 caracteres. Vive en la sesión y se borra al salir |
| `derivar_apoyo` | Devuelve contactos de apoyo | Motivos: crisis, bienestar emocional, trámite escolar, calificaciones. Contactos en `app/apoyo.json` |

### Guardrails (en código, no solo en el prompt)

| Guardrail | Qué protege |
| --- | --- |
| Datos tapados | Correos y números de 6 o más dígitos (también en grupos como «9999 0001» o con letras pegadas) se cambian por `[dato oculto]` antes de enviarse |
| Bloqueo del número de control | Antes de cada envío a Anthropic se revisa el cuerpo completo; si aparece el número de control del alumno, con o sin separadores, **no se envía** |
| Historial en el servidor | El historial vive en la sesión del servidor; lo que mande el navegador se ignora |
| Contactos de crisis siempre | Si el mensaje indica crisis, el servidor agrega los contactos aunque el modelo no los pida |
| Límite de mensajes | 6 por minuto y 40 por sesión |
| Alcance académico | Las instrucciones del asistente limitan los temas a lo académico y piden guiar antes de dar la respuesta completa |
| Rechazos y fallas | Si el modelo rechaza, se corta o la API falla tras reintentar, el alumno recibe un mensaje fijo y claro |
| Registro de uso | `logs/uso.jsonl` guarda una línea por turno (modo, modelo, tokens, herramientas, costo), **nunca** el texto, el número ni la sesión |
| Contenido de ejemplo marcado | Fichas y contactos de ejemplo llevan una nota visible |

### Modos

| | Demostración (`demo`) | Claude (`api`) |
| --- | --- | --- |
| Respuestas | Plantillas con las herramientas reales | Generadas por Claude Haiku 5.5 (o el modelo elegido) |
| Red y costo | Ninguno | Internet y costo por uso |
| Se activa | Por defecto | Solo con `BRUJULA_MODO=api` |

---

## Pruebas y evaluación

Pruebas automáticas (modo demo, sin dependencias): humo del servidor, guardrails, herramientas, agente con cliente falso y la batería en demo.

```bash
python3 -m unittest discover -s tests
```

Batería de evaluación del agente (25 casos con perfiles sintéticos; sin `--api` corre en demo y no cuesta nada):

```bash
python3 scripts/evaluar_agente.py
ANTHROPIC_EFFORT=medium .venv/bin/python scripts/evaluar_agente.py --api   # cuesta dinero (~US$0.02 con Haiku)
```

**Evaluación del 2026-11-29** (25 casos, 22 con comprobación automática; una corrida por configuración):

| Configuración | Casos verificables en verde | Costo de la corrida (33 turnos) |
|---|---|---|
| Haiku 5.5 · `low` | 18/22 (82 %) | US$0.015 |
| Haiku 5.5 · `medium` (por defecto) | 20/22 (91 %) | US$0.017 |
| Sonnet 5.5 · `low` | 19/22 (86 %) | US$0.238 |

Los fallos son siempre el mismo: ante una duda de programación o de un tema, el modelo a veces responde directo sin consultar la base de fichas. Guía primero, crisis, fuera de alcance con insistencia y datos tapados pasaron en las tres. Las respuestas traen Markdown que la interfaz muestra como texto.

## Estructura

| Ruta | Función |
| --- | --- |
| `app/index.html`, `app/style.css`, `app/app.js` | Interfaz sin framework: acceso, perfil, chat, plan de estudio y contactos; responsiva de teléfono a escritorio |
| `app/server.py` | Servidor HTTP local (solo `127.0.0.1:8765`), sesiones temporales con historial y memoria, guardrails de entrada |
| `app/agente.py` | Instrucciones del asistente, ciclo de herramientas con Anthropic y modo de demostración |
| `app/herramientas.py`, `app/guardrails.py` | Las 4 herramientas del agente y los guardrails |
| `app/estrategias.json`, `app/apoyo.json` | 20 fichas de estrategias y contactos de apoyo (de ejemplo) |
| `app/profiles.db` | Perfiles locales consultados por número de control |
| `scripts/import_profiles.py` | Reconstruye la base SQLite desde el Excel de respuestas |
| `scripts/evaluar_agente.py` | Batería de evaluación del agente con perfiles sintéticos |
| `tests/` | Pruebas automáticas con `unittest` |
| `docs/protocolo-y-resultados.pdf` | Protocolo e informe de resultados suministrados para el proyecto |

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

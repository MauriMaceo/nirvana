# Madison

Asistente personal de inteligencia artificial para apoyo técnico en
electrónica, matemáticas, programación, microcontroladores, FPGA y KiCad.
Proyecto modular, local-first, con fallback a la nube. Diseñado para
reinstalarse en otra máquina.

---

## 1. Objetivo

Construir un asistente técnico personal con las siguientes capacidades
(actuales y futuras):

- Conversación con modelos locales y online, con enrutamiento automático.
- Agente con acceso controlado a archivos del usuario (sandbox).
- Voz: síntesis (TTS) y, más adelante, reconocimiento (STT).
- Análisis de documentos técnicos (datasheets, apuntes, código).
- Integración futura con KiCad (esquemáticos y hojas de trabajo).
- Todo con software libre, con posibilidad de añadir proveedores de pago
  en el futuro sin reescribir la arquitectura.

---

## 2. Estado actual del proyecto

### Verificado y funcionando

- Sistema base limpio y actualizado.
- Python 3.13 con entorno virtual aislado en `.venv/`.
- Git con historial de commits significativos.
- Proveedor local: Ollama + Qwen3 1.7B (offline, privacidad).
- Proveedor online: Groq + Qwen3.8 27B (~70-200 ms).
- Función unificada `ask()` con tres modos y fallback automático.
- Agente con tool calling: lee archivos del workspace.
- Sandbox de seguridad probado (bloquea rutas fuera del workspace y
  archivos sensibles por denylist).
- Interfaz gráfica Tkinter funcional con:
  - Área de respuesta scrollable.
  - Cuadro de entrada + botón Enviar (o Enter).
  - Selector de proveedor (groq / local / auto).
  - Indicador "Pensando..." en cursiva mientras espera.
  - Botón 🔊 para leer la última respuesta en voz alta.
- TTS del sistema funcionando vía `speech-dispatcher` + `espeak-ng`.
- Lanzador de escritorio (menú de aplicaciones) y script CLI `madison`.

### Pendiente

- Panel derecho completo (slider de thinking, indicador más visible).
- Historial de conversación (que `ask()` recuerde mensajes previos).
- Manejo explícito del error 429 (cuota Groq).
- Herramienta `escribir_archivo` con confirmación humana.
- Herramienta `listar_directorio`.
- `leer_pdf` con Docling (para datasheets).
- Piper como motor de `speech-dispatcher` (mejora de calidad de voz).
- STT (reconocimiento de voz).
- Integración con KiCad vía servidor MCP.
- Tests automatizados con `pytest`.

---

## 3. Entorno

- **Sistema:** LMDE 7 (gigi), base Debian 13 (trixie).
- **Arquitectura:** x86_64, kernel 6.12.
- **Hardware:** Dell Inspiron 5493.
  - CPU: Intel Core i3-1005G1 (2 núcleos / 4 hilos).
  - RAM: ~7.4 GiB utilizables (ampliación a 16 GB prevista).
  - Disco: 226 GB, amplio espacio libre.
- **Python:** 3.13.5 (siempre dentro de `.venv/`).
- **Git:** 2.47.3, rama principal `main`.

---

## 4. Estructura del repositorio

    ~/madison/
    ├── .env                  (local, ignorado por Git)
    ├── .env.example          (plantilla versionada)
    ├── .gitignore
    ├── README.md
    ├── requirements.txt
    ├── docs/
    ├── scripts/
    │   ├── madison           (lanzador CLI copiado a ~/.local/bin/)
    │   └── madison.desktop   (lanzador de escritorio)
    ├── tests/
    ├── workspace/            (sandbox del agente, ignorado por Git)
    └── src/
        └── madison/
            ├── __init__.py
            ├── providers/
            │   ├── __init__.py   (función ask())
            │   ├── groq.py       (cliente Groq)
            │   └── ollama.py     (cliente Ollama)
            ├── agent/
            │   ├── __init__.py
            │   ├── safety.py     (sandbox y denylist)
            │   ├── tools.py      (herramientas disponibles)
            │   └── loop.py       (bucle del agente)
            ├── voice/
            │   ├── __init__.py
            │   └── tts.py        (cliente speech-dispatcher)
            └── ui/
                ├── __init__.py
                └── main.py       (ventana Tkinter)

---

## 5. Proveedores de conversación

### Activos

| Proveedor | Modelo | Rol | Notas |
| :--- | :--- | :--- | :--- |
| Ollama (local) | qwen3:1.7b | Privacidad, offline, respaldo | ~15 tok/s. `thinking=True` NO es viable en este hardware (>40 s y no completa). |
| Groq (online) | qwen/qwen3.8-27b | Motor principal de conversación y razonamiento técnico | Latencia ~70-200 ms. `reasoning_effort="none"` para velocidad. |

### Estrategia

- **Groq** para el grueso del uso: rapidez, tool calling, cálculos.
- **Ollama local** para privacidad, sin internet y como respaldo.
- `ask(provider="auto")` intenta Groq primero; si falla (sin red, cuota
  agotada, clave inválida), cae automáticamente a Ollama local.

### Nota importante sobre el plan gratuito de Groq

El plan gratuito de Groq con `qwen/qwen3.8-27b` permite **1000 tokens de
salida por minuto (OTPM)**. Por eso `providers/groq.py` y `agent/loop.py`
usan `max_tokens=500` explícito. Eso permite ~2 peticiones por minuto en
condiciones normales. Si se excede, la API devuelve error 429 y hay que
esperar ~60 segundos antes de reintentar.

### Proveedores abandonados

- **Gemini:** probado con clave `AQ.` (formato nuevo) usando la cabecera
  `x-goog-api-key`. Funcionó, pero se descartó por cuota muy limitada
  (~20 peticiones/día en Flash estándar). No está integrado en el código.

---

## 6. Arquitectura del código

### `providers/__init__.py` — función `ask()`

    def ask(prompt: str, provider: str = "auto", thinking: bool = False) -> str

- `provider="groq"`  → solo Groq.
- `provider="local"` → solo Ollama (fuerza `thinking=False`).
- `provider="auto"`  → intenta Groq; si falla, cae a local con aviso.

Es la abstracción central: el resto de Madison no sabe qué proveedor
está detrás. Para añadir OpenAI o Anthropic en el futuro, basta con
crear `providers/openai.py` con la misma interfaz y añadir una rama en
`ask()`.

### `agent/safety.py` — sandbox

El agente SOLO puede operar dentro de `~/madison/workspace/`.

- `WORKSPACE = (Path.home() / "madison" / "workspace").resolve()`
- `safe_path(ruta_usuario)`: resuelve la ruta y verifica que sea
  descendiente del workspace. Bloquea `..`, rutas absolutas, enlaces
  simbólicos y cualquier intento de escape.
- `DENYLIST_PATTERNS`: bloquea `.env`, `*.key`, `*.pem`, `*api_key*`,
  `*Api Key*`, `*.bak` incluso dentro del workspace.
- `leer_texto(p, max_lineas=500)`: lectura con límite de líneas.
- `confirmar_escritura(p, contenido)`: pide confirmación humana.

Probado con 7 casos de prueba (2 OK + 5 bloqueados).

### `agent/tools.py` — herramientas

Actualmente solo `leer_archivo(ruta, max_lineas=200)`.

- Todas las herramientas pasan por `safety.safe_path()`.
- Devuelven strings legibles en lugar de lanzar excepciones:
  `[PERMISO DENEGADO]`, `[NO EXISTE]`, `[ES DIRECTORIO]`, `[ERROR]`.
- El registro `TOOLS` incluye `function` y `schema` (formato OpenAI).
- Para añadir herramientas nuevas: definir función + añadir entrada en
  `TOOLS`. El bucle `loop.py` no cambia.

### `agent/loop.py` — bucle del agente

    def run(prompt: str, max_rondas: int = 4) -> str

1. Envía prompt + schemas de herramientas a Groq.
2. Si Groq pide `tool_calls`, ejecuta cada herramienta con `tools.ejecutar()`.
3. Devuelve el resultado al modelo como `role="tool"`.
4. Repite hasta que el modelo genere respuesta final (sin `tool_calls`)
   o se alcance `max_rondas`.

- `MAX_TOKENS_RESPUESTA = 500` (respeta el OTPM del plan gratuito).
- `reasoning_effort="none"` (respuestas rápidas; thinking local no es
  viable por hardware).
- Imprime `[ronda N] herramienta(args) -> resultado` para debug.

### `voice/tts.py` — síntesis de voz

- Usa `spd-say` (speech-dispatcher del sistema) vía `subprocess`.
- `hablar(texto, esperar=False)`: envía texto, no bloquea por defecto.
- `detener()`: interrumpe discurso en curso.
- Ventaja arquitectónica: Madison no carga motor TTS. Cualquier app del
  sistema usa el mismo servicio. Cambiar de `espeak-ng` a `piper` es
  transparente para Madison.
- `speech-dispatcher` en LMDE usa socket activation: parece "inactive"
  hasta que algo lo invoca.

### `ui/main.py` — interfaz gráfica

- Tkinter (incluido en Python, ~1 MB, sin dependencias externas).
- Ventana 800x600 con:
  - Área de respuesta (ScrolledText, solo lectura).
  - Indicador "Pensando..." en cursiva.
  - Selector de proveedor (combobox groq/local/auto).
  - Cuadro de entrada + botón Enviar.
  - Botón 🔊 para hablar la última respuesta.
- El backend se ejecuta en un **hilo separado** (`threading.Thread`,
  `daemon=True`). Los callbacks a la UI usan `root.after(0, ...)` para
  ser thread-safe.
- El botón 🔊 empieza deshabilitado y se activa solo cuando hay respuesta.

### Lanzadores

- `~/.local/bin/madison` — script CLI. Activa venv, ajusta PYTHONPATH,
  ejecuta `python -m madison.ui.main`. Copia versionada en
  `scripts/madison`.
- `~/.local/share/applications/madison.desktop` — entrada del menú de
  aplicaciones. Copia versionada en `scripts/madison.desktop`.
- `~/.local/bin` debe estar en `PATH`. Se añade con:
  `export PATH="$HOME/.local/bin:$PATH"` en `~/.bashrc`.

---

## 7. Uso rápido

### Lanzar la UI

    madison

O desde el menú de aplicaciones (buscar "Madison").

### Probar el TTS aislado

    cd ~/madison
    source .venv/bin/activate
    PYTHONPATH=src python -m madison.voice.tts "Hola, soy Madison"

### Probar el sandbox

    PYTHONPATH=src python -m madison.agent.safety

Debe mostrar 2 casos `OK` y 5 casos `BLOQ`.

### Probar las herramientas del agente

    PYTHONPATH=src python -m madison.agent.tools

Debe leer `prueba.txt` y bloquear `../.env`.

### Probar el agente completo desde consola

    PYTHONPATH=src python -c "from madison.agent.loop import run; print(run('Lee prueba.txt y dime qué contiene'))"

### Probar un proveedor directamente

    # Groq
    PYTHONPATH=src python -c "from madison.providers.groq import chat; print(chat('Hola', max_tokens=200))"

    # Ollama local
    PYTHONPATH=src python -m madison.providers.ollama "Hola"

    # Enrutamiento con fallback
    PYTHONPATH=src python -c "from madison.providers import ask; print(ask('Hola'))"

---

## 8. Portabilidad y reinstalación

### Dependencias del sistema (Debian/Ubuntu/LMDE)

    sudo apt update
    sudo apt install -y git python3.13-venv python3-tk speech-dispatcher-utils

- `python3.13-venv`: aporta `ensurepip` para que los venv tengan pip.
- `python3-tk`: Tkinter para la UI (no viene con Python en Debian).
- `speech-dispatcher-utils`: `spd-say` para TTS.

### Dependencias de Python

    python3 -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt

Contenido de `requirements.txt`:

    groq>=0.15.0
    python-dotenv>=1.0.0
    ollama>=0.4.0

### Modelos locales

    ollama pull qwen3:1.7b

Ocupa ~1.1 GB y se sirve en `127.0.0.1:11434`.

### Claves API

Las claves NO se guardan en el repositorio. Cada máquina las tiene en
archivos locales con permisos 600, fuera del árbol del proyecto:

- Groq: `~/.groq_key` (opcional como respaldo)

El código carga la clave desde un archivo `.env` local (ignorado por
Git). Plantilla disponible en `.env.example`:

    GROQ_API_KEY=tu_clave_aqui
    OLLAMA_HOST=http://127.0.0.1:11434

### Lanzadores (tras reinstalar)

    cp ~/madison/scripts/madison ~/.local/bin/madison
    chmod +x ~/.local/bin/madison
    cp ~/madison/scripts/madison.desktop ~/.local/share/applications/
    chmod +x ~/.local/share/applications/madison.desktop
    update-desktop-database ~/.local/share/applications

Asegurar que `~/.local/bin` está en PATH (añadir a `~/.bashrc`):

    export PATH="$HOME/.local/bin:$PATH"

---

## 9. Reglas de desarrollo

- No instalar paquetes de Python fuera del entorno virtual.
- No usar `sudo pip` ni `get-pip.py`.
- No guardar claves, tokens ni credenciales en el repositorio.
- Verificar cada proveedor con `curl` o script antes de escribir código
  que lo use.
- Avanzar por etapas, comprobando cada una antes de la siguiente.
- El thinking local (Qwen3 1.7B) no se usa: es demasiado lento en este
  hardware.
- Los comandos van en la terminal; el código Python va en archivos
  `.py` o dentro de `python -c "..."`. Nunca pegar Python suelto en
  bash.
- Para escribir archivos grandes con heredoc, usar delimitador
  `FIN_README` (o similar) y evitar backticks anidados; usar
  indentación de 4 espacios para bloques de código en Markdown.

---

## 10. Historial de hitos (Git)

Commits principales (en orden):

- `c0ee515` Commit inicial: estructura base de Madison.
- `a65fc9e` Estructura de paquetes y .gitignore reforzado.
- `0d42cb2` / `48d4769` README completo con estado actual.
- `29b5c45` Cliente mínimo de Groq con `chat()` y carga de `.env`.
- `9f1477d` Cliente de Ollama con misma interfaz que Groq.
- `502a3aa` Enrutamiento `ask()` con Groq, local y fallback automático.
- `9980e98` Sandbox `safe_path()`, denylist y confirmación de escritura.
- `3de7374` Bucle con tool calling, `leer_archivo` y límite de tokens.
- (posterior) Fix `max_tokens=500` en `groq.py` por límite OTPM.
- (posterior) Esqueleto UI Tkinter + TTS con botón 🔊.
- (posterior) Scripts de lanzamiento (CLI y `.desktop`).

---

## 11. Roadmap (siguiente sesiones)

Orden sugerido, cada hito funcional y commiteable:

1. **Panel derecho completo.** Slider de thinking, indicador "Pensando..."
   más visible, botón de grabar (deshabilitado hasta STT).
2. **Historial de conversación.** Que `ask()` y `loop.run()` acepten
   historial de mensajes para mantener contexto entre turnos.
3. **Manejo explícito del 429.** Detectar `RateLimitError`, mostrar
   mensaje claro en UI y sugerir cambiar a local.
4. **Herramienta `escribir_archivo`.** Con confirmación humana y backup
   `.bak` automático.
5. **Herramienta `listar_directorio`.**
6. **Piper como motor de `speech-dispatcher`.** Instalar y configurar
   a nivel sistema. Madison no cambia; el servicio del sistema usa Piper
   en lugar de espeak-ng.
7. **`leer_pdf` con Docling.** Para datasheets y apuntes en PDF. Local,
   MIT, buena con tablas.
8. **Visión de Groq** para esquemas de datasheets (3 imágenes por
   petición).
9. **STT.** Reconocimiento de voz, misma arquitectura de servicio del
   sistema.
10. **KiCad vía servidor MCP.** Leer/modificar `.kicad_sch` con
    validación.
11. **Tests con `pytest`.** Cobertura de `safety.py`, `tools.py`,
    `loop.py`.
12. **Memoria persistente / RAG.** Índice vectorial local para
    conversaciones y documentos a largo plazo.

---

## 12. Limitaciones conocidas (honestas)

- **Groq free tier:** 1000 OTPM. `max_tokens=500` permite ~2 peticiones
  por minuto. Para uso interactivo normal es suficiente; para pruebas
  intensivas, alternar con Ollama local.
- **Ollama `thinking=True`:** >40 s y no completa la respuesta en este
  hardware. No usar. Para razonamiento, Groq.
- **Qwen3 1.7B local:** capacidad limitada. Bueno para definiciones
  básicas, no para análisis técnico profundo. Groq Qwen3.8 27B es el
  motor principal.
- **Sin historial de conversación todavía:** cada `ask()`/`run()` empieza
  de cero. Pendiente en el roadmap.
- **Agente solo lee, no escribe todavía:** `escribir_archivo` está en
  roadmap, con confirmación humana.
- **Madison no es Jarvis:** es un asistente técnico personal. No tiene
  conciencia situacional ni razonamiento general. Amplifica lo que el
  usuario ya sabe hacer.

---

## 13. Filosofía del proyecto

- **Local-first con fallback:** privacidad y resiliencia. Groq para
  potencia, Ollama para independencia.
- **Seguridad desde el día uno:** sandbox y denylist antes que
  funcionalidades. Un agente que puede tocar archivos sin límites es un
  peligro.
- **Abstracción de proveedores:** el resto de Madison no sabe con quién
  habla. Cambiar de modelo (o añadir uno de pago) es un archivo nuevo en
  `providers/`.
- **Modularidad:** `providers/`, `agent/`, `voice/`, `ui/` crecen por
  separado. Cambios en una capa no rompen las demás.
- **Iteración honesta:** hitos pequeños, probados, commiteados. Nada de
  escribir 500 líneas y esperar que funcione.

---

## 14. Licencia

Pendiente de definir.

## 15. Hito futuro: voz condicional (hablar solo cuando hablas)

Requisito del usuario: Madison debe hablar solo cuando la entrada
proviene de voz. Si la entrada es texto, responde solo en la bandeja
de texto.

### Lógica

- Entrada por botón 🎤 (voz) → transcribir con STT → `ask()` → `hablar(respuesta)`.
- Entrada por Enter/Enviar (texto) → `ask()` → solo texto en la UI.
- Botón 🔊 sigue siendo manual, para forzar TTS sobre una respuesta de texto.

### Piezas necesarias

1. **STT local.** Motores viables en este hardware:
   - Vosk (small-es, ~50 MB, ~200 MB RAM, muy rápido, calidad aceptable).
   - whisper.cpp (small, ~500 MB, 3-8 s por frase, mejor calidad).
   - faster-whisper (small, 1-2 GB RAM, 1-3 s, excelente; reservado para 16 GB).
2. **Captura de micrófono.** `sounddevice` + VAD (detección de silencio
   para parar la grabación automáticamente). Alternativa: botón pulsar
   para empezar / pulsar para parar.
3. **Integración en UI.** Botón 🎤 junto a Enviar. Hilo separado para
   no bloquear. Bandera `modo_voz` por mensaje.
4. **TTS condicional.** En `_mostrar_respuesta`: `if modo_voz: hablar(respuesta)`.

### Estimación

1-2 sesiones de 1 hora. La captura de audio y el VAD son la parte con
más sorpresas (permisos, dispositivos, ruido de fondo).

### Orden recomendado

1. Historial de conversación (30 min).
2. Panel derecho completo (20 min).
3. STT con botón 🎤 (1-2 sesiones).
4. TTS condicional (5 min, una vez exista STT).
5. Piper como motor de speech-dispatcher (30 min).

### Voz TTS: Daniela (Piper, es_AR)

Madison usa Piper con la voz `es_AR-daniela-high` y prosodia ajustada
(length_scale=1.1, noise_scale=0.5, noise_w=0.9). La carpeta `voices/`
está en `.gitignore` (pesa ~109 MB). Para descargarla en una máquina nueva:

    mkdir -p ~/madison/voices
    cd ~/madison/voices
    wget -c "https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/es/es_AR/daniela/high/es_AR-daniela-high.onnx" -O es_AR-daniela-high.onnx
    wget -c "https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/es/es_AR/daniela/high/es_AR-daniela-high.onnx.json" -O es_AR-daniela-high.onnx.json

Si Piper no está disponible o la voz no existe, `tts.py` cae
automáticamente a `spd-say` (espeak-ng).

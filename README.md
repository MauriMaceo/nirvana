# Madison

Asistente personal de inteligencia artificial para apoyo técnico en
electrónica, matemáticas, programación, microcontroladores, FPGA y KiCad.
Proyecto modular, local-first, con fallback a la nube. Diseñado para
reinstalarse en otra máquina.

---

## 1. Objetivo

Construir un asistente técnico personal con las siguientes capacidades:

- Conversación con modelos locales y online, con enrutamiento automático.
- Agente con acceso controlado a archivos del usuario (sandbox).
- Voz: síntesis (TTS) con Piper y reconocimiento (STT) con Vosk.
- Voz condicional: responder por audio solo cuando la entrada es por voz.
- Análisis de documentos técnicos (datasheets, apuntes, código).
- Respuestas pedagógicas en cascada (breve + opciones para profundizar).
- Ecuaciones descritas verbalmente y renderizadas con Unicode.
- Integración futura con KiCad (esquemáticos y hojas de trabajo).
- Todo con software libre, con posibilidad de añadir proveedores de pago
  en el futuro sin reescribir la arquitectura.

---

## 2. Estado actual del proyecto

### Verificado y funcionando

- Sistema base limpio y actualizado.
- Python 3.13 con entorno virtual aislado en `.venv/` (creado con
  `--system-site-packages` para acceder a PyGObject).
- Git con historial de commits significativos.
- Proveedor local: Ollama + Qwen3 1.7B (offline, privacidad).
- Proveedor online: Groq + Qwen3.8 27B (~70-200 ms).
- Función unificada `ask()` con cuatro modos: groq, local, auto, agente.
- Agente con tool calling: lee archivos del workspace.
- Sandbox de seguridad probado (bloquea rutas fuera del workspace y
  archivos sensibles por denylist).
- Historial de conversación con sliding window de 20 mensajes por sesión.
- **Interfaz gráfica PyGObject (GTK3)** con:
  - Aspecto nativo del tema GTK del sistema (Cinnamon).
  - Tarjeta del chat (rectángulo blanco redondeado sobre fondo pastel).
  - Fila inferior con 5 controles independientes redondeados:
    [Proveedor] [Entry] [Enviar] [🎤] [⚙].
  - Popover del proveedor con 4 opciones (Agente / Local / API model / Auto)
    en color de énfasis.
  - Fondo pastel medio, ajustable por tema (morado o pinky).
  - Ventana de configuración con: slider de zoom (100%–200%, pasos de 5%)
    y selector de tema con dos swatches de color.
  - Etiquetas diferenciadas: usuario en negro/negrita, asistente indentado.
  - Separador visual entre intercambios.
- **Renderizado de Markdown**:
  - `**negrita**` → negrita real.
  - `*itálica*` → cursiva real.
  - `` `código` `` → fondo gris monospace.
  - `$$ecuación$$` → fuente Noto Sans Math, cursiva, color morado.
  - `$ecuación$` inline → mismo tratamiento.
  - LaTeX crudo sin dólares → detectado y convertido automáticamente.
  - **Matrices** (`\begin{pmatrix}...\end{pmatrix}`) → brackets Unicode
    (`⎛ ⎞`, `⎡ ⎤`, `│ │`, `⎧ ⎫`).
- **Cascada condicional** en el SYSTEM_PROMPT:
  - Preguntas técnicas → explicación breve + opciones para profundizar.
  - Preguntas casuales (chistes, cuentos) → respuesta directa sin opciones.
- **Auto-continuación** cuando la respuesta se corta por límite de tokens.
  - Default: `max_tokens=600`, `max_continuaciones=3` (hasta 1800 tokens).
  - Configurable por env var: `MADISON_MAX_TOKENS` y `MADISON_MAX_CONT`.
- **Ecuaciones descritas verbalmente**: el modelo genera primero una
  descripción en palabras y luego la ecuación visual entre `$$...$$`.
- **STT con Vosk** (reconocimiento de voz):
  - Captura de micrófono con `sounddevice` en 16 kHz mono.
  - VAD usando el propio Vosk (parciales en vivo + detección de silencio).
  - CHUNK_SIZE=2000 (0.125 s), SILENCIO_MAX=1.0 s, SILENCIO_INICIAL=2.5 s.
  - Latencia ~1.2 s desde que callas hasta la transcripción final.
- **Voz condicional**:
  - Entrada por 🎤 → respuesta en audio automática (Piper).
  - Entrada por texto → solo texto en la UI.
- **Streaming de tokens** (en `providers/groq.py` con `chat_stream()`):
  - Primer token en ~150–400 ms con pool caliente (5 s con cold start).
  - Hasta 2–3 s con throttle de cuota OTPM del plan gratuito.
  - La UI consume el stream en tiempo real.
- TTS con **Piper** y voz `es_AR-daniela-high` (prosodia ajustada:
  length_scale=1.1, noise_scale=0.45, noise_w=0.9), fallback a `spd-say`.
- **`limpiar_para_tts()`**: elimina bloques `$$...$$`, marcadores de
  Markdown y reemplaza símbolos (=, +, →) por palabras antes de hablar.
- Lanzador de escritorio y script CLI `madison`.

### Pendiente

- Chunking semántico del TTS (audio empieza antes de que termine la
  respuesta, reduce el "primer audio" a ~600–900 ms).
- Streaming del LLM en `ollama.py` (local).
- Pestañas múltiples de chat (hasta 4, con historial independiente).
- Persistencia SQLite (recordar conversaciones entre sesiones).
- Separar visualización (100 mensajes) de contexto enviado al modelo (20).
- Botón "cambiar a local" al detectar 429.
- Herramienta `escribir_archivo` con confirmación humana (diálogo GTK).
- Herramienta `listar_directorio`.
- `leer_pdf` con pypdf o Docling.
- Voz condicional con wake word ("MADISON").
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
- **Python:** 3.13.16 (dentro de `.venv/`).
- **Git:** 2.47.3, rama principal `main`.
- **Escritorio:** Cinnamon en LMDE 7. La UI usa GTK3 nativo.
- **Fuentes:** Noto Sans (texto), Noto Sans Math (ecuaciones), Monospace
  (código y matrices).
- **Micrófono:** ALC3204 Analog (interno del Dell).

---

## 4. Estructura del repositorio

    ~/madison/
    ├── .env                  (local, ignorado por Git)
    ├── .env.example
    ├── .gitignore
    ├── README.md
    ├── requirements.txt
    ├── docs/
    ├── scripts/
    │   ├── madison           (lanzador CLI copiado a ~/.local/bin/)
    │   └── madison.desktop   (lanzador de escritorio)
    ├── tests/
    ├── models/               (Vosk, ignorado por Git, ~50 MB)
    │   └── vosk-model-small-es-0.42/
    ├── voices/               (Piper, ignorado por Git, ~109 MB)
    │   ├── es_AR-daniela-high.onnx
    │   └── es_AR-daniela-high.onnx.json
    ├── workspace/            (sandbox del agente, ignorado por Git)
    └── src/
        └── madison/
            ├── __init__.py
            ├── providers/
            │   ├── __init__.py       (ask() con 4 modos)
            │   ├── prompts.py        (SYSTEM_PROMPT centralizado)
            │   ├── groq.py           (chat() + chat_stream())
            │   └── ollama.py         (cliente Ollama)
            ├── agent/
            │   ├── __init__.py
            │   ├── safety.py         (sandbox y denylist)
            │   ├── tools.py          (leer_archivo)
            │   └── loop.py           (bucle con tool calling)
            ├── voice/
            │   ├── __init__.py
            │   ├── stt.py            (Vosk + sounddevice + VAD)
            │   └── tts.py            (Piper + limpiar_para_tts + fallback)
            └── ui/
                ├── __init__.py
                ├── latex.py          (LaTeX → Unicode con matrices)
                └── main.py           (ventana PyGObject/GTK3)

---

## 5. Proveedores de conversación

| Proveedor | Modelo | Rol | Notas |
| :--- | :--- | :--- | :--- |
| Ollama (local) | qwen3:1.7b | Privacidad, offline, respaldo | ~15 tok/s. Aliado del agente. |
| Groq (online) | qwen/qwen3.8-27b | Motor principal + streaming | Latencia ~70–200 ms (pool caliente). Tool calling fiable. |

### Modos de `ask()`

- `provider="groq"` → solo Groq (con streaming si se llama `chat_stream`).
- `provider="local"` → solo Ollama.
- `provider="auto"` → intenta Groq, cae a local si falla.
- `provider="agente"` → usa `agent.loop.run()` con tool calling.

### Configuración de tokens (env vars)

- `MADISON_MAX_TOKENS` (default **600**): tokens por llamada.
- `MADISON_MAX_CONT` (default **3**): continuaciones máximas.
- Con 600 × 3 se cubren hasta **1800 tokens** por respuesta.

### Nota sobre el plan gratuito de Groq

1000 OTPM. Con `max_tokens=600`:
- ~1.6 peticiones por minuto.
- TTFT ~1.5–2.5 s (pool caliente).
- Si se excede, Groq devuelve 429 y la UI muestra mensaje claro.

### Proveedores abandonados

- **Gemini:** cuota muy limitada (~20 peticiones/día en Flash estándar).

---

## 6. Arquitectura del código

### `providers/prompts.py`

Centraliza `SYSTEM_PROMPT` y `CONTINUATION_PROMPT`. El SYSTEM_PROMPT
distingue entre preguntas técnicas (cascada) y casuales (directas).

### `providers/__init__.py` — función `ask()`

    def ask(
        prompt: str | None = None,
        messages: list[dict] | None = None,
        provider: str = "auto",
        thinking: bool = False,
    ) -> str

Abstracción central. Para añadir OpenAI o Anthropic, crear
`providers/openai.py` con la misma interfaz y una rama en `ask()`.

### `providers/groq.py`

- `chat(prompt=..., messages=..., ...)` → respuesta completa.
- `chat_stream(...)` → generador que emite tokens (streaming).
- Auto-continuación si `finish_reason == "length"`.
- `DEFAULT_MAX_TOKENS` y `DEFAULT_MAX_CONTINUACIONES` configurables por env.

### `providers/ollama.py`

Cliente Ollama con misma interfaz que Groq. Sin streaming por ahora
(se puede añadir en una sesión posterior).

### `agent/safety.py` — sandbox

El agente SOLO puede operar dentro de `~/madison/workspace/`.

- `safe_path(ruta_usuario)`: resuelve y verifica descendencia.
- `DENYLIST_PATTERNS`: bloquea `.env`, `*.key`, `*.pem`, `*api_key*`, `*.bak`.
- `leer_texto(p, max_lineas=500)`: lectura con límite.
- `confirmar_escritura(p, contenido)`: pide confirmación (aún no usada).

### `agent/tools.py` — herramientas

Actualmente solo `leer_archivo(ruta, max_lineas=200)`.

Todas devuelven strings legibles:
`[PERMISO DENEGADO]`, `[NO EXISTE]`, `[ES DIRECTORIO]`, `[ERROR]`.

### `agent/loop.py` — bucle del agente

    def run(
        prompt: str | None = None,
        messages: list[dict] | None = None,
        max_rondas: int = 4,
    ) -> str

Envía prompt + schemas de herramientas a Groq. Ejecuta tool_calls.
Repite hasta respuesta final o `max_rondas`.

`MAX_TOKENS_RESPUESTA` configurable por env (default 600).

### `voice/stt.py` — reconocimiento de voz

- Modelo Vosk `small-es` (~50 MB).
- Captura con `sounddevice.RawInputStream` (16 kHz, mono, int16).
- VAD usando parciales de Vosk:
  - `CHUNK_SIZE = 2000` (0.125 s) → parciales muy responsivos.
  - `SILENCIO_MAX_SEG = 1.0` → parar tras 1 s de silencio.
  - `SILENCIO_INICIAL_SEG = 2.5` → abortar si no hablas en 2.5 s.
  - `TIEMPO_MAX_SEG = 30.0` → timeout total.
- `on_parcial` callback opcional para mostrar texto en la UI mientras hablas.

### `voice/tts.py` — síntesis de voz

Dos motores en cascada:

1. **Piper** (principal): voz `es_AR-daniela-high` con prosodia ajustada.
2. **spd-say** (fallback): speech-dispatcher del sistema.

**`limpiar_para_tts(texto)`** elimina antes de hablar:
- Bloques `$$...$$` (ecuaciones visuales).
- Marcadores de Markdown (`**`, `*`, `` ` ``).
- Símbolos comunes (= → "igual a", + → "más", → → "produce").

### `ui/latex.py` — conversor LaTeX → Unicode

Convierte comandos LaTeX comunes a símbolos Unicode legibles:

- Letras griegas: `\alpha` → α, `\pi` → π, `\omega` → ω, `\hbar` → ħ.
- Operadores: `\int` → ∫, `\sum` → ∑, `\partial` → ∂.
- Fracciones: `\frac{a}{b}` → (a)/(b).
- Subíndices/superíndices: `_2` → ₂, `^2` → ².
- **Matrices**: `\begin{pmatrix} a & b \\ c & d \end{pmatrix}` →
  brackets Unicode alineados.

### `ui/main.py` — interfaz gráfica

- **PyGObject (GTK3)** con aspecto nativo de Cinnamon.
- Tarjeta del chat blanca redondeada sobre fondo pastel medio.
- Fila inferior con 5 elementos independientes redondeados:
  [Proveedor] [Entry] [Enviar] [🎤] [⚙].
- Popover del proveedor con 4 opciones coloreadas.
- Ventana de configuración (`CENTER_ON_PARENT`) con:
  - Slider de zoom (100%–200%, pasos de 5%).
  - Dos swatches de color para el tema (morado / pinky).
- CSS dinámico recargado al cambiar tema.
- **Voz condicional**: si entrada por 🎤 → TTS automático al finalizar.
- **Streaming de tokens**: `_iniciar_stream_respuesta`, `_append_token`,
  `_finalizar_stream` (para Groq).
- Backend en hilo separado con `GLib.idle_add()` para callbacks seguros.

### Lanzadores

- `~/.local/bin/madison` — script CLI (copia versionada en `scripts/`).
- `~/.local/share/applications/madison.desktop` — entrada del menú.

---

## 7. Uso rápido

### Lanzar la UI

    madison

### Configurar tokens (opcional)

    # Default: 600 × 3
    madison

    # Respuestas más largas
    MADISON_MAX_TOKENS=750 MADISON_MAX_CONT=4 madison

### Probar el STT aislado

    PYTHONPATH=src python -m madison.voice.stt

### Probar el TTS aislado

    PYTHONPATH=src python -m madison.voice.tts "La integral triple de x es igual a..."

### Probar el streaming del LLM (consola)

    PYTHONPATH=src python -c "
    import time
    from madison.providers.groq import chat_stream
    t0 = time.time()
    primer = None
    for tok in chat_stream('Explica qué es un transistor'):
        if primer is None:
            primer = time.time() - t0
            print(f'[primer token: {primer:.3f}s]')
        print(tok, end='', flush=True)
    print(f'[total: {time.time()-t0:.2f}s]')
    "

### Probar el sandbox

    PYTHONPATH=src python -m madison.agent.safety

### Probar el agente

    PYTHONPATH=src python -c "from madison.agent.loop import run; print(run('Lee prueba.txt'))"

### Probar el conversor LaTeX

    PYTHONPATH=src python -c 'from madison.ui.latex import latex_a_unicode; print(latex_a_unicode(r"\begin{pmatrix} a & b \\ c & d \end{pmatrix}"))'

---

## 8. Portabilidad y reinstalación

### Dependencias del sistema

    sudo apt update
    sudo apt install -y git python3.13-venv python3-gi python3-gi-cairo \
        gir1.2-gtk-3.0 speech-dispatcher-utils libportaudio2 \
        fonts-noto-core fonts-noto-math

### Crear venv con acceso a PyGObject

    python3 -m venv --system-site-packages .venv
    source .venv/bin/activate
    pip install -r requirements.txt

**Contenido de `requirements.txt`:**

    groq>=0.15.0
    python-dotenv>=1.0.0
    ollama>=0.4.0
    piper-tts>=1.2.0
    vosk>=0.3.45
    sounddevice>=0.5.0

### Modelos locales (Ollama)

    ollama pull qwen3:1.7b

### Voz de Piper (Daniela es_AR)

    mkdir -p ~/madison/voices
    cd ~/madison/voices
    wget -c "https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/es/es_AR/daniela/high/es_AR-daniela-high.onnx" -O es_AR-daniela-high.onnx
    wget -c "https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/es/es_AR/daniela/high/es_AR-daniela-high.onnx.json" -O es_AR-daniela-high.onnx.json

### Modelo Vosk (STT)

    mkdir -p ~/madison/models
    cd ~/madison/models
    wget -c "https://alphacephei.com/vosk/models/vosk-model-small-es-0.42.zip"
    unzip -q vosk-model-small-es-0.42.zip
    rm vosk-model-small-es-0.42.zip

### Claves API

No se guardan en el repositorio. En archivo `.env` local (ignorado por Git):

    GROQ_API_KEY=tu_clave_aqui
    OLLAMA_HOST=http://127.0.0.1:11434

---

## 9. Reglas de desarrollo

- No instalar paquetes de Python fuera del entorno virtual.
- No usar `sudo pip`.
- No guardar claves en el repositorio.
- El venv se crea con `--system-site-packages` (obligatorio para PyGObject).
- Verificar cada proveedor antes de escribir código que lo use.
- Avanzar por etapas, comprobando cada una antes de la siguiente.
- Los comandos van en la terminal; el código Python va en archivos `.py`
  o dentro de `python -c "..."`. Nunca pegar Python suelto en bash.
- Para heredocs grandes, usar delimitador `FIN_README`.
- **Al probar `$$` en la terminal**, usar comillas simples (`'...'`) para
  evitar que bash expanda `$$` al PID de la shell.

---

## 10. Historial de hitos (Git)

- `c0ee515` Commit inicial: estructura base.
- `a65fc9e` Estructura de paquetes y `.gitignore`.
- `29b5c45` Cliente Groq con `chat()`.
- `9f1477d` Cliente Ollama con misma interfaz.
- `502a3aa` Enrutamiento `ask()` con fallback.
- `9980e98` Sandbox `safe_path()` y denylist.
- `3de7374` Bucle del agente con tool calling.
- `63bde68` TTS inicial con botón de audio.
- `92196f3` Lanzadores CLI y `.desktop`.
- `ad67d24` README completo con contexto.
- `5c67652` `ask()` y `chat()` aceptan `prompt` o `messages`.
- `72af5ad` Historial de conversación multi-turno.
- `832029b` Sliding window de 20 mensajes.
- `93faa1a` Voz Daniela (es_AR) con prosodia ajustada.
- `153337f` Ignorar `voices/` en `.gitignore`.
- `9a11466` Instrucciones para descargar la voz de Daniela.
- `6c415dc` Migración de ttkbootstrap a PyGObject (GTK3).
- `68e1914` Ajustar prosodia de Daniela.
- `a5f13af` Cascada y auto-continuación en `ollama.py`.
- `3ceb6ce` Cascada y auto-continuación en `groq.py`.
- `e9d4ce5` Auto-continuación en respuesta final del agente.
- `3ad50f4` Renderizar markdown.
- `642c01e` Prompts centralizados y cascada condicional.
- `720974d` `limpiar_para_tts`.
- `734aeff` Conversor LaTeX → Unicode.
- `9b93421` UI con tarjetas, popover, tema en config y zoom.
- `99d66a6` README actualizado con PyGObject.
- `d793469` Icono de micrófono y engrane config.
- `21034ce` Añadir vosk y sounddevice.
- `0e1dda3` STT con Vosk y voz condicional.
- `1ee25da` `max_tokens` y continuaciones configurables (600×3).
- `stt.py` Optimización de latencia (chunks 2000, silencio 1.0).

---

## 11. Roadmap (siguiente sesiones)

1. **Streaming en la UI**: `chat_stream()` consumido por `ui/main.py`
   con `GLib.idle_add`. (En curso).
2. **Chunking semántico del TTS**: audio empieza al detectar primera frase
   completa. Primer audio en ~600–900 ms.
3. **Streaming del LLM en Ollama**: paridad con Groq.
4. **Pestañas múltiples de chat** (hasta 4) con historial independiente.
5. **Persistencia SQLite** para recordar conversaciones entre sesiones.
6. **Separar visualización (100 mensajes) de contexto (20).**
7. **Botón "cambiar a local"** al detectar 429.
8. **`escribir_archivo`** con diálogo GTK de confirmación.
9. **`listar_directorio`.**
10. **`leer_pdf`** con pypdf o Docling.
11. **Wake word "MADISON"** (openWakeWord o Porcupine).
12. **KiCad vía servidor MCP.**
13. **Tests con `pytest`.**

---

## 12. Limitaciones conocidas

- **Groq free tier:** 1000 OTPM. Con 600 tokens/llamada, ~1.6 peticiones
  por minuto. Si se excede, 429.
- **Cold start de Groq:** la primera petición tras minutos de inactividad
  tarda ~5 s en dar el primer token. Las siguientes, ~400 ms.
- **Ollama `thinking=True`:** >40 s y no completa en este hardware.
- **Qwen3 1.7B local:** capacidad limitada. Bueno para tareas auxiliares.
- **Historial limitado a 20 mensajes:** sin persistencia entre sesiones.
- **Agente solo lee, no escribe** todavía.
- **Sin búsqueda web.**
- **PyGObject requiere `--system-site-packages`.**
- **STT small-es:** puede fallar en términos técnicos ("transistor" →
  "transitor"). Si es muy molesto, cambiar a `vosk-model-es-0.42`
  (~1.4 GB, más preciso pero más lento).
- **El TTS no se cancela al pulsar 🎤:** ambos sonidos se superponen.
  Cancelación del TTS es un hito extra.
- **Matrices con contenido muy ancho** pueden verse desalineadas.
- **`\frac{1}{2}` → `(1)/(2)`**, no `½`. Cosmético.

---

## 13. Filosofía del proyecto

- **Local-first con fallback:** privacidad y resiliencia.
- **Seguridad desde el día uno:** sandbox y denylist antes que features.
- **Abstracción de proveedores:** el resto de Madison no sabe con quién habla.
- **Modularidad:** `providers/`, `agent/`, `voice/`, `ui/` crecen por separado.
- **Iteración honesta:** hitos pequeños, probados, commiteados.
- **Nativo cuando importa:** GTK3 para respetar el tema del sistema.
- **UX pensada:** cascada solo para preguntas técnicas, respuestas casuales
  sin tutoriales forzados, voz condicional (no molesta con audio si escribes).

---

## 14. Licencia

Pendiente de definir.

---

## 15. Estado tras sesión de optimización (noviembre 2026)

### Logros del día

- **STT con Vosk** funcionando: micrófono ALC3204, transcripción en ~1.2 s.
- **Voz condicional**: entrada por 🎤 → respuesta en audio; entrada por texto → solo texto.
- **Streaming de tokens** con Groq: primer token en ~150–400 ms (pool caliente).
- **`max_tokens` configurable** por env var: `MADISON_MAX_TOKENS` (default 600), `MADISON_MAX_CONT` (default 3).
- **LaTeX mejorado**: `\text{}`, `\arg`, `\max`, `\min`, `\log`, `\mathbb{R}`, `\operatorname{}` convertidos a Unicode.
- **Optimización STT**: CHUNK_SIZE=2000 (0.125 s), SILENCIO_MAX=1.0 s, SILENCIO_INICIAL=2.5 s.
- **TTS con prosodia rápida**: `length_scale=0.9`, `noise_scale=0.4`, `noise_w=0.85`.

### Experimentos probados y revertidos

- **Chunking semántico del TTS**: se probó dividir la respuesta en frases y sintetizar cada una por separado con pre-síntesis en paralelo. El resultado fue audio fragmentado y con pausas entre frases. Se revirtió a **síntesis completa** (audio continuo, 2–3 s de latencia inicial).
- **Lección**: para conversación fluida, la síntesis completa pesa más que la latencia inicial reducida.

### Pendiente / conocido

- **LaTeX durante el streaming**: las ecuaciones se ven crudas (`$$\text{...}$$`) mientras el streaming está en curso. Se procesan correctamente al terminar `_finalizar_stream`. Una mejora futura sería procesar markdown incrementalmente.
- **Latencia de audio**: ~2–3 s desde que callas hasta el primer audio (STT 1.2 s + streaming completo + síntesis Piper). Se puede mejorar con Piper en modo servidor persistente.
- **Chunking revertido**: si se retoma, requiere un enfoque diferente (p. ej., acumular frases más largas o usar `piper --output_raw` para streaming de audio real).

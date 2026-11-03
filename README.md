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
- Voz: síntesis (TTS) con Piper y, más adelante, reconocimiento (STT).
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
    [Proveedor] [Entry] [Enviar] [🔊] [⚙].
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
- **Auto-continuación** cuando la respuesta se corta por límite de tokens
  (hasta 2 continuaciones, ~3000 tokens totales).
- **Ecuaciones descritas verbalmente**: el modelo genera primero una
  descripción en palabras y luego la ecuación visual entre `$$...$$`.
  El TTS lee solo la descripción.
- TTS con **Piper** y voz `es_AR-daniela-high` (prosodia ajustada:
  length_scale=1.1, noise_scale=0.45, noise_w=0.9), fallback a `spd-say`.
- **`limpiar_para_tts()`**: elimina bloques `$$...$$`, marcadores de
  Markdown y reemplaza símbolos (=, +, →) por palabras antes de hablar.
- Lanzador de escritorio y script CLI `madison`.

### Pendiente

- Pestañas múltiples de chat (hasta 4, con historial independiente).
- Persistencia SQLite (recordar conversaciones entre sesiones).
- Separar visualización (100 mensajes) de contexto enviado al modelo (20).
- Botón "cambiar a local" al detectar 429 (automatizar la acción).
- Herramienta `escribir_archivo` con confirmación humana (diálogo GTK).
- Herramienta `listar_directorio`.
- `leer_pdf` con pypdf o Docling.
- STT con botón de micrófono (Vosk o whisper.cpp).
- Voz condicional (responder por audio solo cuando la entrada es por voz).
- Integración con KiCad vía servidor MCP.
- Tests automatizados con `pytest`.
- Streaming de respuestas (token a token, reduce latencia percibida).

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
    ├── voices/               (modelos Piper, ignorado por Git, ~109 MB)
    │   ├── es_AR-daniela-high.onnx
    │   └── es_AR-daniela-high.onnx.json
    ├── workspace/            (sandbox del agente, ignorado por Git)
    └── src/
        └── madison/
            ├── __init__.py
            ├── providers/
            │   ├── __init__.py       (ask() con 4 modos)
            │   ├── prompts.py        (SYSTEM_PROMPT centralizado)
            │   ├── groq.py           (cliente Groq con cascada)
            │   └── ollama.py         (cliente Ollama con cascada)
            ├── agent/
            │   ├── __init__.py
            │   ├── safety.py         (sandbox y denylist)
            │   ├── tools.py          (leer_archivo)
            │   └── loop.py           (bucle con tool calling)
            ├── voice/
            │   ├── __init__.py
            │   └── tts.py            (Piper + limpiar_para_tts + fallback)
            └── ui/
                ├── __init__.py
                ├── latex.py          (LaTeX → Unicode con matrices)
                └── main.py           (ventana PyGObject/GTK3)

---

## 5. Proveedores de conversación

| Proveedor | Modelo | Rol | Notas |
| :--- | :--- | :--- | :--- |
| Ollama (local) | qwen3:1.7b | Privacidad, offline, respaldo | ~15 tok/s. `thinking=True` no viable. Aliado del agente en tareas simples. |
| Groq (online) | qwen/qwen3.8-27b | Motor principal de conversación y razonamiento técnico | Latencia ~70-200 ms. Tool calling fiable. |

### Modos de `ask()`

- `provider="groq"` → solo Groq.
- `provider="local"` → solo Ollama.
- `provider="auto"` → intenta Groq, cae a local si falla.
- `provider="agente"` → usa `agent.loop.run()` con tool calling.

### Nota sobre el plan gratuito de Groq

El plan gratuito permite **1000 tokens de salida por minuto (OTPM)**.
`providers/groq.py` y `agent/loop.py` usan `max_tokens=1000` (el máximo).
Eso permite ~1 petición por minuto con respuestas largas. Si se excede,
la API devuelve 429 y la UI muestra un mensaje claro sugiriendo esperar
o cambiar a local.

### Proveedores abandonados

- **Gemini:** probado con clave `AQ.` (formato nuevo) usando la cabecera
  `x-goog-api-key`. Funcionó, pero se descartó por cuota muy limitada
  (~20 peticiones/día en Flash estándar).

---

## 6. Arquitectura del código

### `providers/prompts.py`

Centraliza `SYSTEM_PROMPT` y `CONTINUATION_PROMPT`. El SYSTEM_PROMPT
distingue entre:

- **Preguntas técnicas/matemáticas** → cascada (breve + opciones + ecuaciones).
- **Preguntas casuales** → respuesta directa sin opciones.

Las ecuaciones van primero en descripción verbal, luego entre `$$...$$`
con símbolos Unicode. Prohibido LaTeX crudo.

### `providers/__init__.py` — función `ask()`

    def ask(
        prompt: str | None = None,
        messages: list[dict] | None = None,
        provider: str = "auto",
        thinking: bool = False,
    ) -> str

Abstracción central. El resto de Madison no sabe qué proveedor está detrás.
Para añadir OpenAI o Anthropic, crear `providers/openai.py` con la misma
interfaz y añadir una rama en `ask()`.

### `providers/groq.py` y `providers/ollama.py`

Ambos exponen `chat(prompt=..., messages=..., model=..., thinking=...,
max_tokens=..., max_continuaciones=...)`. Aplican el `SYSTEM_PROMPT` de
`prompts.py` si el llamador no inyecta uno propio.

**Auto-continuación:** si `finish_reason == "length"` (Groq) o
`done_reason == "length"` (Ollama), se añade el fragmento al historial y
se pide "continúa". Hasta `max_continuaciones` veces.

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

Envía prompt + schemas de herramientas a Groq. Ejecuta tool_calls con
`tools.ejecutar()`. Repite hasta respuesta final o `max_rondas`.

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
  brackets Unicode alineados (⎛⎞, ⎡⎤, ││, ⎧⎫).

### `ui/main.py` — interfaz gráfica

- **PyGObject (GTK3)** con aspecto nativo de Cinnamon.
- Tarjeta del chat blanca redondeada sobre fondo pastel medio.
- Fila inferior con 5 elementos independientes redondeados:
  [Proveedor] [Entry] [Enviar] [🔊] [⚙].
- Popover del proveedor con 4 opciones coloreadas.
- Ventana de configuración (`CENTER_ON_PARENT`) con:
  - Slider de zoom (100%–200%, pasos de 5%).
  - Dos swatches de color para el tema (morado / pinky).
- CSS dinámico recargado al cambiar tema.
- Etiquetas de texto con `Pango` (negrita, itálica, código, math, matrix).
- Backend en hilo separado con `GLib.idle_add()` para callbacks seguros.

### Lanzadores

- `~/.local/bin/madison` — script CLI (copia versionada en `scripts/`).
- `~/.local/share/applications/madison.desktop` — entrada del menú
  (copia versionada en `scripts/`).

---

## 7. Uso rápido

### Lanzar la UI

    madison

### Probar el TTS

    PYTHONPATH=src python -m madison.voice.tts "La integral triple de x es igual a..."

### Probar el sandbox

    PYTHONPATH=src python -m madison.agent.safety

### Probar el agente

    PYTHONPATH=src python -c "from madison.agent.loop import run; print(run('Lee prueba.txt'))"

### Probar un proveedor

    # Groq
    PYTHONPATH=src python -c "from madison.providers.groq import chat; print(chat('Hola'))"

    # Ollama local
    PYTHONPATH=src python -c "from madison.providers.ollama import chat; print(chat('Hola'))"

    # Enrutamiento
    PYTHONPATH=src python -c "from madison.providers import ask; print(ask('Hola'))"

### Probar el conversor LaTeX

    PYTHONPATH=src python -c 'from madison.ui.latex import latex_a_unicode; print(latex_a_unicode(r"\begin{pmatrix} a & b \\ c & d \end{pmatrix}"))'

---

## 8. Portabilidad y reinstalación

### Dependencias del sistema

    sudo apt update
    sudo apt install -y git python3.13-venv python3-gi python3-gi-cairo \
        gir1.2-gtk-3.0 speech-dispatcher-utils fonts-noto-core fonts-noto-math

### Crear venv con acceso a PyGObject

    python3 -m venv --system-site-packages .venv
    source .venv/bin/activate
    pip install -r requirements.txt

**Contenido de `requirements.txt`:**

    groq>=0.15.0
    python-dotenv>=1.0.0
    ollama>=0.4.0
    piper-tts>=1.2.0

### Modelos locales

    ollama pull qwen3:1.7b

### Voz de Piper (Daniela es_AR)

    mkdir -p ~/madison/voices
    cd ~/madison/voices
    wget -c "https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/es/es_AR/daniela/high/es_AR-daniela-high.onnx" -O es_AR-daniela-high.onnx
    wget -c "https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/es/es_AR/daniela/high/es_AR-daniela-high.onnx.json" -O es_AR-daniela-high.onnx.json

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
- El thinking local (Qwen3 1.7B) no se usa: demasiado lento en este hardware.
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
- `3ad50f4` Renderizar markdown (negritas, cursivas, código).
- (siguientes) Prompts centralizados, LaTeX→Unicode con matrices,
  cascada condicional, UI con tarjetas y popover de proveedor.

---

## 11. Roadmap (siguiente sesiones)

1. **Pestañas múltiples de chat** (hasta 4) con historial independiente.
2. **Persistencia SQLite** para recordar conversaciones entre sesiones.
3. **Separar visualización (100 mensajes) de contexto (20).**
4. **Botón "cambiar a local"** al detectar 429 (automatizar).
5. **Herramienta `escribir_archivo`** con diálogo GTK de confirmación.
6. **Herramienta `listar_directorio`.**
7. **`leer_pdf`** con pypdf o Docling.
8. **STT con botón de micrófono** (Vosk o whisper.cpp).
9. **Voz condicional** (responder por audio solo si entrada es por voz).
10. **Streaming de respuestas** (token a token, reduce latencia percibida).
11. **KiCad vía servidor MCP.**
12. **Tests con `pytest`.**
13. **Memoria persistente / RAG** para conversaciones largas.

---

## 12. Limitaciones conocidas

- **Groq free tier:** 1000 OTPM. `max_tokens=1000` permite ~1 petición por
  minuto con respuestas largas. Para conversación normal, alternar con
  Ollama local.
- **Ollama `thinking=True`:** >40 s y no completa en este hardware.
- **Qwen3 1.7B local:** capacidad limitada. Bueno para tareas auxiliares.
- **Historial limitado a 20 mensajes:** sin persistencia entre sesiones.
- **Agente solo lee, no escribe** todavía.
- **Sin búsqueda web:** el modelo responde con conocimiento interno.
- **PyGObject requiere `--system-site-packages`.**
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
  sin tutoriales forzados.

---

## 14. Licencia

Pendiente de definir.

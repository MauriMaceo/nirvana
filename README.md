# Artificial Nirvana

Asistente conversacional modular para apoyo técnico y conversación natural.
Núcleo independiente de la interfaz y de los proveedores, con arquitectura
de **puertos y adaptadores** (hexagonal).

---

## 1. Qué incluye

- **Interfaz Qt 6 (PySide6)** moderna, simple y consistente en Linux y
  Windows. Tema claro y oscuro, chat con burbujas, streaming token a token,
  micrófono, ajustes y vista previa de voz.
- **Voz configurable**: nombre del asistente, idioma, género y voz concreta.
- **API conversacional configurable**: proveedor, modelo y clave API se
  editan desde la interfaz y se guardan en un TOML local.
- **Groq** como primer adaptador conversacional, con streaming y
  auto-continuación cuando la respuesta se corta por límite de tokens.
- **Profundidad adaptativa**: el núcleo clasifica cada pregunta y responde
  breve (1–2 frases), normal (2–5) o detallada, con topes de tokens por
  turno. Funciona igual con cualquier proveedor.
- **TTS local con Piper**: modelo persistente, síntesis por frases y
  reproducción en streaming. Barge-in al pulsar el micrófono o enviar otro
  mensaje.
- **STT local híbrido**: Vosk para turnos cortos y NeMo FastConformer ES
  (`sherpa-onnx`) para frases largas. Captura multiplataforma con
  `sounddevice` y respaldo `arecord` en Linux.
- **Conversación automática por palabra de activación**: di el nombre del
  asistente («Nirvana») mientras trabajas y la app empieza a escuchar. Se
  activa desde Ajustes y se pausa sola mientras habla o responde.
- **Icono de bandeja**: mostrar/ocultar la ventana, escuchar ahora, activar
  la conversación automática y salir, sin depender de la ventana abierta.
- **Renderizado de Markdown y LaTeX → Unicode** en el chat.
- **Tests del núcleo** con modelos, voz y almacenamiento falsos.

Lo que **no** está cableado todavía en el núcleo nuevo:

- Modelos conversacionales locales (Ollama). La app usa APIs cloud.
- Agente con herramientas (lectura/escritura de archivos, KiCad, etc.).
- Persistencia de conversaciones entre sesiones.
- Adaptador OpenAI-compatible/Anthropic/Gemini. La arquitectura está lista.

---

## 2. Requisitos

- Python **3.11 o superior** (probado con 3.13).
- Linux o Windows.
- Micrófono y altavoces para las funciones de voz.
- Una clave de Groq (o otra API compatible cuando se añada su adaptador).

Dependencias de sistema en Linux (PortAudio para `sounddevice`):

```bash
sudo apt update
sudo apt install -y python3-venv libportaudio2 fonts-noto-core fonts-noto-math
```

En Windows, `sounddevice` instala PortAudio con sus wheels; no hace falta
compilar nada.

---

## 3. Instalación

### Linux

```bash
git clone <repo> ~/artificial-nirvana
cd ~/artificial-nirvana
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### Windows (PowerShell)

```powershell
git clone <repo> $HOME\artificial-nirvana
cd $HOME\artificial-nirvana
py -3 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### Instalación como paquete (opcional)

```bash
pip install -e .
nirvana
```

El proyecto también funciona sin instalar, con `PYTHONPATH=src`:

```bash
PYTHONPATH=src python -m artificial_nirvana
```

---

## 4. Arranque

```bash
nirvana
```

o, desde el repositorio:

```bash
PYTHONPATH=src .venv/bin/python -m artificial_nirvana
```

Lanzadores incluidos:

- `scripts/nirvana`: script de terminal Linux. Cópialo a `~/.local/bin/nirvana`.
- `scripts/nirvana.desktop`: entrada del menú de Linux.
- `scripts/nirvana.bat`: lanzador para Windows.

Opciones útiles:

```bash
nirvana --config /ruta/a/config.toml
nirvana --no-voice       # no carga el STT local
nirvana --background     # arranca minimizado en la bandeja
```

---

## 5. Configuración

La configuración se guarda en TOML con permisos restringidos:

- Linux: `~/.config/artificial-nirvana/config.toml`
- Windows: `%APPDATA%\artificial-nirvana\config.toml`

Puedes cambiarla con la variable `NIRVANA_CONFIG`. Ejemplo:

```toml
[assistant]
name = "Nirvana"
language = "es"
gender = "female"
voice = "es_MX-claude-high"

[llm]
provider = "groq"
model = "qwen/qwen3.8-27b"
api_key = ""                # si está vacío se usa GROQ_API_KEY
base_url = ""
max_tokens = 600
max_continuations = 3
thinking = false

[tts]
enabled = true
length_scale = 1.2
noise_scale = 0.35
noise_w_scale = 0.85

[wake]
enabled = false             # conversación automática por nombre
phrases = ""                # alias extra separados por comas

[ui]
theme = "light"
font_size = 14
max_history = 20
max_context = 10
```

### Clave API

Se puede introducir en **Ajustes ⚙ → Modelo conversacional → Clave API**.
Si se deja vacía, se resuelve en este orden:

1. `NIRVANA_GROQ_API_KEY`
2. `GROQ_API_KEY`
3. Archivo `.env` de la raíz del proyecto (ignorado por Git)

El archivo de configuración se escribe de forma atómica con modo `0600`.
Aun así, para producción se recomienda mantener la clave en el entorno o en
un gestor de secretos.

### Variables de entorno

| Variable | Uso |
| :--- | :--- |
| `NIRVANA_GROQ_API_KEY` / `GROQ_API_KEY` | Clave de Groq |
| `NIRVANA_MAX_TOKENS` | Tokens por llamada |
| `NIRVANA_MAX_CONT` | Continuaciones máximas |
| `NIRVANA_STT_BACKEND` | `hibrido`, `vosk`, `es`, `parakeet` |
| `NIRVANA_STT_SILENCIO` | Silencio de fin de turno (0.8 s) |
| `NIRVANA_STT_PAUSA` | Espera extra si la frase queda a medias (1.5 s) |
| `NIRVANA_STT_SILENCIO_INICIAL` | Tiempo para empezar a hablar (4 s) |
| `NIRVANA_STT_VOSK_MAX` | Duración máxima que se resuelve con Vosk sin NeMo (2 s) |
| `NIRVANA_STT_MODEL` | Modelo NeMo/sherpa |
| `NIRVANA_VOSK_MODEL` | Modelo Vosk |
| `NIRVANA_INPUT_DEVICE` | Índice/nombre del micrófono para `sounddevice` |
| `NIRVANA_TTS_GAP` | Pausa entre frases sintetizadas (0.08 s) |
| `NIRVANA_VOICES_DIR` | Directorio de voces Piper |
| `NIRVANA_VOICES_CATALOG` | Catálogo de voces TOML |
| `NIRVANA_CONFIG` | Ruta alternativa de `config.toml` |

---

## 6. Voces

El catálogo versionado está en
`src/artificial_nirvana/data/catalog.toml`. En desarrollo también se puede
usar `voices/catalog.toml` (ignorado por Git) para apuntar a voces locales.

Voces incluidas en el catálogo:

| Voz | Idioma | Género | Calidad |
| :--- | :--- | :--- | :--- |
| `es_AR-daniela-high` | Español (Argentina) | Femenina | high |
| `es_MX-claude-high` | Español (México) | Femenina | high |
| `es_ES-davefx-medium` | Español (España) | Masculina | medium |

Descarga de las tres voces:

```bash
mkdir -p ~/artificial-nirvana/voices
cd ~/artificial-nirvana/voices

for par in \
  "es/es_AR/daniela/high/es_AR-daniela-high" \
  "es/es_MX/claude/high/es_MX-claude-high" \
  "es/es_ES/davefx/medium/es_ES-davefx-medium"; do
  nombre=$(basename "$par")
  curl -L --fail -o "$nombre.onnx" \
    "https://huggingface.co/rhasspy/piper-voices/resolve/main/$par.onnx"
  curl -L --fail -o "$nombre.onnx.json" \
    "https://huggingface.co/rhasspy/piper-voices/resolve/main/$par.onnx.json"
done
```

La UI permite elegir por **género** y por **voz concreta**, y probar la voz
antes de guardar. Si el archivo `.onnx` no existe, el TTS cae al motor del
sistema (`spd-say` en Linux, `System.Speech` en Windows).

Para usar otro directorio de voces:

```bash
NIRVANA_VOICES_DIR=/ruta/a/mis/voces nirvana
```

---

## 7. Modelos de reconocimiento de voz

### Vosk `small-es` (turnos cortos)

```bash
mkdir -p ~/artificial-nirvana/models
cd ~/artificial-nirvana/models
wget -c "https://alphacephei.com/vosk/models/vosk-model-small-es-0.42.zip"
unzip -q vosk-model-small-es-0.42.zip
rm vosk-model-small-es-0.42.zip
```

### NeMo FastConformer ES int8 (frases largas)

```bash
cd ~/artificial-nirvana/models
wget -c "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-nemo-fast-conformer-transducer-es-1424-int8.tar.bz2"
tar xjf sherpa-onnx-nemo-fast-conformer-transducer-es-1424-int8.tar.bz2
rm sherpa-onnx-nemo-fast-conformer-transducer-es-1424-int8.tar.bz2
```

Si solo instalas Vosk, la app funciona igualmente usando Vosk para todo.
El backend híbrido elige motor según duración y número de palabras.

---

## 8. Arquitectura

```text
src/artificial_nirvana/
├── __init__.py
├── __main__.py              # python -m artificial_nirvana
├── bootstrap.py             # composition root: cablea adaptadores
├── config.py                # rutas, catálogo de voces, .env
├── core/
│   ├── models.py            # Message, Voice, AssistantProfile, AppConfig
│   ├── ports.py             # ChatModel, TextToSpeech, SpeechToText, ProfileStore
│   ├── prompt.py            # build_system_prompt(profile)
│   ├── chunker.py           # frases para TTS + limpieza
│   ├── conversation.py      # historial y streaming
│   └── assistant.py         # fachada de aplicación
├── adapters/
│   ├── llm/groq.py          # GroqChatModel
│   ├── tts/piper.py         # PiperTTS + SpeechSink
│   ├── stt/local.py         # Vosk + NeMo ES + captura
│   ├── config/toml_store.py # persistencia TOML
│   └── ui/qt/
│       ├── app.py           # ventana principal
│       ├── settings.py      # diálogo de ajustes
│       ├── widgets.py       # burbujas y chat
│       ├── markdown.py      # Markdown/LaTeX → HTML
│       ├── theme.py         # QSS claro/oscuro
│       └── latex.py         # LaTeX → Unicode
└── data/catalog.toml        # catálogo de voces versionado
```

### Puertos principales

| Puerto | Responsabilidad | Adaptadores |
| :--- | :--- | :--- |
| `ChatModel` | Respuesta conversacional con streaming | Groq |
| `TextToSpeech` | Sintetizar y reproducir voz | Piper, sistema |
| `SpeechToText` | Capturar y transcribir | Vosk + NeMo ES |
| `ProfileStore` | Persistir configuración | TOML local |

El núcleo no importa PySide6, Groq, Piper ni Vosk. Cada adaptador traduce
entre su tecnología y los tipos del dominio.

### Flujo de un turno

1. La UI envía el texto a `Assistant.stream_reply()`.
2. `Conversation` añade el mensaje, construye el system prompt desde el
   perfil y llama al `ChatModel`.
3. Los tokens se emiten a la UI y, si el turno vino del micrófono, también
   a un `SpeechSink`.
4. `SentenceChunker` agrupa tokens en frases; Piper las sintetiza y
   reproduce en orden.
5. Al terminar, la respuesta completa se guarda en el historial.

---

## 9. Uso de la interfaz

- **Escribir**: escribe en la barra inferior y pulsa `Enter` o **Enviar**.
- **Hablar**: pulsa `🎙`. La app escucha, transcribe y responde también por
  audio. Pulsar el micrófono o enviar un mensaje nuevo interrumpe la
  respuesta en curso (barge-in): se corta el audio y el streaming anterior,
  y arranca el turno nuevo.
- **Nueva conversación**: limpia el contexto y vuelve al estado inicial.
- **Conversación automática**: actívala en **Ajustes ⚙ → Conversación
  automática**. Mientras trabaja en segundo plano, la app escucha solo el
  nombre del asistente; al oírlo empieza a escuchar tu pregunta sin abrir la
  ventana. Se pausa automáticamente mientras habla, escucha o responde, para
  no activarse con su propia voz. Puedes añadir alias separados por comas
  (por ejemplo `oye nirvana, hey nirvana`).
- **Tema claro/oscuro**: el botón ☾/☀ de la cabecera cambia el tema al
  instante y lo guarda. También se elige en **Ajustes ⚙ → Apariencia**.
- **Icono de bandeja**: con la app abierta aparece un icono en la bandeja
  del sistema (área de notificación en Windows). Su menú permite:
  - **Mostrar ventana**.
  - **Escuchar ahora** (equivale al micrófono).
  - **Conversación automática** (activar/desactivar el modo).
  - **Salir**.
  Cerrar la ventana la oculta en la bandeja y la app sigue en segundo plano
  (escuchando si la conversación automática está activa). Usa **Mostrar
  ventana** para volver o **Salir** para terminar el proceso.
- **Ajustes ⚙**:
  - Nombre del asistente.
  - Idioma y género de la voz.
  - Voz concreta y botón **Probar**.
  - Proveedor, modelo y clave API.
  - Activar/desactivar respuesta por audio.
  - Conversación automática y sus alias.
  - Tema claro/oscuro y tamaño del texto.

La configuración se aplica al guardar y se persiste en el TOML. Los cambios
de modelo o de voz reconstruyen solo el adaptador afectado; la conversación
actual se conserva.

### Cómo funciona la conversación automática

La detección usa **Vosk en modo de reconocimiento libre**, no una gramática
restringida: forzar la gramática hacía que Vosk transcribiera cualquier frase
como la palabra clave y generaba falsos positivos. Para reducir activaciones
accidentales solo se aceptan segmentos cortos (1–3 palabras) que coincidan
con el nombre o un alias, incluidas variantes habituales del nombre.

El detector se detiene cuando la app está escuchando, pensando o hablando, y
se reanuda un instante después. Así no se activa con su propia voz ni con la
respuesta que está reproduciendo.

En Linux el icono aparece en la bandeja según el escritorio: en KDE o XFCE
funciona directamente; en GNOME puede requerir la extensión *AppIndicator*.
En Windows aparece en el área de notificación. Un botón propio en la barra de
tareas requeriría una extensión nativa del shell, por eso la opción
multiplataforma es el icono de bandeja.

### Latencia y pausas al hablar

El turno se cierra tras **0,8 s** de silencio. Si la frase termina en un
conector o muletilla (“y”, “pero”, “que”, “este”…), no hay texto todavía o
el reconocedor sigue cambiando, se concede una **pausa extra de hasta 1,5 s**
antes de cerrar el turno. Además, Vosk puede cerrar un segmento a mitad de
frase en una pausa natural: se acumulan todos los segmentos para no perder
lo ya reconocido, y el recorte conserva las pausas internas en vez de cortar
en la primera. Si la transcripción de Vosk parece pobre para la duración del
audio, se usa NeMo para evitar entender mal.

Tras decir el nombre hay **4 s** para empezar a hablar. Además, los turnos
de hasta 2 s se resuelven solo con Vosk y se evita el coste de NeMo; este
último queda para frases largas. El TTS empieza a hablar con la primera
frase o cláusula, sin esperar a que el modelo termine toda la respuesta.
Para que el habla suene más natural, sintetiza la siguiente frase mientras
reproduce la actual, recorta el silencio de los extremos y deja una pausa
controlada de unos **80 ms** entre frases.

### Profundidad de las respuestas

El núcleo decide la profundidad a partir del texto de cada pregunta, sin
depender del proveedor:

- **Rápida**: saludos, opiniones o preguntas cortas. Responde en 1–2 frases,
  sin listas ni «¿quieres profundizar?», con un tope de 160 tokens y sin
  continuaciones.
- **Normal**: preguntas técnicas o explicaciones sencillas. Responde en 2–5
  frases, hasta 400 tokens.
- **Detallada**: cuando pides explícitamente detalle, pasos, código,
  comparaciones o resoluciones. Usa los límites configurados.

La ventana de contexto también se recorta en las respuestas rápidas, lo que
reduce el prefill y el tiempo hasta el primer token. Al no continuar las
respuestas rápidas se evita además la pausa de una segunda llamada al modelo.

---

## 10. Tests

```bash
pip install pytest
QT_QPA_PLATFORM=offscreen PYTHONPATH=src .venv/bin/python -m pytest -q
```

Cubren:

- Troceado de frases y limpieza para TTS.
- Prompt parametrizado por nombre.
- Historial, ventana de contexto y errores del stream.
- Persistencia TOML y permisos.
- Catálogo de voces por idioma/género.
- Reconstrucción de adaptadores al cambiar configuración.
- Detección de la palabra de activación y normalización del texto.
- Humo de la UI Qt en modo offscreen, incluida la activación por nombre.

---

## 11. Roadmap

1. Adaptador OpenAI-compatible (OpenAI, OpenRouter, Mistral, DeepSeek).
2. Persistencia de conversaciones (SQLite).
3. Pestañas de chat con historial independiente.
4. Agente con herramientas y confirmación humana.
5. Wake word y detección de voz continua.
6. Integración con KiCad vía MCP.
7. Empaquetado con PyInstaller para Windows y AppImage/deb para Linux.

---

## 12. Limitaciones conocidas

- **Groq free tier**: 1000 OTPM. Con `max_tokens=600`, ~1.6 peticiones por
  minuto. Si se excede, la UI muestra el error devuelto por la API.
- **Cold start**: la primera petición tras inactividad puede tardar varios
  segundos en dar el primer token.
- **STT**: palabras de una sílaba siguen siendo ambiguas para cualquier ASR;
  el híbrido Vosk + NeMo reduce mucho los fallos, no los elimina.
- **Conversación automática**: usa Vosk y consume CPU de forma continua
  mientras está activa. En equipos modestos puede notarse; desactívala desde
  Ajustes o el icono de bandeja. Sigue siendo posible algún falso positivo
  con palabras que suenen parecido al nombre.
- **Bandeja en GNOME**: el icono puede no verse sin la extensión
  *AppIndicator and KStatusNotifierItem Support*. En Windows aparece en el
  área de notificación.
- **Barge-in**: se activa al pulsar el micrófono o enviar otro mensaje. La
  conversación automática detecta el nombre para *empezar* a escuchar, pero
  interrumpir una respuesta a media frase sigue requiriendo el botón o un
  mensaje nuevo.
- **Voces**: si falta el archivo `.onnx`, se usa la voz del sistema, que no
  respeta el género elegido.
- **Windows**: el STT usa `sounddevice`; `arecord` y `spd-say` son solo
  respaldos de Linux.

---

## 13. Licencia

Pendiente de definir.

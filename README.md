# Nirvana

Asistente conversacional modular para apoyo técnico y conversación natural.
Núcleo independiente de la interfaz y de los proveedores, con arquitectura
de **puertos y adaptadores** (hexagonal), voz local y APIs de LLM
intercambiables.

**Nirvana** es el nombre del proyecto y también el nombre por defecto del
asistente. El nombre del asistente se puede cambiar en Ajustes. El
repositorio, el paquete Python y el comando de terminal usan `nirvana`.

---

## 1. Estado actual

- **Interfaz Qt 6 (PySide6)** para Linux y Windows: chat con streaming token
  a token, micrófono, ajustes, temas claro/oscuro y vista previa de voz.
- **Proveedores LLM**: **Groq** nativo y **OpenAI-compatible** con `base_url`
  configurable (OpenAI, OpenRouter, DeepSeek, Mistral, Together, Ollama, vLLM,
  LM Studio), ambos con streaming y auto-continuación cuando la respuesta se
  corta por límite de tokens.
- **Profundidad adaptativa** en el núcleo: respuestas rápidas, normales o
  detalladas, con topes de tokens por turno. No depende del proveedor.
- **Robustez de red**: reintentos 429/5xx con backoff y `Retry-After` antes
  del primer token, timeouts configurables, cancelación inmediata aunque la
  red esté bloqueada y presupuesto de contexto por tokens.
- **TTS local con Piper**: modelo persistente, síntesis por frases,
  reproducción en streaming, recorte de silencios y pausa corta entre
  frases. Barge-in al pulsar el micrófono o enviar otro mensaje.
- **STT local híbrido**: Vosk para turnos cortos y NeMo FastConformer ES
  (`sherpa-onnx`) para frases largas. Captura multiplataforma con
  `sounddevice` y respaldo `arecord` en Linux.
- **Conversación automática** por palabra de activación.
- **Descarga de modelos y voces** en el primer arranque: manifiesto
  versionado con `sha256`, descarga en segundo plano y verificación antes de
  instalar; botón «Comprobar modelos» en Ajustes para reintentar.
- **Icono de bandeja** para mostrar/ocultar, escuchar, activar el modo
  automático y salir.
- **Empaquetado**: onedir PyInstaller y `.deb` para Linux; instalador
  `Nirvana-Setup-<versión>.exe` con Inno Setup y onedir para Windows.
  `build.yml` construye, instala/arranca en smoke offscreen y publica los
  artefactos por plataforma en CI (Linux y Windows).
- **Renderizado de Markdown y LaTeX → Unicode** en el chat.
- **231 tests** del núcleo, adaptadores y UI en modo offscreen, también en CI.

Para las decisiones de diseño, el avance por fases y las reglas del
proyecto, consulta:

- [`CONTEXT.md`](CONTEXT.md): decisiones, deuda técnica y preguntas abiertas.
- [`LEVELUP.md`](LEVELUP.md): fases, hitos, próximos pasos y backlog.
- [`AGENTS.md`](AGENTS.md): reglas para agentes y contribuidores.

---

## 2. Requisitos

- Python **3.11 o superior** (probado con 3.13).
- Linux o Windows.
- Micrófono y altavoces para las funciones de voz.
- Una clave de Groq o de un proveedor OpenAI-compatible (para servidores
  locales como Ollama o vLLM puede no hacer falta).

Dependencias de sistema en Linux (PortAudio para `sounddevice`):

```bash
sudo apt update
sudo apt install -y python3-venv libportaudio2 fonts-noto-core fonts-noto-math
```

En Windows, `sounddevice` instala PortAudio con sus wheels.

---

## 3. Instalación

Los artefactos empaquetados se construyen con `packaging/` y el workflow
`.github/workflows/build.yml`: `.deb` y onedir para Linux, instalador Inno
Setup `.exe` y onedir para Windows. Los binarios son autónomos (llevan
Python, dependencias y código), pero **no** incluyen los modelos de voz
(Vosk/NeMo) ni las voces Piper: se descargan en el primer arranque (ver
«Primer arranque»). Esto mantiene los instaladores ligeros.

> **Estado de validación:** `test.yml` y `build.yml` pasan en GitHub
> Actions. En Linux CI instala el `.deb`, comprueba metadatos, contenido e
> iconos, arranca la app `--no-voice` en offscreen y la desinstala sin
> restos. En Windows CI compila onedir + instalador, ejecuta smoke, sonda de
> motores e instalación/desinstalación silenciosa. La prueba interactiva con
> micrófono/altavoces y escritorio real (Ubuntu y Windows 10/11) no está
> automatizada; se recomienda hacerla antes de una publicación pública.

### Linux

**Desde `.deb`**

Instala el paquete generado en CI (`nirvana_<versión>_amd64.deb`) o
construido en local con `./packaging/build_deb.sh`:

```bash
sudo dpkg -i nirvana_<versión>_amd64.deb
```

Instala el binario en `/opt/nirvana/Nirvana`, el enlace `/usr/bin/nirvana`,
la entrada de escritorio y los iconos. Para quitar el paquete:

```bash
sudo dpkg -r nirvana
```

**Desde el onedir**

Descomprime `Nirvana.zip` (artefacto de CI) o usa `dist/linux/Nirvana/` tras
`./packaging/build_linux.sh`:

```bash
unzip Nirvana.zip -d ~/nirvana-onedir
~/nirvana-onedir/Nirvana/Nirvana
```

**Desde código**

```bash
git clone <url-del-repositorio> ~/nirvana
cd ~/nirvana
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

### Windows

**Desde el instalador `.exe`**

Ejecuta `Nirvana-Setup-<versión>.exe` (Inno Setup; artefacto de CI o
generado con `packaging\build_windows.ps1`). Instala en
`C:\Program Files\Nirvana` por defecto, crea el acceso del menú Inicio y
ofrece un acceso de escritorio opcional. La desinstalación elimina solo lo
instalado y conserva `%APPDATA%\nirvana` y los modelos descargados.

**Desde el onedir**

Descomprime `Nirvana.zip` (artefacto de CI) o usa `dist\windows\Nirvana\`
tras `packaging\build_windows.ps1`:

```powershell
Expand-Archive Nirvana.zip -DestinationPath $env:USERPROFILE\nirvana-onedir
& "$env:USERPROFILE\nirvana-onedir\Nirvana\Nirvana.exe"
```

**Desde código**

```powershell
git clone <url-del-repositorio> $env:USERPROFILE\nirvana
cd $env:USERPROFILE\nirvana
py -3 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

### Instalación como paquete (uso diario desde código)

```bash
python -m pip install -e .
nirvana
```

El modo editable mantiene el comando `nirvana` apuntando a este repositorio.
Si mueves la carpeta, vuelve a ejecutar `python -m pip install -e .` desde la
nueva ubicación.

También funciona sin instalar el paquete:

```bash
PYTHONPATH=src python -m nirvana
```

Los lanzadores incluidos resuelven la raíz del repositorio a partir de su
propia ruta, así que funcionan aunque el clon no se llame `nirvana`:

- `scripts/nirvana`: lanzador de terminal para Linux.
- `scripts/nirvana.desktop`: entrada del menú de Linux.
- `scripts/nirvana.bat`: lanzador para Windows.

### Primer arranque

Al primer arranque, si faltan modelos o voces requeridos, Nirvana muestra un
diálogo con la lista de assets, su tamaño y su licencia. La descarga se hace
en segundo plano en `~/.local/share/nirvana/` (Linux) o
`%LOCALAPPDATA%\nirvana\` (Windows), con verificación de tamaño y `sha256`
antes de instalar cada archivo de forma atómica. El manifiesto canónico es
`src/nirvana/data/assets.toml`.

- Se descargan los modelos de Vosk (`small-es`) y las voces Piper requeridas;
  NeMo/sherpa es opcional y aparece con una casilla desmarcada.
- «Descargar ahora» inicia la descarga; «Más tarde» (posponer) deja arrancar
  la app sin descargar: el micrófono queda deshabilitado con un aviso visible
  y el TTS usa la voz del sistema hasta completar la descarga.
- **Ajustes ⚙ → Comprobar modelos** reintenta la descarga de lo que falte y
  vuelve a verificar lo ya presente.
- En un `.deb` o instalador Windows los binarios y dependencias ya van
  incluidos (no hace falta Python en el sistema destino), pero los modelos y
  voces se descargan igualmente en este primer arranque.

---

## 4. Arranque

```bash
nirvana
```

Opciones útiles:

```bash
nirvana --config /ruta/a/config.toml
nirvana --no-voice       # no carga el STT local
nirvana --background     # arranca minimizado en la bandeja
```

Para instalarlo en el menú y en el `PATH` del usuario:

```bash
mkdir -p ~/.local/bin ~/.local/share/applications
cp scripts/nirvana ~/.local/bin/nirvana
cp scripts/nirvana.desktop ~/.local/share/applications/nirvana.desktop
chmod +x ~/.local/bin/nirvana
```

`~/.local/bin` debe estar en `PATH`. En la mayoría de distribuciones ya lo
está; si no, añádelo en tu shell.

---

## 5. Configuración

La configuración se guarda en TOML con permisos restringidos:

- Linux: `~/.config/nirvana/config.toml`
- Windows: `%APPDATA%\nirvana\config.toml`

Puedes cambiarla con la variable `NIRVANA_CONFIG`.

Ejemplo:

```toml
[assistant]
name = "Nirvana"
language = "es"
gender = "female"
voice = "es_MX-claude-high"

[llm]
provider = "groq"           # "groq" u "openai" (OpenAI-compatible)
model = "qwen/qwen3.8-27b"
api_key = ""                # si está vacío se usa la clave del entorno del proveedor
base_url = ""               # solo OpenAI-compatible: p. ej. http://localhost:11434/v1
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

### Proveedores

- **Groq** (`provider = "groq"`): adaptador nativo con el SDK `groq`. Ejemplo
  de modelo: `llama-3.1-8b-instant`.
- **OpenAI-compatible** (`provider = "openai"`): adaptador con el SDK `openai`
  y `base_url` configurable. Cubre OpenAI
  (`base_url = "https://api.openai.com/v1"`, modelo `gpt-4o-mini`),
  OpenRouter, DeepSeek, Mistral, Together y servidores locales como Ollama
  (`base_url = "http://localhost:11434/v1"`, modelo `llama3.1`) o vLLM.
  `base_url` también puede venir de `NIRVANA_OPENAI_BASE_URL` u
  `OPENAI_BASE_URL`; si el servidor local no pide clave, la app pasa un
  marcador interno al SDK.

### Clave API

Se puede introducir en **Ajustes ⚙ → Modelo conversacional → Clave API**.
Si se deja vacía, se resuelve con la variable del proveedor (o el `.env` de
la raíz del proyecto, ignorado por Git):

- Groq: `NIRVANA_GROQ_API_KEY` y después `GROQ_API_KEY`.
- OpenAI-compatible: `NIRVANA_OPENAI_API_KEY` y después `OPENAI_API_KEY`.

El archivo de configuración se escribe de forma atómica con modo `0600`.
Para producción, mantén la clave en el entorno o en un gestor de secretos.

### Variables de entorno

Todas usan el prefijo `NIRVANA_`.

| Variable | Uso |
| :--- | :--- |
| `NIRVANA_GROQ_API_KEY` / `GROQ_API_KEY` | Clave de Groq |
| `NIRVANA_OPENAI_API_KEY` / `OPENAI_API_KEY` | Clave de OpenAI-compatible |
| `NIRVANA_OPENAI_BASE_URL` / `OPENAI_BASE_URL` | URL base de OpenAI-compatible |
| `NIRVANA_MAX_TOKENS` | Tokens por llamada |
| `NIRVANA_MAX_CONT` | Continuaciones máximas |
| `NIRVANA_LLM_TIMEOUT` | Timeout de petición LLM en segundos (60 por defecto) |
| `NIRVANA_LLM_CONNECT_TIMEOUT` | Timeout de conexión LLM en segundos (por defecto igual al de petición) |
| `NIRVANA_LLM_CONTEXT_TOKENS` | Presupuesto de contexto por turno en tokens (6000 por defecto) |
| `NIRVANA_STT_BACKEND` | `hibrido` (por defecto fuera de Windows), `vosk` (por defecto en Windows), `es` |
| `NIRVANA_STT_SILENCIO` | Silencio de fin de turno (0.8 s) |
| `NIRVANA_STT_PAUSA` | Espera extra si la frase queda a medias (1.5 s) |
| `NIRVANA_STT_SILENCIO_INICIAL` | Tiempo para empezar a hablar (4 s) |
| `NIRVANA_STT_VOSK_MAX` | Duración máxima resuelta con Vosk sin NeMo (2 s) |
| `NIRVANA_STT_MODEL` | Modelo NeMo/sherpa |
| `NIRVANA_VOSK_MODEL` | Modelo Vosk |
| `NIRVANA_INPUT_DEVICE` | Índice/nombre del micrófono para `sounddevice` |
| `NIRVANA_TTS_GAP` | Pausa entre frases sintetizadas (0.08 s) |
| `NIRVANA_VOICES_DIR` | Directorio de voces Piper |
| `NIRVANA_VOICES_CATALOG` | Catálogo de voces TOML |
| `NIRVANA_CONFIG` | Ruta alternativa de `config.toml` |

---

## 6. Voces

El catálogo versionado está en `src/nirvana/data/catalog.toml`. En desarrollo
también se puede usar `voices/catalog.toml` (ignorado por Git) para apuntar a
voces locales.

Voces incluidas:

| Voz | Idioma | Género | Calidad |
| :--- | :--- | :--- | :--- |
| `es_AR-daniela-high` | Español (Argentina) | Femenina | high |
| `es_MX-claude-high` | Español (México) | Femenina | high |
| `es_ES-davefx-medium` | Español (España) | Masculina | medium |

La app descarga estas voces automáticamente desde el manifiesto. Como
alternativa solo para desarrollo local, se pueden descargar a mano:

```bash
mkdir -p ~/nirvana/voices
cd ~/nirvana/voices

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

Vosk y NeMo se descargan con el flujo automático del primer arranque
(«Comprobar modelos» en Ajustes permite reintentar). Como alternativa solo
para desarrollo local, se pueden descargar a mano.

### Vosk `small-es` (turnos cortos)

```bash
mkdir -p ~/nirvana/models
cd ~/nirvana/models
wget -c "https://alphacephei.com/vosk/models/vosk-model-small-es-0.42.zip"
unzip -q vosk-model-small-es-0.42.zip
rm vosk-model-small-es-0.42.zip
```

### NeMo FastConformer ES int8 (frases largas)

```bash
cd ~/nirvana/models
wget -c "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-nemo-fast-conformer-transducer-es-1424-int8.tar.bz2"
tar xjf sherpa-onnx-nemo-fast-conformer-transducer-es-1424-int8.tar.bz2
rm sherpa-onnx-nemo-fast-conformer-transducer-es-1424-int8.tar.bz2
```

Si solo instalas Vosk, la app funciona igualmente usando Vosk para todo.
En Windows el backend por defecto es `vosk`; en Linux y macOS es `hibrido`.
El backend híbrido elige motor según duración y número de palabras.

---

## 8. Arquitectura

```text
src/nirvana/
├── __init__.py
├── __main__.py              # python -m nirvana
├── bootstrap.py             # composition root: cablea adaptadores
├── config.py                # rutas, catálogo de voces, .env
├── core/
│   ├── models.py            # Message, Voice, AssistantProfile, AppConfig
│   ├── ports.py             # ChatModel, TextToSpeech, SpeechToText, ProfileStore
│   ├── prompt.py            # build_system_prompt(profile, depth)
│   ├── depth.py             # profundidad adaptativa
│   ├── chunker.py           # frases para TTS + limpieza
│   ├── conversation.py      # historial y streaming
│   └── assistant.py         # fachada de aplicación
├── adapters/
│   ├── assets/              # manifiesto, descarga y descompresión de modelos
│   ├── llm/groq.py          # GroqChatModel
│   ├── llm/openai_compat.py # OpenAICompatChatModel
│   ├── tts/piper.py         # PiperTTS + SpeechSink
│   ├── stt/local.py         # Vosk + NeMo ES + captura
│   ├── config/toml_store.py # persistencia TOML
│   └── ui/qt/               # ventana, ajustes, widgets, markdown, tema
└── data/                    # catálogo de voces y manifiesto de assets
```

### Puertos principales

| Puerto | Responsabilidad | Adaptadores |
| :--- | :--- | :--- |
| `ChatModel` | Respuesta conversacional con streaming | Groq, OpenAI-compatible |
| `TextToSpeech` | Sintetizar y reproducir voz | Piper, sistema |
| `SpeechToText` | Capturar y transcribir | Vosk + NeMo ES |
| `ProfileStore` | Persistir configuración | TOML local |

El núcleo no importa PySide6, Piper, Vosk ni SDKs de proveedores
(Groq/OpenAI). Cada adaptador traduce
entre su tecnología y los tipos del dominio.

### Flujo de un turno

1. La UI envía el texto a `Assistant.stream_reply()`.
2. `Conversation` añade el mensaje, construye el system prompt desde el
   perfil y la profundidad, y llama al `ChatModel`.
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
  respuesta en curso (barge-in).
- **Nueva conversación**: limpia el contexto y vuelve al estado inicial.
- **Conversación automática**: actívala en **Ajustes ⚙ → Conversación
  automática**. Mientras trabaja en segundo plano, la app escucha solo el
  nombre del asistente; al oírlo empieza a escuchar tu pregunta. Se pausa
  automáticamente mientras habla, escucha o responde. Puedes añadir alias
  separados por comas (por ejemplo `oye nirvana, hey nirvana`).
- **Tema claro/oscuro**: el botón ☾/☀ de la cabecera cambia el tema al
  instante y lo guarda.
- **Icono de bandeja**: mostrar/ocultar, escuchar ahora, activar la
  conversación automática y salir. Cerrar la ventana la oculta en la bandeja.
- **Ajustes ⚙**: nombre del asistente, idioma/género/voz, proveedor, modelo,
  URL base (solo OpenAI-compatible), clave API, respuesta por audio,
  conversación automática, tema y tamaño de texto.

La configuración se aplica al guardar. Los cambios de modelo o de voz
reconstruyen solo el adaptador afectado; la conversación actual se conserva.

---

## 10. Voz, latencia y profundidad

### Pausas de escucha

El turno se cierra tras **0,8 s** de silencio. Si la frase termina en un
conector o muletilla (“y”, “pero”, “que”, “este”…), no hay texto todavía o
el reconocedor sigue cambiando, se concede una **pausa extra de hasta 1,5 s**.
Vosk puede cerrar un segmento a mitad de frase en una pausa natural: se
acumulan todos los segmentos para no perder lo ya reconocido, y el recorte
conserva las pausas internas. Si la transcripción de Vosk parece pobre para
la duración del audio, se usa NeMo para evitar entender mal.

La autocalibración está integrada en el STT local: una sonda inicial de
0.25 s mide la pausa natural, se acumulan muestras (ventana 32, percentil 80,
límite 1.2–1.8 s), el valor se persiste en el estado de la app y se aplica
como `doubt_seconds()` en el endpointing. El valor calibrado se muestra en
Ajustes en modo solo lectura. El detalle de diseño vive en
[`CONTEXT.md`](CONTEXT.md); el avance por fases, en [`LEVELUP.md`](LEVELUP.md).

### Pausas al hablar

El TTS empieza con la primera frase o cláusula, sin esperar a que el modelo
termine toda la respuesta. Sintetiza la siguiente frase mientras reproduce la
actual, recorta el silencio de los extremos y deja una pausa controlada de
unos **80 ms** entre frases.

### Profundidad de las respuestas

El núcleo decide la profundidad a partir del texto de cada pregunta, sin
depender del proveedor:

- **Rápida**: saludos, opiniones o preguntas cortas. 1–2 frases, sin listas
  ni «¿quieres profundizar?», con un tope de 160 tokens y sin continuaciones.
- **Normal**: preguntas técnicas o explicaciones sencillas. 2–5 frases,
  hasta 400 tokens.
- **Detallada**: cuando pides detalle, pasos, código, comparaciones o
  resoluciones. Usa los límites configurados.

La ventana de contexto también se recorta en las respuestas rápidas, lo que
reduce el prefill y el tiempo hasta el primer token.

---

## 11. Tests

```bash
QT_QPA_PLATFORM=offscreen PYTHONPATH=src .venv/bin/python -m pytest -q
```

Cubren:

- Troceado de frases y limpieza para TTS.
- Prompt parametrizado por nombre y profundidad.
- Historial, ventana de contexto y errores del stream.
- Persistencia TOML y permisos.
- Catálogo de voces por idioma/género.
- Reconstrucción de adaptadores al cambiar configuración, incluido el
  cambio de proveedor en caliente.
- Adaptador OpenAI-compatible y registro de proveedores con clientes falsos,
  sin red.
- Reintentos D12, cancelación con read bloqueado, timeouts y presupuesto de
  contexto por tokens, con clientes falsos y sin red.
- Detección de la palabra de activación, segmentos Vosk y recorte de audio.
- TTS: recorte de silencios y hueco entre frases.
- Humo de la UI Qt en modo offscreen.

---

## 12. Limitaciones conocidas

- **Proveedores**: Groq y OpenAI-compatible están cableados. Anthropic,
  Gemini, la Responses API de OpenAI y Azure quedan fuera.
- **Groq free tier**: 1000 OTPM. Con `max_tokens=600`, ~1.6 peticiones por
  minuto. Si se excede, la UI muestra el error devuelto por la API; la
  política D12 reintenta 429/5xx antes del primer token.
- **Persistencia**: las conversaciones se pierden al cerrar la app; todavía
  no hay almacenamiento en SQLite.
- **Tokenización aproximada**: el presupuesto de contexto usa
  `len(texto)//4 + 4` tokens por mensaje, sin tokenizer real; puede desviarse
  en textos muy técnicos o idiomas concretos.
- **Conversación automática (wake word)**: usa Vosk y consume CPU de forma
  continua. Puede haber falsos positivos con palabras que suenen parecido al
  nombre.
- **Seguridad**: las claves API pueden guardarse en `config.toml` local
  (modo 0600) o resolverse del entorno; no hay llavero del sistema (keyring).
- **Empaquetado**: los artefactos `.deb`, instalador `.exe` y onedir se
  construyen y validan automáticamente en CI (instalación, smoke offscreen,
  sonda de motores y desinstalación). Queda recomendada una comprobación
  manual interactiva con micrófono/altavoces reales en Ubuntu y Windows
  10/11 antes de publicar.
- **STT**: palabras de una sílaba siguen siendo ambiguas para cualquier ASR;
  el híbrido Vosk + NeMo reduce fallos, no los elimina.
- **Bandeja en GNOME**: puede requerir la extensión *AppIndicator and
  KStatusNotifierItem Support*.
- **Barge-in**: se activa al pulsar el micrófono o enviar otro mensaje; la
  conversación automática no interrumpe una respuesta a media frase.
- **Voces**: si falta el `.onnx`, se usa la voz del sistema, que no respeta
  el género elegido.
- **Windows**: `arecord` y `spd-say` son respaldos de Linux.

---

## 13. Documentación y evolución

- [`CONTEXT.md`](CONTEXT.md): decisiones, deuda técnica y preguntas
  abiertas. Es el punto de partida para nuevas decisiones de diseño.
- [`LEVELUP.md`](LEVELUP.md): progreso por fases, próximos pasos y backlog.
- [`AGENTS.md`](AGENTS.md): reglas de arquitectura, comandos y definición de
  terminado para agentes y contribuidores.

---

## 14. Licencia

Nirvana se distribuye bajo la licencia **MIT** (ver [`LICENSE`](LICENSE)).
Las licencias de dependencias y modelos empaquetados o descargados están
relacionadas en [`THIRD_PARTY.md`](THIRD_PARTY.md).

# CONTEXT.md

Contexto vivo de **Nirvana** para tomar decisiones de diseño sin reconstruir
la historia desde cero.

> Este archivo no sustituye al `README.md`. Aquí van las decisiones, los
> porqués, la deuda técnica y las preguntas abiertas. El avance por fases
> vive en `LEVELUP.md`. Actualiza este archivo cuando cambie una decisión
> o una suposición importante.

Última actualización: **2026-12-23**.

---

## 1. Identidad y nomenclatura

| Elemento | Decisión |
| :--- | :--- |
| Proyecto | **Nirvana** |
| Raíz | `~/nirvana` |
| Paquete / distribución | `nirvana` |
| Comando | `nirvana` |
| `APP_ID` | `nirvana` |
| Asistente por defecto | **Nirvana** (configurable) |
| Configuración | `~/.config/nirvana/config.toml` |
| Estado | `~/.local/state/nirvana/` en Linux; `%LOCALAPPDATA%\nirvana\` en Windows (helper `default_state_dir()`, ver D9) |
| Datos | `~/.local/share/nirvana/` (voces y modelos; `default_data_dir()`) |
| Variables de entorno | `NIRVANA_*` |

### Por qué Nirvana

- *Nirvana* es el despertar en el zen: una palabra corta, pronunciable en
  español y en inglés, y usable como marca, paquete, comando y carpeta.
- El proyecto y el asistente comparten nombre por defecto para que la
  instalación, la documentación y la interfaz hablen de lo mismo.
- El nombre del asistente es configurable en Ajustes. Cambiarlo no altera
  el paquete, las rutas ni el comando.
- No se mantienen alias de nombres anteriores: una instalación nueva se
  explica sola y no arrastra rutas ni variables heredadas.

### Instalación de referencia

- El repositorio se clona en `~/nirvana`.
- El paquete se instala en modo editable desde esa raíz con
  `python -m pip install -e . --no-deps`.
- Los lanzadores `scripts/nirvana`, `scripts/nirvana.desktop` y
  `scripts/nirvana.bat` resuelven la raíz a partir de su propia ubicación.
- Al mover el repositorio hay que reinstalar el modo editable: el archivo
  `.pth` guarda la ruta absoluta anterior.

---

## 2. Visión

North Star del producto:

1. Un asistente técnico conversacional que se sienta natural al hablar y
   al escuchar.
2. Funciona con los proveedores de LLM más comunes sin cambiar el núcleo.
3. Mantiene la voz y la configuración en local por defecto.
4. Es fácil de instalar, extender y depurar.

No objetivos por ahora: multiusuario, sincronización en la nube, app móvil.

---

## 3. Decisiones de diseño tomadas

### D1. Arquitectura hexagonal

El núcleo no conoce UI, red, audio ni SDKs. Los puertos son `ChatModel`,
`TextToSpeech`, `SpeechToText` y `ProfileStore`. Esto permite cambiar de
proveedor o de motor de voz sin tocar la conversación.

**Consecuencia:** cualquier proveedor nuevo va en `adapters/`, nunca en
`core/`.

### D2. Profundidad adaptativa en el núcleo

`core/depth.py` clasifica la pregunta y produce `GenerationOptions`
(`max_tokens`, `max_continuations`) y un prompt específico. El adaptador solo
obedece los límites.

**Por qué:** reduce latencia y coste sin depender del proveedor. Una
respuesta rápida no paga una segunda llamada de continuación.

### D3. STT híbrido

Vosk resuelve turnos cortos; NeMo resuelve frases largas. Si el texto de
Vosk es pobre para la duración del audio, se paga NeMo para reducir errores.

**Por qué:** Vosk es rápido y barato; NeMo mejora la calidad cuando importa.
El umbral evita cargar NeMo en cada turno.

### D4. Endpointing tolerante

Base de 0.8 s y pausa de duda de 1.5 s si el texto termina en conector, no
hay texto o el reconocedor sigue cambiando. Se acumulan segmentos de Vosk y
se conservan pausas internas.

**Por qué:** el usuario debe poder terminar una idea sin que el turno se
cierre a media frase, sin penalizar siempre la latencia.

### D5. TTS natural y continuo

Un solo stream, silencios recortados, 80 ms entre frases y síntesis
adelantada.

**Por qué:** Piper deja silencios irregulares al final de cada frase; el
recorte y el hueco fijo suenan más naturales y evitan pausas por generación.

### D6. Groq primero, proveedores después

Groq tiene streaming, latencia baja y free tier útil para iterar. El puerto
`ChatModel` ya es agnóstico; el siguiente paso es un adaptador
OpenAI-compatible.

**Por qué:** no tiene sentido diseñar toda la capa multi-proveedor antes de
validar el producto con uno.

### D7. Configuración local y sencilla

TOML atómico, `0600`, claves en entorno o archivo. Sin backend ni base
de datos todavía.

**Por qué:** el proyecto es local-first y debe ser fácil de auditar.

### D8. Un solo nombre

Proyecto, paquete, comando, `APP_ID` y asistente por defecto usan `Nirvana`.
El nombre del asistente se puede cambiar en Ajustes, pero el resto de la
identidad no depende de él.

**Por qué:** evita confusión entre marca, producto y persona, y simplifica
la instalación y el soporte.

### D9. Separación data / state

`~/.local/share/nirvana/` guarda datos inmutables (voces Piper, modelos Vosk/NeMo).
`~/.local/state/nirvana/` guarda estado mutable (pausa calibrada, futuras sesiones).
Ambas rutas salen de helpers en `config.py`; ningún módulo compone paths a mano.
`default_state_dir()` delega en `platformdirs.user_state_dir(APP_ID)`: respeta
`XDG_STATE_HOME` en Linux y resuelve `%LOCALAPPDATA%\nirvana\` en Windows.
Los modelos y voces se resuelven con `resolve_vosk_model()`,
`resolve_nemo_model()`, `resolve_voice_file()`, `default_voices_dir()` y
`default_catalog_path()` en este orden: variable de entorno → `data_dir`
canónico → repo local en desarrollo (`models/`, `voices/`) → catálogo
empaquetado relativo a `__file__`. El fallback de repo nunca se usa con
`is_frozen_build()`; `load_environment()` también se cortocircuita en
congelado y `find_project_root()` queda solo para `.env` en desarrollo.
`stt_model_paths()` conserva su firma sobre los resolvedores.

**Por qué:** XDG. `default_data_dir()` es la base de datos inmutables y el
destino canónico del descargador de assets; los binarios congelados no tienen
raíz de repo y no deben depender de `Path.cwd()`. Distinguir `data_dir` de
`state_dir` mantiene los modelos descargados fuera del estado mutable.

### D10. "Perfil" = `AppConfig.assistant`

No hay multiusuario. `AssistantProfile` (name, language, gender, voice_id) vive
dentro de `AppConfig`. Cuando se diga "por perfil", significa "por instalación".

**Por qué:** el código ya lo resuelve así (`models.py:68-75`, `ports.py:100-112`).
Introducir una entidad nueva sin segundo usuario sería deuda sin retorno.

### D11. Wake word es capacidad de Vosk (ciclo actual)

`wake_supported` y `start_wake_listener` son contrato duck-typed del adaptador STT
(`adapters/stt/local.py`). No hay puerto `WakeWordDetector`. Se revisa si aparece
un segundo motor STT.

**Por qué:** un puerto con una implementación no paga su coste. Pero el contrato
queda escrito aquí, no en `getattr` silencioso (`assistant.py:86-126`).

### D12. Reintentos solo antes del primer token

Antes del primer token: `429` → backoff 1/2/4 s (máx 3); `5xx` → backoff 1/2 s
(máx 2). Después del primer token: cancelar turno con aviso, no reintentar.
Cancelación independiente de recepción de tokens.

**Por qué:** reintentar tras emitir duplica salida. `groq.py:139-147` ya reintenta
antes del primer token para `reasoning_effort`; extender esa política, no inventar
otra.

### D13. Empaquetado multisistema

El mismo código base produce un instalador Windows y un paquete Linux:

- Windows: **PyInstaller onedir + Inno Setup**. Sin MSI ni firma por ahora.
- Linux: paquete `.deb` con entrada de escritorio.
- Instalador **autónomo**: binario congelado, sin Python en la máquina destino.
- Modelos y voces se **descargan en el primer arranque** con verificación de
  checksum; Vosk small-es no viaja en el instalador (decisión del spike) y
  NeMo/sherpa es opcional descargable.

**Por qué:** los modelos (NeMo, voces Piper y Vosk) pesan cientos de MB y
convertirían el instalador en algo enorme; la descarga diferida mantiene el
binario ligero y verificable. El empaquetado es el cierre del ciclo (Fase 4),
no el primer paso, pero su viabilidad se comprueba ya con un spike de informe.

### D14. STT por plataforma

- Windows: **Vosk es el motor por defecto** (`LocalSTT`); NeMo/sherpa queda
  opcional y descargable.
- Los modelos Parakeet sin uso y el backend `parakeet` se retiraron del
  repositorio (T4).

**Por qué:** sherpa-onnx añade binarias nativas y peso al instalador de
Windows; Vosk cubre el caso común y NeMo se reserva para quien lo pida. Los
modelos sin cablear son deuda y confusión.

### D15. Licencia MIT + THIRD_PARTY.md

El proyecto se distribuye bajo **MIT** y acompaña un `THIRD_PARTY.md` con
las licencias de dependencias y modelos incluidos o descargados.

**Por qué:** Debian exige copyright declarado; sin licencia no hay `.deb`
ni distribución pública. MIT es compatible con las dependencias actuales y
sencillo de auditar.

### D18. Assets descargables: manifiesto versionado y descargador de adaptador

`src/nirvana/data/assets.toml` es la fuente canónica de metadatos de los
assets descargables (id, kind, engine, url, archive, sha256, size_bytes,
dest, license, required_on, optional). El manifiesto es package-data y los
specs copian `src/nirvana/data/`; no se duplica en `packaging/`. Los `sha256`
y tamaños son de los archivos reales publicados.

`adapters/assets/downloader.py` usa solo la biblioteca estándar: selecciona
faltantes según plataforma y `data_dir`, descarga en streaming a `*.part`,
verifica tamaño y `sha256`, descomprime zip/tar.bz2 con `zipfile`/`tarfile`,
hace renombrado atómico y reintenta una vez ante error de red. Los destinos
quedan bajo `default_data_dir()` con permisos `0700/0600`; los assets ya
presentes con suma válida se omiten. El diálogo de primer arranque y
«Comprobar modelos» en Ajustes consumen el descargador; si se pospone, STT
se deshabilita con aviso y TTS cae a la voz del sistema. No hay topes de red
en el núcleo ni puerto nuevo hasta que exista un segundo consumidor.

**Por qué:** los instaladores no pueden llevar los modelos por tamaño; el
manifiesto permite auditar licencias y actualizar un asset sin tocar código.
Mantener la red y descompresión en `adapters/assets/` conserva el núcleo puro
y los tests sin red.

---

## 4. Diseño pendiente: autocalibración de la pausa

**Objetivo:** que `W` (pausa de duda, hoy 1.5 s) se adapte al ritmo real del
usuario dentro de `[1.2, 1.8]`, sin cortar ideas a medias.

### El problema estadístico

Si solo se miden las pausas que se reanudan antes de `W`, las pausas que
provocan un corte nunca se observan: el cierre las censura. Calibrar solo con
esas muestras puede bajar `W`, pero no subirlo cuando el usuario necesita más.

### Solución propuesta: sonda de cierre

- `B = 0.8 s` fijo (silencio base).
- `W` adaptativo en `[1.2, 1.8]`.
- `S = 0.25 s` de sonda solo cuando la frase parece incompleta.
- Al llegar a `W`, no cerrar inmediatamente: capturar `S` adicionales.
  - Si vuelve la voz, se registra la pausa y el turno continúa.
  - Si no vuelve, se cierra en `W + S`.

Así se obtienen muestras no censuradas hasta `W + S` y se da una última
oportunidad al usuario.

### Muestras

Registrar `p = t_voz_reanudada - t_último_bloque_con_voz` si:

1. `B + 0.05 ≤ p ≤ W + S`.
2. La voz reanudada dura al menos 0.25 s (dos bloques).
3. La pausa ocurrió en modo duda o en la sonda.

No incluir pausas cortas entre palabras: hundirían `W` a 1.2 s.

### Estimador

Ventana de 32 muestras (el calibrador actual usa `es` fijo):

```python
if len(muestras) < 4:
    return W

q = percentil(muestras, 80)
objetivo = clamp(q + 0.30, 1.20, 1.80)

if objetivo > W:
    W = min(objetivo, W + 0.20)   # subir rápido
elif objetivo < W - 0.05:
    W = max(objetivo, W - 0.10)   # bajar despacio
return W
```

- p80 prioriza no cortar.
- Banda muerta de 0.05 s para evitar oscilación.
- Sin muestras, se queda en 1.5 s.

### Persistencia (vigente)

- Ruta: `stt_pause.json` en `default_state_dir()` (`~/.local/state/nirvana/`).
- Esquema real: `{"version": 1, "samples": [float, ...]}`; no guarda
  `language` ni `W`.
- Escritura atómica, `0600` best-effort, cada 5 muestras registradas y en
  `LocalSTT.shutdown()`.
- Al cargar: si falta, corrupto o `version` desconocida → sin muestras; el
  calibrador parte de su valor inicial (1.5 s).
- `NIRVANA_STT_PAUSA` queda como override manual (gana sobre el calibrado).
- Estado actual: `LocalSTT` crea `PauseCalibrator(language="es")` con idioma
  fijo y un único archivo; keyear por `AppConfig.assistant.language` (D10)
  queda como objetivo pendiente, no implementado.

### Integración prevista

- `core/pause.py`: lógica pura `PauseCalibrator`.
- `adapters/stt/local.py`: sonda y registro de muestras; usa
  `calibrator.doubt_seconds()`.
- `bootstrap.py`: carga/guarda estado.

### Integración vigente (F1.2–F1.3)

- La sonda arranca cuando el silencio supera la base `B` (0.8 s): se anota
  `pausa_desde = último_bloque_con_voz`; si la voz vuelve con dos bloques
  seguidos, la muestra es `ahora - pausa_desde` y se registra solo si
  supera `B + 0.05` y cae en `[0.5, 3.0]` s (pausas anómalas fuera).
  Si el turno se cierra durante la sonda, la muestra queda censurada y no
  se registra: el diseño solo alimenta el estimador con reanudaciones.
- Persistencia **en ambos momentos**: cada 5 muestras registradas (lote) y
  en `LocalSTT.shutdown()` para guardar el resto; escritura best-effort
  que ante `OSError` registra un aviso y no rompe la sesión.
- `NIRVANA_STT_PAUSA` sigue siendo override manual y gana sobre el valor
  calibrado; sin él, el endpointing usa `calibrator.doubt_seconds()` con
  el clamp `[1.2, 1.8]` aplicado solo dentro de `core/pause.py`.

### Preguntas cerradas

- Sonda 0.25 s (suficiente para dos bloques de Vosk).
- Persistencia en `stt_pause.json`: un archivo global con `language="es"`
  fijo; keyear por idioma queda como objetivo pendiente, no implementado.
- Valor calibrado visible en Ajustes: sí, solo lectura.
- Señal de "corte probable": fase 2, no ahora.

---

## 5. Evaluación de APIs LLM

### Estado

| API / proveedor | Estado |
| :--- | :--- |
| Groq | ✅ Adaptador nativo (`groq.py`) |
| OpenAI Chat Completions / OpenAI-compatible | ✅ Adaptador `openai_compat.py` con `base_url` (D18) |
| OpenRouter, DeepSeek, Mistral, Together, Fireworks | ✅ Vía OpenAI-compatible |
| Ollama, vLLM, LM Studio | ✅ Vía OpenAI-compatible |
| OpenAI Responses | ❌ Sin adaptador |
| Anthropic Messages | ❌ Sin adaptador |
| Google Gemini | ❌ Sin adaptador |
| Azure OpenAI | ❌ Fuera de alcance (requiere api-key + api-version + deployment) |

### Qué falta

- Adaptadores específicos de Anthropic y Gemini si se necesitan; Responses
  API de OpenAI y Azure quedan fuera. Los reintentos D12, timeouts
  configurables, cancelación independiente del token y presupuesto de
  contexto por tokens ya están implementados (D19).

### Decisión recomendada

Construir **un** adaptador OpenAI-compatible antes que tres adaptadores
específicos (aplicado en D18). Después, añadir Anthropic/Gemini solo si hay
demanda real. Evitar LiteLLM como dependencia principal salvo que el
mantenimiento de adaptadores se vuelva caro: añade peso y menos control sobre
streaming, errores y parámetros.

### Deuda retirada: hack groq + base_url

`bootstrap.py` reenviaba `base_url` al SDK Groq como apaño para endpoints
OpenAI-compatibles. Se retiró al añadir `adapters/llm/openai_compat.py`
(D18): ahora `provider="openai"` usa el SDK `openai` y `base_url`, y el
adaptador Groq ya no acepta `base_url`. La deuda queda registrada para no
reintroducir el atajo.

---

## 6. Deuda técnica y riesgos

- **Tokenización aproximada**: el presupuesto de contexto usa
  `len(texto)//4 + 4` tokens por mensaje, sin tokenizer real (D19). Es
  suficiente para modelos pequeños, pero puede desviarse en idiomas o
  contenido muy técnico.
- **Proveedores**: Groq y OpenAI-compatible están cableados; Anthropic,
  Gemini, Responses API y Azure siguen fuera. `api_key` puede persistirse en
  `config.toml` (modo 0600) o resolverse del entorno por proveedor.
- **Autocalibración integrada y visible**: el STT carga muestras, usa
  `doubt_seconds()` en el endpointing y persiste por lote y al cerrar; Ajustes
  muestra el valor calibrado en modo solo lectura.
- **Rutas de modelos y voces**: ya resueltas por plataforma en `config.py`
  (entorno → `data_dir` → repo solo en desarrollo; ver D9). Verificadas en
  binarios congelados de CI (T10), incluidas la sonda de motores Windows y la
  instalación/arranque del `.deb`.
- **TTS**: el hueco de 80 ms es global; no se adapta a puntuación ni a
  prosodia.
- **STT**: palabras de una sílaba y ruido de fondo siguen siendo difíciles.
- **Wake word**: consume CPU continua y puede tener falsos positivos.
- **Persistencia**: las conversaciones se pierden al cerrar.
- **Empaquetado**: existen `debian/`, `packaging/linux/`, `packaging/win/`,
  `nirvana.iss`, scripts de build, `build.yml` y un `.deb` local. T3, T7, T8,
  T9, T10 y T11 están hechos; CI construye artefactos Linux/Windows y valida
  instalación, smoke offscreen y sonda de motores. La prueba interactiva con
  audio real y escritorio Windows 10/11/Ubuntu no está automatizada; se
  recomienda como comprobación manual previa a publicación.
- **T10 completada (CI verde)**: `test.yml` y `build.yml` pasan en GitHub
  Actions (run `51736433878`, commit `9584031`). En Linux se instala el
  `.deb`, se comprueban metadatos/contenido/iconos, arranca `--no-voice`
  offscreen y se desinstala sin restos; en Windows se compila onedir +
  instalador, pasan smoke, engine probe y la instalación/desinstalación
  silenciosa. El paquete declara dependencias explícitas y omite
  `dh_makeshlibs`/`dh_shlibdeps`/`dh_dwz`/`dh_strip` sobre el payload
  congelado (ver `debian/README.md`).
- **Seguridad**: claves en TOML local o entorno; no hay keyring.
- **CI**: `test.yml` ejecuta pytest con dependencias Qt del sistema;
  `build.yml` añade la matriz Linux/Windows con builds, artefactos, sonda de
  DLLs e instalación/desinstalación. `compileall` y lint siguen fuera de CI
  (salvo `lintian` informativo en Linux). Las actions `@v4`/`@v5` emiten
  avisos de deprecación de Node.js 20 sin bloquear el workflow.
- **`default_data_dir()`**: base de `models/`, `voices/` y del descargador
  de assets; las rutas de datos se resuelven con los helpers de `config.py`.
- **Licencia**: MIT aplicada (`LICENSE`), `THIRD_PARTY.md` y
  `debian/copyright` presentes (D15).

### Spike de empaquetado (Fase 4, T1, 2026-12-21)

Ejecutado en Linux con la pila real (Python 3.13, PyInstaller 6.22.3) y
estimado en Windows por tamaño de wheels `win_amd64` (sin ejecución en el
spike; T10 validó después el runner Windows con smoke, engine probe e
instalación silenciosa).

Resultados Linux (onedir):

- Por dependencia: PySide6 173 MB; vosk 56 MB (**requiere
  `--collect-all vosk`**: sin él, PyInstaller no copia `libvosk.so` y el
  binario muere en `vosk/__init__.open_dll`); sherpa-onnx 59 MB (sin hook);
  piper 101 MB (sin hook); sounddevice 75 MB (incluye PortAudio); NumPy
  71 MB.
- Pila de voz completa sin Qt: 181 MB onedir / 87 MB zip; con el hook de
  vosk: 222 MB onedir / 115 MB zip. Congelados y verificados en runtime:
  Vosk (solo con `collect-all`), NeMo/sherpa y una voz Piper.
- App real `--no-voice` (pila completa incluida Qt): **326 MB onedir /
  178 MB zip**, build 47 s, arranque en frío ≈ 9–10 s hasta reposo de CPU,
  RSS máximo ≈ 106 MB. La UI queda viva en offscreen dentro del bundle.
- Duplicación de `onnxruntime`: hay dos copias de `libonnxruntime.so`
  (raíz `_internal` y `sherpa_onnx/lib`). Probado en runtime: la copia de
  la raíz es prescindible y la de `sherpa_onnx/lib` es la necesaria
  (quitar esta rompe NeMo). `uvloop` (16 MB, arrastrado por el SDK de
  Groq) también resultó prescindible: la app sigue viva sin él.

Estimación Windows (wheels comprimidos): PySide6 dividido suma ≈ 118 MB
(essentials 78 + addons 39 + shiboken 1); piper-tts 33 MB; vosk 13 MB;
numpy 12 MB; sherpa-onnx **2,7 MB** (inusualmente pequeño: hay que verificar
en runner real que sus DLLs cargan; el motor sherpa debe ir incluido porque
un binario congelado no puede instalar paquetes después). El onedir Windows
estimado queda en el orden de 300–380 MB y el instalador comprimido en
180–210 MB, ya en el borde del umbral.

Decisiones tomadas:

1. El umbral de tamaño aplica al **instalador final comprimido** (≤ 180 MB),
   no al onedir descomprimido.
2. **Vosk small-es (38 MB comprimido) no viaja en el instalador**: con él el
   comprimido se va a ~190–205 MB. Se descarga por manifiesto en el primer
   arranque.
3. El motor sherpa-onnx **permanece en el bundle** en ambas plataformas (en
   Windows es barato en wheel y es la única forma de ofrecer NeMo); lo
   opcional y descargable es el **modelo** NeMo, no el motor.
4. Exclusiones validadas para los specs: copia raíz de
   `libonnxruntime.so` (se conserva `sherpa_onnx/lib`) y `uvloop`; juntas
   devuelven margen (~40 MB onedir) al presupuesto comprimido.
5. Hooks mínimos confirmados: `collect-all vosk`; sherpa, piper,
  sounddevice y NumPy se congelan sin hook adicional en Linux.

### D16. Icono de Nirvana (carta con corazón negro invertido)

Fuente de verdad vectorial: `src/nirvana/data/icons/nirvana.svg` (carta +
corazón invertido) y `nirvana-small.svg` (solo corazón, para 16–24 px).
Regeneración con `packaging/icons/build.py`, que rasteriza con Qt/QtSvg
(sin dependencias nuevas) y escribe: PNG con tinta oscura (`nirvana-<n>.png`)
y clara (`nirvana-light-<n>.png`) para que Qt elija según el tema, más la
variante Windows con placa `#f5f5f5` y tinta negra y el `nirvana.ico`
multi-tamaño en `packaging/icons/generated/`. Máster transparente en
Linux; Windows recibe la placa porque su shell espera iconos "llenos".
La UI fija el icono de ventana a nivel de QApplication y la bandeja usa
la variante small según el tema activo.

### D17. Añadir proveedor = nuevo build; la arquitectura no cambia

El núcleo sigue sin importar SDKs de proveedor; cada SDK vive en
`adapters/llm/<proveedor>.py` y el registro de `bootstrap.py` es
`PROVIDER_FACTORIES` + `PROVIDERS` + `build_llm()`. Los specs de PyInstaller
son agnósticos al proveedor: hoy incluyen `groq` y `openai`, y añadir
Anthropic/Gemini al empaquetado es añadir un `hidden-import`/`collect-all`
del SDK y reconstruir el instalador. Un binario congelado no puede instalar
SDKs después: publicar un proveedor nuevo en destino exige rebuild del
instalador. Nada de httpx, pydantic, anyio ni certifi se excluye del bundle;
`uvloop` queda excluido (validado en el spike) y se re-evaluará si un
proveedor lo necesita.

### D18. Proveedores soportados: Groq nativo y OpenAI-compatible

Groq conserva `adapters/llm/groq.py` con el SDK `groq` (streaming propio).
El resto de APIs con formato Chat Completions usa
`adapters/llm/openai_compat.py` con el SDK `openai` (`openai>=1.50,<2`) y
`base_url` configurable: OpenAI, OpenRouter, DeepSeek, Mistral, Together,
Fireworks, Ollama, vLLM y LM Studio. `base_url` se puede indicar en Ajustes o
con `NIRVANA_OPENAI_BASE_URL`/`OPENAI_BASE_URL`; sin clave y con `base_url`
local se pasa el marcador `not-needed` al SDK. `resolve_api_key` resuelve
`NIRVANA_OPENAI_API_KEY`/`OPENAI_API_KEY` para `provider="openai"`.

**Por qué:** un único adaptador cubre la mayoría de proveedores sin
triplicar código; Groq mantiene su SDK nativo. Se retira el hack
`groq + base_url`: `build_llm(provider, config)` elige la fábrica del
registro y `apply_config` solo reconstruye el LLM al cambiar proveedor,
modelo o `base_url`, conservando conversación, STT y TTS. La UI de Ajustes
muestra selector Groq/OpenAI-compatible, modelo libre y `base_url` solo para
OpenAI-compatible, con aviso no bloqueante si falta `base_url` o la clave de
Groq. `OpenAICompatChatModel` replica auto-continuación, reintento sin
`reasoning_effort`, política D12 y errores del adaptador Groq; la cancelación
independiente del token vive en D19.

### D19. Robustez de red: cancelación por cierre, timeouts y contexto por tokens

- **Reintentos D12** (`adapters/llm/retry.py`): antes del primer token, 429
  con backoff 1/2/4 s (máx 3) y 5xx con 1/2 s (máx 2); `Retry-After` válido
  (segundos o fecha HTTP con `email.utils.parsedate_to_datetime`) sustituye
  al backoff. Pasado el primer token (o si se agotan los reintentos) el error
  se propaga con el formato que la UI ya muestra. El reintento por
  `reasoning_effort` sigue aparte y no consume la política 429/5xx.
- **Cancelación**: estrategia (a) sin hilo extra: `request_cancel()` marca el
  evento y cierra el stream activo (`close()`), de modo que un read bloqueado
  lanza una excepción que el adaptador interpreta como cancelación y termina
  limpio. El bucle también comprueba el evento entre chunks. El siguiente
  turno limpia el evento.
- **Timeouts**: `NIRVANA_LLM_TIMEOUT` (60 s por defecto) y
  `NIRVANA_LLM_CONNECT_TIMEOUT` (por defecto igual al de petición). Si
  coinciden se pasa un float al SDK; si difieren se pasa `httpx.Timeout`.
- **Contexto**: `Conversation` recorta desde los mensajes más antiguos hasta
  caber en `NIRVANA_LLM_CONTEXT_TOKENS` (6000 por defecto), manteniendo el
  tope de mensajes de la ventana y el orden cronológico. La estimación es
  `len(texto)//4 + 4` por mensaje, sin dependencias nuevas.

**Por qué:** evita turnos perdidos por 429/5xx transitorios, un cancel
bloqueado hasta el timeout y prompts que revientan modelos pequeños. La
política se concentra en `adapters/llm/retry.py` para no duplicarla entre
Groq y OpenAI-compatible.

---

## 7. Preguntas abiertas para las próximas decisiones

1. **Herramientas/MCP**: ¿KiCad primero o un agente genérico? Requiere
   diseño de permisos y confirmación humana.
2. **Modelos locales**: ¿Ollama/vLLM como OpenAI-compatible o adaptador
   propio? Recomendación: OpenAI-compatible.

---

## 8. Cómo actualizar este archivo

- Añade una entrada en **Decisiones** cuando cambies una regla de
  arquitectura, un proveedor o una política de voz.
- Actualiza **Deuda técnica** cuando cambie el código.
- No dupliques el README: aquí van el porqué y las consecuencias.
- Usa fechas y, si ayuda, el hash del commit.
- Si una decisión se revierte, no la borres: marca el reemplazo y explica
  por qué.

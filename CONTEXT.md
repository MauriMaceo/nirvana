# CONTEXT.md

Contexto vivo de **Nirvana** para tomar decisiones de diseño sin reconstruir
la historia desde cero.

> Este archivo no sustituye al `README.md`. Aquí van el estado, las
> decisiones, los porqués, la deuda técnica y las preguntas abiertas.
> Actualízalo cuando cambie una decisión o una suposición importante.

Última actualización: **2026-12-09**.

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
| Estado | `~/.local/state/nirvana/` (helper `default_state_dir()`, ver D9) |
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

## 2. Estado actual

### Lo que funciona

- **UI Qt 6** con chat, streaming, micrófono, ajustes, temas y bandeja.
- **Groq** con streaming y auto-continuación por límite de tokens.
- **Profundidad adaptativa** en el núcleo:
  - rápida: 160 tokens, sin continuaciones, contexto corto;
  - normal: 400 tokens;
  - detallada: límites configurados.
- **TTS Piper** persistente, por frases, con:
  - recorte de silencio inicial/final;
  - stream continuo;
  - hueco de 80 ms entre frases;
  - síntesis de la siguiente frase mientras suena la actual.
- **STT híbrido** Vosk + NeMo ES:
  - cierre base a 0.8 s y pausa de duda a 1.5 s;
  - acumulación de todos los segmentos de Vosk;
  - recorte que conserva pausas internas e incluye el último bloque corto;
  - NeMo cuando Vosk devuelve poco texto para el audio.
- **Wake word** por reconocimiento libre de Vosk, con segmentos cortos y
  variantes para el nombre del asistente.
- **Cierre a bandeja** en lugar de terminar la app.
- **Configuración TOML** atómica y `0600`.
- **106 tests** pasando en local y en CI, con UI probada en offscreen.
- **CI** en GitHub Actions: `pytest` con Python 3.13 y modo offscreen.

### Evidencia manual reciente

- Pausas simuladas de 0.3 s y 0.6 s no cortaron la segunda parte del
  enunciado.
- TTS real: 1.126 s de audio → 0.95 s tras recortar ~176 ms de silencio.
- Hueco entre frases: 80 ms.
- Último hito funcional de voz: commit `6b99173`.

### Lo que no está hecho

- Autocalibración de la pausa: lógica pura lista (`core/pause.py`); faltan
  persistencia e integración con el STT.
- Adaptador OpenAI-compatible, Anthropic o Gemini.
- Registro de proveedores y UI multi-proveedor.
- Reintentos/backoff ante 429/5xx.
- Presupuesto de contexto por tokens.
- Persistencia de conversaciones entre sesiones.
- Herramientas/MCP, agente y confirmación humana.
- Empaquetado Windows/Linux.
- Modelos locales (Ollama/vLLM) cableados.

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

TOML atómico, `0600`, claves en entorno o archivo. Sin backend ni base de
datos todavía.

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

**Por qué:** XDG. `default_data_dir()` existía pero era código muerto y apuntaba
a `user_data_dir`; ahora se documenta como base de datos inmutables y convive
con `default_state_dir()`.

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

Ventana de 32 muestras, por idioma:

```python
if len(muestras) < 4:
    return W

q = percentil(muestras, 80)
objetivo = clamp(q + 0.30, 1.20, 1.80)

if objetivo > W:
    W = min(objetivo, W + 0.20)   # subir rápido
elif objetivo < W - 0.05:
    W = max(objetivo, W - 0.10)   # bajar despacio
return round(W, 2)
```

- p80 prioriza no cortar.
- Banda muerta de 0.05 s para evitar oscilación.
- Sin muestras, se queda en 1.5 s.

### Persistencia (decidido)

- Ruta: `~/.local/state/nirvana/stt_pause.json`
- Esquema: `{version: 1, language: "es", W: 1.5, samples: [float, ...]}`
- Escritura atómica, `0600`, cada 5 turnos o al cerrar.
- Al cargar: si falta, corrupto o `version` desconocida → `W = 1.5`, `samples = []`.
- `NIRVANA_STT_PAUSA` queda como override manual (gana sobre el calibrado).
- Keyear por `AppConfig.assistant.language` (ver D10).

### Integración prevista

- `core/pause.py`: lógica pura `PauseCalibrator`.
- `adapters/stt/local.py`: sonda y registro de muestras; usa
  `calibrator.doubt_seconds()`.
- `bootstrap.py`: carga/guarda estado.

### Preguntas cerradas

- Sonda 0.25 s (suficiente para dos bloques de Vosk).
- Persistencia por idioma, no por perfil.
- Valor calibrado visible en Ajustes: sí, solo lectura.
- Señal de "corte probable": fase 2, no ahora.

---

## 5. Evaluación de APIs LLM

### Estado

| API / proveedor | Estado |
| :--- | :--- |
| Groq | ✅ Adaptador nativo |
| OpenAI Chat Completions | ⚠️ No oficial; podría intentarse con `provider="groq"` + `base_url`, pero es frágil |
| OpenAI Responses | ❌ Sin adaptador |
| Anthropic Messages | ❌ Sin adaptador |
| Google Gemini | ❌ Sin adaptador |
| OpenRouter, DeepSeek, Mistral, Together, Fireworks | ⚠️ OpenAI-compatible, sin cablear |
| Ollama, vLLM, LM Studio | ⚠️ OpenAI-compatible, sin cablear |
| Azure OpenAI | ❌ Fuera de alcance (requiere api-key + api-version + deployment) |

### Qué falta

1. Adaptador **OpenAI-compatible** (cubre la mayoría).
2. Registro de proveedores (`provider → fábrica`, modelos, `base_url`,
   variables de clave).
3. UI multi-proveedor y campo `base_url`.
4. Resolución de claves por proveedor.
5. Reintentos con backoff para 429/5xx, timeouts y cancelación.
6. Presupuesto de contexto por tokens, no solo por número de mensajes.
7. Adaptadores específicos de Anthropic y Gemini si se necesitan.

### Decisión recomendada

Construir **un** adaptador OpenAI-compatible antes que tres adaptadores
específicos. Después, añadir Anthropic/Gemini solo si hay demanda real.
Evitar LiteLLM como dependencia principal salvo que el mantenimiento de
adaptadores se vuelva caro: añade peso y menos control sobre streaming,
errores y parámetros.

### Deuda aceptada: hack groq + base_url

`bootstrap.py:27-34` reenvía `base_url` al SDK Groq. Funciona para endpoints
OpenAI-compatibles con `Authorization: Bearer` (OpenRouter, DeepSeek, Mistral,
Together, Fireworks, Ollama, vLLM, LM Studio). No funciona para Azure.
Sin UI (correcto). Retirar cuando exista `adapters/llm/openai_compat.py`.

---

## 6. Deuda técnica y riesgos

- **Contexto por mensajes**: un historial de 10 mensajes puede superar el
  contexto de un modelo pequeño. Falta estimación por tokens.
- **Sin reintentos**: un 429 corta el turno; la UI muestra el error.
- **Un solo proveedor**: no se puede probar OpenAI/Claude/Gemini desde
  Ajustes.
- **Autocalibración sin cablear**: `PauseCalibrator` ya existe, pero el STT
  sigue usando la pausa fija de 1.5 s.
- **TTS**: el hueco de 80 ms es global; no se adapta a puntuación ni a
  prosodia.
- **STT**: palabras de una sílaba y ruido de fondo siguen siendo difíciles.
- **Wake word**: consume CPU continua y puede tener falsos positivos.
- **Persistencia**: las conversaciones se pierden al cerrar.
- **Empaquetado**: no hay instalador ni AppImage/deb.
- **Seguridad**: claves en TOML local o entorno; no hay keyring.
- **CI parcial**: GitHub Actions solo ejecuta `pytest`; no corre `compileall` ni lint.
- **Hack groq+base_url** sin fecha de retirada (ver §5).
- **Cancelación depende de recibir token**: con red bloqueada dura hasta timeout=60 s.
- **`default_data_dir()`**: documentado, pero todavía no se invoca directamente;
  las rutas de datos se resuelven en `default_voices_dir()` y `default_catalog_path()`.

---

## 7. Preguntas abiertas para las próximas decisiones

1. **Herramientas/MCP**: ¿KiCad primero o un agente genérico? Requiere
   diseño de permisos y confirmación humana.
2. **Modelos locales**: ¿Ollama/vLLM como OpenAI-compatible o adaptador
   propio? Recomendación: OpenAI-compatible.
3. **Empaquetado**: ¿PyInstaller, AppImage, deb o los tres? Depende del
   usuario objetivo.

---

## 8. Cómo actualizar este archivo

- Añade una entrada en **Decisiones** cuando cambies una regla de
  arquitectura, un proveedor o una política de voz.
- Actualiza **Estado actual** y **Deuda técnica** cuando cambie el código.
- No dupliques el README: aquí van el porqué y las consecuencias.
- Usa fechas y, si ayuda, el hash del commit.
- Si una decisión se revierte, no la borres: marca el reemplazo y explica
  por qué.

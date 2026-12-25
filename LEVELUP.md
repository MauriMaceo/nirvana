# LEVELUP — Nirvana

Última actualización: 2026-12-25
Commit de referencia: 9584031

> Progreso del proyecto por fases. Las decisiones y su porqué viven en
> `CONTEXT.md`; la instalación y el uso, en `README.md`.
> Los porcentajes miden solo el trabajo de cada fase; el estado de otras
> fases no resta.

## Fase 0 — Estabilización

Estado: [##########] 100%

- Documentación viva versionada: CONTEXT.md y LEVELUP.md (hecha)
- CI en GitHub Actions: pytest offscreen con Python 3.13 (hecha)
- `default_state_dir()` con XDG, creación 0700 y tests (hecha)
- `bootstrap.py` crea el directorio de estado al arrancar (hecha)
- Instalación reproducible en `~/nirvana`, paquete editable y lanzadores
  multiplataforma (`scripts/nirvana`, `.desktop`, `.bat`) (hecha)

## Fase 1 — Pipeline de voz natural (autocalibración de la pausa)

Estado: [##########] 100%

- STT híbrido Vosk + NeMo con endpointing tolerante (hecha)
- TTS Piper continuo: recorte de silencios, hueco de 80 ms,
  síntesis adelantada y barge-in (hecha)
- `core/pause.py`: `PauseCalibrator` puro, ventana 32, p80,
  clamp [1.2, 1.8], 18 tests (hecha)
- `adapters/state/pause_store.py`: carga/guardado atómico de
  `stt_pause.json` (hecha)
- Integración en `adapters/stt/local.py`: sonda de 0.25 s,
  registro de muestras y uso de `doubt_seconds()` (hecha)
- Valor calibrado visible en Ajustes (solo lectura) (hecha)
- Tests con pausas simuladas de 0.9, 1.4 y 1.7 s (hecha, unitarios en
  `tests/test_stt_pause_integration.py`)

## Fase 2 — Proveedores a la carta (adaptador OpenAI-compatible)

Estado: [##########] 100%

- Mapa de claves `openai` ya presente en `resolve_api_key` (hecha)
- `adapters/llm/openai_compat.py` con `stream` y `complete` (hecha; SDK
  `openai>=1.50,<2`, streaming real, auto-continuación, reintento sin
  `reasoning_effort` y hook `request_cancel`)
- Registro `provider → fábrica` en `bootstrap.py` (hecha; `PROVIDER_FACTORIES`,
  `PROVIDERS = ("groq", "openai")` y `build_llm(provider, config)`)
- UI de Ajustes: proveedor, modelo y `base_url` (hecha; selector
  Groq/OpenAI-compatible, `base_url` visible solo para OpenAI-compatible,
  avisos no bloqueantes de `base_url` o clave)
- Resolución de claves por proveedor (hecha; `NIRVANA_OPENAI_API_KEY`,
  `OPENAI_API_KEY` y `NIRVANA_OPENAI_BASE_URL`/`OPENAI_BASE_URL` vía
  `resolve_base_url`)
- Tests con cliente HTTP falso, sin red (hecha; `tests/test_openai_compat.py`,
  `tests/test_providers.py` y `tests/test_settings_provider_ui.py`)
- Retirada del hack `groq + base_url` (hecha; `GroqChatModel` ya no acepta
  `base_url` y `apply_config` reconstruye solo el LLM al cambiar proveedor)

## Fase 3 — Robustez frente a la red

Estado: [##########] 100%

- Reintento previo al primer token ya sembrado en Groq para
  `reasoning_effort`; errores visibles en la UI (hecha)
- Política D12 completa en ambos adaptadores (`adapters/llm/retry.py`):
  429 con backoff 1/2/4 s (máx 3), 5xx con 1/2 s (máx 2) y `Retry-After`
  en segundos o fecha HTTP; solo antes del primer token (hecha;
  `tests/test_llm_retry.py`)
- Cancelación del stream sin depender de recibir tokens: `request_cancel()`
  cierra el stream activo y desbloquea el read (hecha; estrategia (a) en
  D19, `tests/test_llm_cancel.py`, <2 s con read bloqueado)
- Timeouts configurables con `NIRVANA_LLM_TIMEOUT` y
  `NIRVANA_LLM_CONNECT_TIMEOUT` (hecha; `tests/test_llm_timeouts.py`)
- Presupuesto de contexto por tokens con `NIRVANA_LLM_CONTEXT_TOKENS`
  (hecha; estimación `len//4 + 4`, `tests/test_conversation.py`)

## Fase 4 — Empaquetado multisistema (.exe + .deb)

Estado: [##########] 100%

T10 cerrada: `build.yml` y `test.yml` pasan en GitHub Actions (run
`51736433878`, commit `9584031`) con jobs de tests, Linux y Windows. La
validación automática cubre construcción, smoke offscreen `--no-voice`,
sonda de motores, instalación/desinstalación silenciosa en Windows e
instalación/arranque/retirada del `.deb` en Linux. No automatiza una prueba
interactiva con micrófono/altavoces reales en un escritorio Windows 10/11 o
Ubuntu; esa comprobación manual sigue recomendada antes de publicar.

- Lanzadores multiplataforma y entry point `nirvana` con package-data
  declarado (hecha)
- Rutas de config/state/data vía `platformdirs` y respaldos de TTS en
  Windows (hecha)
- Spike de viabilidad: PyInstaller onedir con PySide6, vosk, sherpa-onnx
  y piper-tts; inventario de hooks y binarios; tamaño estimado (informe)
  (hecha)
- Icono de Nirvana: SVG máster + small, PNG por tema, ICO Windows,
  integración Qt/bandeja/.desktop (hecha)
- Specs de PyInstaller por OS con hooks/exclusiones validadas y build
  local Linux con smokes (hecha)
- Resolutor de rutas de modelos y voces por plataforma, sin depender de
  `find_project_root()` en binario congelado (hecha: entorno → `data_dir` →
  repo solo en desarrollo; `default_state_dir` con `platformdirs`; catálogo
  empaquetado relativo a `__file__`; tests sin red)
- Licencia MIT y `THIRD_PARTY.md` (hecha; manifiesto como fuente canónica)
- Descarga de modelos en primer arranque con verificación de checksum:
  manifiesto `assets.toml`, descargador stdlib, diálogo Qt y «Comprobar
  modelos» en Ajustes (hecha; Vosk small-es y tres voces Piper requeridos,
  NeMo/sherpa opcional, tests de descarga y UI offscreen)
- STT en Windows: Vosk por defecto; NeMo/sherpa opcional descargable (hecha)
- Retirada de los modelos Parakeet sin uso del repositorio (hecha; carpetas
  en `models/` ignoradas por Git y eliminadas del árbol local)
- Instalador Windows: PyInstaller onedir + Inno Setup
  (hecha; compilación, smoke, sonda de motores e instalación/desinstalación
  silenciosa verificadas en CI)
- Paquete `.deb` para Linux con entrada de escritorio
  (hecha; build con debhelper completo, metadatos/contenido, instalación,
  arranque offscreen y retirada verificados en CI)
- CI en matriz Linux + Windows con artefactos por plataforma
  (hecha; `test.yml` y `build.yml` verdes, artefactos `.deb`, `.zip` y
  `Nirvana-Setup-*.exe` subidos)
- Cierre documental (T11): README con instalación desde `.deb`/`.exe`/onedir/
  código, primer arranque con diálogo de assets, limitaciones conocidas y
  variables de entorno; LEVELUP y CONTEXT alineados (hecha)

## Próximos pasos

1. ~~Spike de viabilidad de empaquetado (solo informe, 1–2 días).~~ (hecho)
2. ~~Resolutor de rutas de modelos/voces por plataforma.~~ (hecha)
3. ~~Cerrar Fase 1 con el valor calibrado visible en Ajustes.~~ (hecha)
4. ~~Fase 2: adaptador OpenAI-compatible, registro de proveedores y UI.~~ (hecha)
5. ~~Fase 3: reintentos pre-primer-token y cancelación independiente.~~ (hecha)
6. ~~T10 — CI en runners Linux/Windows y validación de artefactos.~~ (hecha;
   `build.yml` verde en Linux y Windows, con `.deb` instalado/ejecutado y
   retirado, instalador `.exe` instalado/desinstalado y artefactos subidos).
   Queda como comprobación manual recomendada la prueba interactiva con
   audio real en escritorio Ubuntu y Windows 10/11.

## Backlog

- Persistencia de conversaciones en SQLite.
- Adaptadores Anthropic y Gemini si hay demanda.
- Herramientas/MCP (KiCad) con confirmación humana.
- Modelos locales vía OpenAI-compatible (Ollama, vLLM).
- Wake word con menor CPU, menos falsos positivos y barge-in por voz.
- UI: pestañas de conversación, búsqueda, indicadores y atajos.
- Voz multiidioma, prosodia/SSML en Piper.
- Métricas de latencia por etapa (STT, LLM, TTS).
- Modo "solo texto" y exportación de conversación a Markdown.

## Riesgos abiertos

- Wake word acoplada a Vosk (D11): se pierde si cambia el motor STT.
- Validación manual de escritorio: CI ejecuta smokes offscreen `--no-voice`,
  instalación/desinstalación y sonda de motores, pero no prueba micrófono,
  altavoces, bandeja ni interacción real en Windows 10/11 o Ubuntu; se
  recomienda esa pasada antes de una publicación pública.
- CI parcial: `test.yml` ejecuta pytest y `build.yml` construye/instala en
  Linux y Windows; `compileall` y lint siguen fuera de CI (en Linux,
  `lintian` corre solo informativo).

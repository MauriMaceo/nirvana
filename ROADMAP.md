# ROADMAP.md

Prioridades de **Nirvana**. El estado y los porqués viven en
[`CONTEXT.md`](CONTEXT.md); este archivo responde a “qué hacemos ahora y en
qué orden”.

Última revisión: **2026-12-09**.

---

## North Star

Un asistente técnico conversacional que:

1. Se sienta natural al hablar y al escuchar.
2. Funcione con los proveedores de LLM más comunes sin cambiar el núcleo.
3. Mantenga la voz y la configuración en local por defecto.
4. Sea fácil de instalar, extender y depurar.

No objetivos por ahora: multiusuario, sincronización en la nube, app móvil.

---

## Ahora (0–2 semanas)

### 1. Autocalibración de la pausa de duda

**Problema:** la pausa de 1.5 s es fija y no se adapta al ritmo del usuario.
**Diseño:** ver `CONTEXT.md` §4 (sonda de 0.25 s + p80 + suavizado).

Criterios de aceptación:

- [x] `core/pause.py` con lógica pura y tests unitarios (18 tests).
- [ ] El adaptador STT usa `doubt_seconds()` y registra muestras.
- [ ] La sonda solo se activa en modo duda; no añade latencia a turnos
      normales.
- [ ] `W` se mantiene en `[1.2, 1.8]` y no oscila.
- [ ] Estado persistido en `~/.local/state/nirvana/stt_pause.json`.
- [ ] Tests con pausas simuladas de 0.9, 1.4 y 1.7 s.

**Estado:** lógica pura lista (`PauseCalibrator`, 18 tests). Siguiente:
persistencia (`state_store.py`), integración STT y valor en Ajustes.

**Riesgo:** añadir latencia en turnos que ya terminaban. Mitigación: sonda
corta, solo en modo duda, y medición antes/después.

### 2. Adaptador OpenAI-compatible

**Problema:** solo Groq está cableado; el resto de proveedores comunes no se
pueden elegir desde Ajustes.

Criterios de aceptación:

- [ ] `adapters/llm/openai_compat.py` con `stream` y `complete`.
- [ ] Registro de proveedores en `bootstrap.py` (`provider → fábrica`).
- [ ] Configuración de `base_url`, modelo y clave por proveedor.
- [ ] UI de Ajustes con proveedor, modelo y `base_url`.
- [ ] Resolución de claves (`NIRVANA_OPENAI_API_KEY`, `OPENROUTER_API_KEY`,
      etc.).
- [ ] Tests con cliente HTTP falso; sin red en CI.
- [ ] Documentar que cubre OpenAI, OpenRouter, DeepSeek, Mistral, Together,
      Ollama y vLLM.

**Riesgo:** diferencias de parámetros (`max_tokens` vs
`max_completion_tokens`, reasoning, streaming). Mitigación: opciones por
proveedor y reintento sin parámetros no soportados.

---

## Recién completado

### 0. Estabilización (Fase 0)

- [x] `CONTEXT.md` y `LEVELUP.md` versionados.
- [x] CI en GitHub Actions: `pytest` offscreen con Python 3.13.
- [x] `default_state_dir()` con XDG, creación `0700` y tests.
- [x] `bootstrap.py` crea el directorio de estado al arrancar.

### 3. Instalación reproducible y autónoma

Criterios de aceptación:

- [x] Repositorio en `~/nirvana`, la ruta de un clon nuevo.
- [x] Paquete `nirvana` instalado en modo editable desde esa raíz.
- [x] Sin restos de instalaciones anteriores en el `.venv`.
- [x] Lanzadores `scripts/nirvana`, `scripts/nirvana.desktop` y
      `scripts/nirvana.bat`.
- [x] Comando `nirvana` disponible en el entorno virtual.
- [x] Configuración en `~/.config/nirvana/config.toml`.
- [x] Documentación sin alias ni rutas heredadas.
- [x] Tests y `python -m nirvana` funcionando desde la raíz nueva.

---

## Después (1–2 meses)

### 4. Robustez del proveedor

- Reintentos solo antes del primer token (D12): 429 con backoff 1/2/4 s
  (máx 3); 5xx con backoff 1/2 s (máx 2).
- Después del primer token: cancelar con aviso, nunca reintentar.
- Respetar `Retry-After`.
- Timeouts configurables y cancelación limpia del stream, sin depender de
  recibir tokens.
- Errores amigables en la UI.

### 5. Presupuesto de contexto

- Estimar tokens por mensaje (aproximación o tokenizer del proveedor).
- Recortar contexto por tokens, no solo por número de mensajes.
- Evitar desbordes en modelos de contexto pequeño.
- Registrar uso de tokens si el proveedor lo devuelve.

### 6. Persistencia de conversaciones

- SQLite local.
- Historial por conversación, título y fecha.
- Migración de la ventana de contexto actual.
- Borrado y exportación.

### 7. Anthropic y Gemini (si hay demanda)

- Adaptador específico para Messages de Anthropic.
- Adaptador específico para `generateContent` de Gemini.
- No forzar el formato OpenAI.

---

## Más adelante (3–6 meses)

### 8. Herramientas y MCP

- Agente con herramientas y confirmación humana.
- Lectura/escritura de archivos con permisos.
- Integración con KiCad vía MCP.
- Trazabilidad de acciones.

### 9. Modelos locales

- Ollama/vLLM mediante el adaptador OpenAI-compatible.
- Detección de modelos disponibles.
- Modo sin conexión.

### 10. Wake word y conversación continua

- Reducir CPU del detector.
- Mejorar falsos positivos.
- Barge-in por voz, no solo por botón.
- Detección de fin de turno más robusta.

### 11. Empaquetado

- PyInstaller para Windows.
- AppImage y `.deb` para Linux.
- Iconos y entrada de escritorio.
- Actualizaciones y versión.

### 12. UI

- Pestañas de conversación con historial independiente.
- Búsqueda en historial.
- Indicadores de estado del proveedor y de calibración.
- Atajos de teclado configurables.

---

## Backlog

- Voz multiidioma con cambio automático.
- SSML/prosodia avanzada en Piper.
- Métricas de latencia por etapa (STT, LLM, TTS).
- Modo “solo texto” sin cargar audio.
- Exportar conversación a Markdown.
- Perfiles de personalidad.

---

## Cómo priorizar

Orden recomendado:

1. **Naturalidad de la voz** (autocalibración + tests).
2. **Acceso a proveedores** (OpenAI-compatible + robustez).
3. **Memoria** (SQLite + presupuesto de contexto).
4. **Capacidades** (herramientas/MCP).
5. **Distribución** (empaquetado).

Una tarea entra en “Ahora” solo si:

- Tiene un problema de usuario concreto.
- Se puede validar con tests o una prueba manual clara.
- No rompe la arquitectura hexagonal.
- Su coste cabe en dos semanas.

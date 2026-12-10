# LEVELUP.md — Posición en el roadmap

Última actualización: 2026-12-09
Commit de referencia: f63d54e

> Vista de posición. Para el porqué de cada decisión, ver `CONTEXT.md`.
> Este archivo cambia cuando avanza un hito o cambia la prioridad.

## Fase actual
**Fase 0 — Estabilización.** Antes de añadir features: CI, versionar docs,
helper de estado. La voz local ya es funcional; no tocar hasta cerrar Fase 0.

## Hecho
- [x] STT híbrido Vosk + NeMo (D3)
- [x] TTS Piper continuo, recorte + 80 ms (D5)
- [x] UI Qt 6: chat, streaming, bandeja (D1)
- [x] Config TOML atómica, 0600 (D7)
- [x] Profundidad adaptativa en núcleo (D2)
- [x] Suite de 85 tests verde localmente
- [x] Auditoría de ambigüedades sobre `f63d54e` (A1–A8 resueltas)
- [x] Decisiones D9–D12 tomadas

## En curso
- [ ] Fase 0: versionar docs + CI + helper de estado

## Siguiente (orden estricto, no paralelizar)

### Fase 0 — Estabilización (1 día)
1. Versionar `CONTEXT.md` y `LEVELUP.md`
2. CI: pytest offscreen, Python 3.13
3. `default_state_dir()` en `config.py` + tests
4. Cablear `bootstrap.py` para crear el directorio de estado al arrancar

### Fase 1 — Autocalibración (2–3 días)
5. `core/pause.py`: `PauseCalibrator` puro, ventana 32, p80, clamp [1.2, 1.8]
6. `state_store.py`: load/save atómico de `stt_pause.json`
7. Integrar en `adapters/stt/local.py`: sonda 0.25 s, muestreo, `doubt_seconds()`
8. Mostrar valor calibrado en Ajustes (solo lectura)

### Fase 2 — Multi-proveedor (3–5 días)
9. `adapters/llm/openai_compat.py`: Bearer + `base_url`, streaming
10. Registro `provider → fábrica` en `bootstrap.py`
11. UI: selector + campo `base_url`
12. Retirar hack `groq+base_url` (TODO de §5)

### Fase 3 — Robustez (2 días)
13. Reintentos pre-primer-token con clasificación 429/5xx (D12)
14. Cancelación independiente de recepción de tokens

## Bloqueado por
Nada. Fase 0 puede empezar ya.

## Fuera de alcance (este ciclo)
- Azure OpenAI (D5, §5)
- Multiusuario real (D10)
- Herramientas / MCP
- Empaquetado Windows/Linux
- SQLite / persistencia conversacional
- Modelos locales cableados (solo vía OpenAI-compat futuro)

## Riesgos abiertos
- Wake word: Vosk-only, acoplada (D11). Si se cambia STT, se pierde en silencio.
- Cancelación con red bloqueada: hasta 60 s de espera (deuda §6).
- Sin CI hasta Fase 0. Cualquier PR antes es a ciegas.

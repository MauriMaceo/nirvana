# LEVELUP.md — Posición en el roadmap

Última actualización: 2026-12-09
Commit de referencia: 2199ed7

> Vista de posición. Para el porqué de cada decisión, ver `CONTEXT.md`.
> Este archivo cambia cuando avanza un hito o cambia la prioridad.

## Fase actual
**Fase 1 — Autocalibración (2–3 días).** Fase 0 cerrada: CI, docs versionados,
helper de estado y cableado en `bootstrap.py`. Ahora toca que `W` se adapte al
ritmo real del usuario; la lógica pura se prueba antes de tocar el adaptador STT.

## Hecho
- [x] STT híbrido Vosk + NeMo (D3)
- [x] TTS Piper continuo, recorte + 80 ms (D5)
- [x] UI Qt 6: chat, streaming, bandeja (D1)
- [x] Config TOML atómica, 0600 (D7)
- [x] Profundidad adaptativa en núcleo (D2)
- [x] Suite de 106 tests verde localmente y en CI
- [x] Auditoría de ambigüedades sobre `f63d54e` (A1–A8 resueltas)
- [x] Decisiones D9–D12 tomadas
- [x] Fase 0 — Estabilización: docs versionados, CI, `default_state_dir()` y
      cableado en `bootstrap.py`
- [x] Fase 1.1 — `core/pause.py`: `PauseCalibrator` puro, ventana 32, p80,
      clamp [1.2, 1.8] (18 tests)

## En curso
- [ ] Fase 1.2: `state_store.py` con load/save atómico de `stt_pause.json`

## Siguiente (orden estricto, no paralelizar)

### Fase 1 — Autocalibración (2–3 días)
1. `state_store.py`: load/save atómico de `stt_pause.json`
2. Integrar en `adapters/stt/local.py`: sonda 0.25 s, muestreo, `doubt_seconds()`
3. Mostrar valor calibrado en Ajustes (solo lectura)

### Fase 2 — Multi-proveedor (3–5 días)
4. `adapters/llm/openai_compat.py`: Bearer + `base_url`, streaming
5. Registro `provider → fábrica` en `bootstrap.py`
6. UI: selector + campo `base_url`
7. Retirar hack `groq+base_url` (deuda de `CONTEXT.md` §5)

### Fase 3 — Robustez (2 días)
8. Reintentos pre-primer-token con clasificación 429/5xx (D12)
9. Cancelación independiente de recepción de tokens

## Bloqueado por
Nada. Fase 1 puede empezar ya: persistencia, esquema y estimador están decididos
en `CONTEXT.md` §4.

## Fuera de alcance (este ciclo)
- Azure OpenAI (§5)
- Multiusuario real (D10)
- Herramientas / MCP
- Empaquetado Windows/Linux
- SQLite / persistencia conversacional
- Modelos locales cableados (solo vía OpenAI-compat futuro)

## Riesgos abiertos
- Wake word: Vosk-only, acoplada (D11). Si se cambia STT, se pierde en silencio.
- Cancelación con red bloqueada: hasta 60 s de espera (deuda §6).
- CI parcial: solo ejecuta `pytest`; no corre `compileall` ni lint.

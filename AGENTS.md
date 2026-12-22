# AGENTS.md

Instrucciones para agentes de IA y contribuidores que trabajen en **Nirvana**.

> Antes de tocar código, lee [`CONTEXT.md`](CONTEXT.md) y
> [`LEVELUP.md`](LEVELUP.md). `CONTEXT.md` explica por qué el proyecto está
> como está; `LEVELUP.md` dice en qué fase estamos y qué toca ahora.

---

## 1. Identidad del proyecto

| Elemento | Valor |
| :--- | :--- |
| Proyecto | **Nirvana** |
| Carpeta raíz | `~/nirvana` (la que crea un clon nuevo) |
| Paquete Python | `nirvana` |
| Distribución | `nirvana` |
| Comando | `nirvana` |
| `APP_ID` | `nirvana` |
| Asistente por defecto | **Nirvana** (configurable en Ajustes) |
| Configuración | `~/.config/nirvana/config.toml` |
| Variables de entorno | `NIRVANA_*` |

No cambies el nombre del proyecto, del paquete ni de la carpeta raíz sin una
decisión explícita registrada en `CONTEXT.md`. Si se cambia, actualiza
`pyproject.toml`, `scripts/`, lanzadores, documentación y las rutas de
configuración.

El nombre del asistente es configurable en Ajustes. Por defecto coincide con
el del proyecto, pero no debe usarse como identificador de paquete, ruta o
comando.

---

## 2. Arquitectura obligatoria

El proyecto usa **puertos y adaptadores** (hexagonal). El núcleo es la parte
estable; los detalles tecnológicos viven en `adapters`.

```text
src/nirvana/
├── core/        # dominio + casos de uso; sin UI, red, audio ni SDKs
├── adapters/    # Groq, Piper, Vosk/NeMo, TOML, Qt
├── bootstrap.py # composition root
└── config.py    # rutas y configuración
```

Reglas:

1. **`core/` no importa** PySide6, Groq, Piper, Vosk, sherpa-onnx, requests
   ni ningún SDK de proveedor.
2. Un proveedor nuevo implementa el puerto `ChatModel` en
   `adapters/llm/`. No metas lógica de proveedor en `Conversation` ni en
   `Assistant`.
3. Un motor de voz nuevo implementa `TextToSpeech` o `SpeechToText`.
4. La profundidad adaptativa, el troceado de frases, el prompt y las
   políticas de contexto son lógica de núcleo.
5. Los adaptadores traducen entre su tecnología y los modelos de
   `core/models.py` (`Message`, `GenerationOptions`, `Voice`, etc.).
6. La UI solo habla con `Assistant`; no accede directamente a adaptadores.

Antes de añadir una dependencia, pregunta: ¿puede vivir en un adaptador y
mantener el núcleo limpio? Si la respuesta es sí, va en un adaptador.

---

## 3. Comandos de trabajo

Desde `~/nirvana`:

```bash
# Tests completos (Qt sin pantalla)
QT_QPA_PLATFORM=offscreen PYTHONPATH=src .venv/bin/python -m pytest -q

# Comprobación de sintaxis
PYTHONPATH=src .venv/bin/python -m compileall -q src tests

# Comprobar espacios/errores de diff
git diff --check

# Arrancar la app desde el repositorio
PYTHONPATH=src .venv/bin/python -m nirvana

# Instalar en modo editable (si cambias paquete/entry points)
.venv/bin/python -m pip install -e . --no-deps
```

No uses `pip` sin `-m` dentro del venv: los shebangs pueden apuntar a rutas
antiguas después de mover el repositorio.

Si mueves la raíz del repositorio, reinstala en modo editable y vuelve a
crear los lanzadores. El `.pth` de una instalación editable contiene la ruta
absoluta anterior.

---

## 4. Estilo de código

- Python **3.11+**.
- `from __future__ import annotations` en módulos nuevos.
- Tipos explícitos en APIs públicas; `dataclass` para modelos.
- **Comentarios**: formato exacto `#//COMENTARIO//` en Python y TOML. No
  uses `# COMENTARIO`, ni `#//COMENTARIO//#`, ni `//` suelto. Los archivos
  JSON no llevan comentarios. Los docstrings de cabecera de módulo se
  mantienen como están (español, una o dos frases de responsabilidad) y no
  se convierten al formato de comentario.
- Nombres de clases y funciones en inglés cuando sean de dominio
  (`Conversation`, `ChatModel`); los textos de UI, docstrings y mensajes van
  en español.
- Mantén el estilo del archivo que edites: no reformatees archivos completos
  si el cambio es local. Los comentarios preexistentes de un archivo se
  convierten a `#//COMENTARIO//` solo si ya estás editando ese archivo.
- Prefiere funciones pequeñas y módulos con una responsabilidad. Antes de
  crear un módulo nuevo, comprueba que reduce el acoplamiento y no solo
  añade ceremonia.
- No añadas comentarios que repitan el código; documenta decisiones.
- Evita `print`; usa los mecanismos de log existentes o la UI.

---

## 5. Tests

- Cada cambio de comportamiento debe llevar test.
- Usa adaptadores falsos (`FakeTTS`, modelos fake, `monkeypatch`) y no
  llames a APIs reales en tests.
- La UI se prueba con `QT_QPA_PLATFORM=offscreen`.
- Para STT/TTS, simula audio con `numpy`; no dependas de micrófono ni
  altavoces.
- Los tests deben ser deterministas: nada de sleeps largos ni red.
- Si tocas rutas, nombres o entry points, comprueba también los imports y
  los lanzadores.

Comando de referencia:

```bash
QT_QPA_PLATFORM=offscreen PYTHONPATH=src .venv/bin/python -m pytest -q
```

---

## 6. Configuración y secretos

- Prefijo canónico y único: `NIRVANA_*`.
- No escribas claves API en el repositorio, tests, logs ni mensajes.
- `config.toml` se escribe con modo `0600`; no cambies esa garantía.
- La resolución de claves está en `src/nirvana/config.py`
  (`resolve_api_key`). Si añades un proveedor, amplía el mapa de variables.
- No reintroduzcas alias de nombres ni rutas anteriores: el proyecto se
  instala limpio como `nirvana`.

---

## 7. Documentación

Cada documento tiene un único propósito y ningún `.md` repite información
que ya vive en otro. Si necesitas referirla, deja una referencia de una
línea, no una copia.

- **`README.md`**: qué es, cómo se instala y cómo se usa. Fuente canónica de
  requisitos, variables de entorno, voces y modelos.
- **`CONTEXT.md`**: registro técnico: decisiones (D1, D2, …), arquitectura,
  deuda técnica y preguntas abiertas.
- **`LEVELUP.md`**: progreso: fases con porcentaje, hitos, próximos pasos y
  backlog. Los porcentajes miden solo el trabajo de cada fase; el estado
  de otras fases no resta.
- **`AGENTS.md`**: este archivo. Reglas de proceso y de trabajo.

Si cambias comportamiento, actualiza como mínimo `README.md` y
`CONTEXT.md`. Si avanza o se replanifica un hito, actualiza `LEVELUP.md`.
(`ROADMAP.md` se retiró: su contenido vive en `CONTEXT.md` y `LEVELUP.md`.)

---

## 8. Proveedores de LLM

Estado actual: solo **Groq** está cableado (`adapters/llm/groq.py`).

Si añades un proveedor:

1. Implementa `ChatModel` (`stream` y `complete`).
2. Respeta `GenerationOptions` (`max_tokens`, `max_continuations`).
3. Añade la fábrica en `bootstrap.py` y el proveedor a `PROVIDERS`.
4. Amplía la UI de Ajustes (proveedor, modelo, `base_url`, clave).
5. Amplía `resolve_api_key` con la variable correcta.
6. Añade tests con un cliente falso; no uses red.
7. Documenta límites, formato de streaming y parámetros especiales.

Para el siguiente paso, el objetivo es un **adaptador OpenAI-compatible**
que cubra OpenAI, OpenRouter, DeepSeek, Mistral, Together, Ollama y vLLM.
Anthropic y Gemini necesitan adaptadores propios; no fuerces su formato al
de OpenAI.

---

## 9. Voz

- **STT**: mantén el comportamiento híbrido Vosk + NeMo y la captura
  multiplataforma. En Windows, Vosk es el motor por defecto y NeMo/sherpa
  queda opcional descargable (D14 en `CONTEXT.md`; objetivo D14, pendiente
  T3: hoy el código usa `híbrido` en todas las plataformas). Los cambios de
  endpointing deben ir con tests que simulen pausas.
- **TTS**: mantén el streaming, el recorte de silencios y el hueco corto
  entre frases. No bloquees la UI.
- **Barge-in**: `stop()` debe abortar el audio en curso sin dejar hilos
  colgados.
- **Autocalibración de pausa**: está diseñada en `CONTEXT.md`, no
  implementada del todo. Si la implementas, hazlo en `core/` (lógica pura) y
  deja que el adaptador STT solo aporte medidas y tiempos.

---

## 10. Definición de terminado

Un cambio está terminado cuando:

- [ ] Los tests pasan (`pytest -q`).
- [ ] `compileall` no falla.
- [ ] `git diff --check` está limpio.
- [ ] No hay imports del núcleo a adaptadores/SDKs.
- [ ] La UI sigue funcionando en modo offscreen.
- [ ] `README.md` y `CONTEXT.md` reflejan el cambio.
- [ ] Si avanza o se replanifica un hito, `LEVELUP.md` está actualizado.
- [ ] No se han añadido secretos ni rutas absolutas innecesarias.
- [ ] El mensaje de commit explica el qué y el porqué.

---

## 11. Prioridades actuales

El orden vigente vive en la sección **Próximos pasos** de `LEVELUP.md`:
spike de viabilidad de empaquetado, resolutor de rutas por plataforma,
cierre de la Fase 1 (autocalibración), Fase 2 (multi-proveedor), Fase 3
(robustez) y Fase 4 (empaquetado multisistema).

Una tarea entra en ese orden solo si:

- Tiene un problema de usuario concreto.
- Se puede validar con tests o una prueba manual clara.
- No rompe la arquitectura hexagonal.
- Su coste cabe en dos semanas.

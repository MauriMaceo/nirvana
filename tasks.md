# tasks.md — Fase 4: Empaquetado multisistema (.exe + .deb)

> Derivado de `design.md` (aprobado). Cada tarea cita sus archivos, su
> criterio de aceptación y su dependencia. Orden estricto cuando hay
> dependencia; las marcadas "paralelizable" pueden intercalarse. Las
> unidades de código nuevas respetan `#//COMENTARIO//` en Python y TOML,
> sin comentarios en JSON, con docstrings de cabecera intactos.

## Asumpciones fijadas (respuestas por defecto a design.md §7)

1. Presupuesto de tamaño: aplica al **instalador final comprimido**
   (`.exe` tras compresión de Inno / zip del onedir), umbral **≤ 180 MB**;
   no al onedir descomprimido. El spike (T1) cerró la pregunta: el
   comprimido de la app ya mide 178 MB sin el modelo, y Vosk small-es
   añade 38 MB, así que **Vosk se descarga por manifiesto** y no viaja en
   el instalador.
2. Objetivo del `.deb`: **Ubuntu 24.04 LTS amd64**. El smoke automatizado se
   valida ahí; 22.04 queda fuera de esta fase.
3. Distribución: **artefactos de workflow** por plataforma; sin release
   borrador ni tag en esta fase.
4. Smoke automatizado Windows: **onedir `--no-voice` + offscreen**; la
   instalación/desinstalación del `.exe` es checklist manual documentada.

---

## T1 — Spike de viabilidad de empaquetado (solo informe)

Depende de: nada. Bloquea T5 (specs definitivos).

Qué hacer:

1. Venv limpio (Windows 10/11 y Ubuntu LTS) con `requirements.txt` +
   `pyinstaller`.
2. Congelar por dependencia aislada (PySide6, vosk, sherpa-onnx,
   piper-tts, sounddevice, NumPy): una import y una llamada inocua.
3. Congelar la app real en `--no-voice` (valida PySide6 + Groq + TOML).
4. Congelar con voz: `_ensure_loaded()` de Vosk y `PiperTTS.preload()` con
   modelo y voz presentes en disco; sherpa como carga opcional.
5. Medir: hooks por dependencia, tamaño onedir/comprimido con desglose,
   arranque en frío (mediana de 3), RSS, errores de DLL/`.so`, posibles
   exclusiones.

Archivos: ninguno mantenido (notas de scratch fuera del repo o sin trackear).
Entregables: entrada nueva en `CONTEXT.md` §6 con los hallazgos y riesgos,
y sección de resultados "2.1 Resultados del spike" dentro de `design.md`.
No se crea ningún `.md` adicional.

Aceptación:

- Tabla por dependencia (partes nativas, hook aplicado, tamaño, resultado).
- Tabla por plataforma (onedir MB, comprimido MB, arranque s, notas).
- Decisión escrita sobre: Vosk dentro vs. descarga; sherpa dentro vs.
  excluido del exe; duplicación de `onnxruntime`.
- Si algo no congela: bloqueo documentado con alternativas, sin forzar el
  diseño.

Estimación: 1–2 días. Sin cambios de código del producto.

## T2 — Licencia MIT y THIRD_PARTY.md

Depende de: nada. Paralelizable con T1. **Ejecutada junto a T9** en la
sesión del 2026-12-21: `LICENSE` MIT, `THIRD_PARTY.md` con dependencias y
modelos, README §14 actualizado, y `debian/copyright` en DEP-5 apoyándose en
ambos.

Qué hacer:

1. `LICENSE` con texto MIT ("Nirvana contributors", año en curso).
2. `THIRD_PARTY.md` con tabla: dependencia, versión usada, licencia,
   fuente (PySide6, groq, piper-tts, sherpa-onnx, vosk, sounddevice,
   numpy, platformdirs, tomli-w, python-dotenv). Columnas de modelos
   (Vosk Apache-2, NeMo CC-BY-4, voces Piper CC-BY-4) reservadas para
   rellenar desde el manifiesto en T11.
3. README §14 actualizado (deja de decir "pendiente").
4. `packaging/debian/copyright` se redacta en T9 apoyándose en estos dos
   archivos.

Aceptación: MIT aplicado y referenciado; tabla de dependencias completa;
README coherente; sin duplicación de metadatos (el manifiesto de T7 es la
fuente canónica y THIRD_PARTY es la vista legible).

Estimación: 0.5 día.

## T3 — Resolutor de rutas de assets por plataforma

Depende de: nada (puede empezar en paralelo con T1/T2). Es la única tarea
que toca código de las Fases 1–3, y solo el mínimo descrito.

Qué hacer (archivos: `src/nirvana/config.py`, `src/nirvana/bootstrap.py`,
`tests/test_config.py` o `tests/test_asset_paths.py`):

1. `is_frozen_build()` (PyInstaller marca `sys.frozen`).
2. `default_models_dir()` = `default_data_dir()/models`.
3. `resolve_vosk_model()`, `resolve_nemo_model()`, `resolve_voice_file()`
   con orden: entorno (`NIRVANA_VOSK_MODEL`, `NIRVANA_STT_MODEL`,
   `NIRVANA_VOICES_DIR`) → `data_dir` por plataforma → repo (`models/`,
   `voices/`) **solo si no hay build congelado**.
4. Reimplementar `stt_model_paths()` sobre esos resolvedores manteniendo su
   firma; reordenar `default_voices_dir()` y `default_catalog_path()` al
   mismo esquema; catálogo empaquetado resuelto relativo a `__file__`.
5. `load_environment()` cortocircuita en congelado; `find_project_root()`
   queda como uso interno de desarrollo, fuera de toda ruta de assets.
6. Backend STT por defecto según plataforma en el punto de cableado
   (`vosk` en win32, `hibrido` en Linux), respetando el override
   `NIRVANA_STT_BACKEND`.

Tests nuevos (deterministas, sin red):

- Desarrollo: sin overrides, resuelve al repo.
- Congelado simulado (`is_frozen_build` monkeypatcheado): nunca consulta el
  repo aunque exista; devuelve `data_dir`.
- Precedencia de entorno sobre `data_dir` y repo.
- Catálogo empaquetado resuelto relativo a `__file__` en ambos modos.
- `.env` no se lee en congelado.
- Backend por plataforma: `vosk` en win32, `hibrido` en Linux; el entorno
  prevalece.

Aceptación: suite completa verde (`pytest -q` offscreen), `compileall`
limpio, `git diff --check` limpio, sin imports nuevos del núcleo a
adaptadores/SDKs, `LocalSTT` sin cambios de firma ni de lógica.
Documentar la decisión de resolución en `CONTEXT.md` (amplía D9).

Estimación: 1 día.

## T4 — Retirada de Parakeet sin uso

Depende de: T3 (para tocar la lista de backends con los tests ya ampliados).

Qué hacer:

1. Eliminar del árbol de trabajo las carpetas de modelos Parakeet en
   `models/` (quedan en el historial de git).
2. Reducir los backends aceptados a `hibrido | vosk | es`; retirar el valor
   `parakeet` del adaptador STT y de `NIRVANA_STT_BACKEND` documentado en
   README.
3. Ajustar tests afectados.

Aceptación: sin referencias a Parakeet en código, tests, README ni CI; la
app arranca igual con los backends restantes; suite verde.

Estimación: 0.5 día.

## T5 — Specs de PyInstaller y scaffolding de packaging/

Depende de: T1 (decisiones del spike) y T3 (rutas congeladas).

Qué hacer:

1. `packaging/pyinstaller/entry.py` lanzador que invoque
   `nirvana.bootstrap.main()`.
2. `packaging/pyinstaller/nirvana_win.spec` y `nirvana_linux.spec`
   (onedir, `console=False`, nombre "Nirvana", icono desde
   `src/nirvana/data/icons/`, `datas` con el paquete `data/`,
   `collect_all` según spike, exclusiones de `tests/pytest/tkinter`,
   rutas relativas al repo, sin absolutas).
3. Script de build local por plataforma (`packaging/build_local.sh|.ps1`)
   que ejecute el spec y el smoke del onedir (`--no-voice`, offscreen).
4. Exclusiones y hooks dictados por el spike, ya cerrados en `design.md`
   §2.1: `collect_all("vosk")` obligatorio en ambos specs (sin él falta
   `libvosk.so`); excluir la copia raíz de `libonnxruntime.so` (se
   conserva `sherpa_onnx/lib`, la necesaria en runtime) y `uvloop`; el
   motor sherpa-onnx permanece incluido en ambas plataformas y lo
   descargable es el modelo NeMo, no el motor.
5. Validar en un runner Windows real: arranque del onedir `--no-voice`
   offscreen y carga de las DLL de sherpa-onnx win64 (su wheel pesa solo
   2,7 MB y el spike no pudo ejecutar Windows).

Guía multi-proveedor para los specs (se aplica también a futuros SDK):

- El spec es agnóstico al proveedor: `groq` aparece solo como
  `hidden-import` porque es el único adaptador existente. Añadir OpenAI
  es añadir `"openai"` a `hiddenimports` (o `collect_all("openai")` si su
  SDK arrastra binarios/datos) y reconstruir el instalador; el registro de
  `bootstrap.py` no cambia de forma y `core/` no se toca.
- Nada de httpx, pydantic, anyio ni certifi se excluye del bundle: ya
  entran por el SDK actual y un proveedor nuevo los reutiliza. `uvloop`
  sigue excluido y se re-evaluará solo si un SDK lo exige.
- Un binario ya instalado no puede instalar SDKs después: proveedor nuevo
  implica rebuild del instalador (D17 en `CONTEXT.md`).
- Verificación de pureza ejecutada en T5: sin imports de SDK/UI/audio en
  `src/nirvana/core/` (la única coincidencia es la etiqueta
  `engine: str = "piper"` de `Voice`, un dato del catálogo, no un import).

Aceptación: onedir arrancable en cada plataforma desde un venv limpio; smoke
`--no-voice` offscreen pasa dentro del bundle; tamaño dentro del presupuesto
de la asunción 1; sin rutas absolutas en specs ni scripts.

Estimación: 1–2 días.

## T6 — Instalador Windows (Inno Setup)

Depende de: T5.

Qué hacer (`packaging/inno/nirvana.iss`):

1. `AppId` fijo, versión inyectada desde `pyproject.toml` (parámetro `/D`
   o plantilla generada).
2. Archivos recursivos desde `dist/windows/Nirvana/`; accesos directos en
   menú Inicio (escritorio opcional).
3. Componentes: "Aplicación" (siempre) y "Descargar modelos al primer
   arranque" (marcado por defecto; no instala modelos).
4. Desinstalación: quita archivos del programa; preserva
   `%APPDATA%\nirvana` y datos descargados, con nota visible.
5. Checklist manual versionada (instalar → arrancar en frío → desinstalar
   → verificar limpieza de `%ProgramFiles%\Nirvana` y persistencia de
   `%APPDATA%`), guardada como sección de `design.md` o dentro del propio
   `.iss` como comentario de procedimiento; sin `.md` nuevos.

Aceptación: `.exe` resultante instala, arranca y desinstala limpio en
Windows 10/11 según checklist; sin NeMo/Parakeet dentro; sin firma (fuera
de alcance).

Estimación: 1 día (+ verificación manual).

## T7 — Manifiesto de assets y descargador

Depende de: T3. Paralelizable con T5/T6 una vez cerrado el resolutor.

Qué hacer:

1. `src/nirvana/data/assets.toml` con los assets de design §5.1 (Vosk
   small-es, NeMo ES int8 opcional, tres voces Piper `.onnx` + `.onnx.json`
   por voz), campos `id/kind/engine/url/archive/sha256/size_bytes/dest/
   license/required_on/optional`. Los `sha256` reales se calculan al
   implementar descargando una vez cada archivo y registrando la suma; no
   se inventan valores.
2. `packaging/assets/` conserva una copia de solo lectura del manifiesto
   para el empaquetado, o el build lo lee de `src/nirvana/data/` (elegir la
   opción más simple y documentarla; sin duplicar contenido).
3. `adapters/assets/downloader.py`: cálculo puro de faltantes según
   manifiesto y plataforma, descarga a `*.part`, verificación `sha256` en
   streaming, descompresión con `zipfile`/`tarfile`, renombrado atómico,
   un reintento por asset, permisos `0700/0600` coherentes con D7/D9.
4. Registro de metadatos sin secretos.

Tests (sin red): manifiesto parseado y validado; selección de faltantes con
`data_dir` simulado; verificación de checksum correcto/incorrecto;
descompresión zip/tar.bz2 generados en `tmp_path`; descarga con fetch falso
(monkeypatch) que falla y reintenta una vez; resolución de destinos bajo
`data_dir`.

Aceptación: suite verde con los tests nuevos; ninguna llamada de red en
tests; el descargador solo vive en `adapters/`.

Estimación: 1–2 días.

## T8 — UI mínima de descarga

Depende de: T7.

Qué hacer (`src/nirvana/adapters/ui/qt/`):

1. Diálogo de primer arranque cuando falten assets requeridos: lista con
   nombre, tamaño total y licencia por asset; botones "Descargar ahora" /
   "Más tarde"; progreso por asset y error con reintentar/continuar.
2. Acción en Ajustes: "Comprobar modelos" para reintentar la descarga.
3. Si se pospone: arranque normal, STT deshabilitado con aviso visible y
   TTS cayendo a la voz del sistema (comportamiento ya existente).

Tests: humo offscreen del diálogo y del estado "STT sin modelos"; sin red
(fetch falso).

Aceptación: UI no bloquea el hilo principal durante la descarga; suite
verde incluidos los tests de UI offscreen.

Estimación: 1 día.

## T9 — Paquete .deb

Depende de: T5 (onedir Linux), T2 (licencia/copyright).

Qué hacer (`packaging/debian/`): `control` (versión desde `pyproject.toml`
+ revisión de empaquetado, `Architecture: amd64`, Depends mínimas del
sistema), `rules` (build con spec Linux y montaje de `/opt/nirvana`,
`/usr/bin/nirvana`, `/usr/share/applications/nirvana.desktop` e icono
hicolor), `copyright` (MIT + referencia a `THIRD_PARTY.md`), `postinst`
(`update-desktop-database` si existe), `prerm`/`postrm` (respetan datos del
usuario; purge solo elimina assets descargados).

Aceptación: en Ubuntu 24.04 LTS amd64: `dpkg -i` → arranque en frío
(`--no-voice`, offscreen, modelos resueltos vía `data_dir`) → `dpkg -r`
limpio; no quedan archivos fuera de `/opt/nirvana`, `/usr/bin` y las rutas
de escritorio/icono.

Estimación: 1 día.

## T10 — CI en matriz con artefactos

Estado de esta sesión (2026-12-21): workflow entregado íntegro
(`.github/workflows/build.yml`, tres jobs), `-RequireInno`/`-RequireDeb`
implementados, y sonda mínima `engine_probe` añadida para las DLLs de
sherpa/vosk/piper en Windows. Pendiente de runner real:

- Ejecución verde de `build-linux` y `build-windows` (push a main, PR o tag
  `v*`) y descarga de artefactos `nirvana-linux` / `nirvana-windows`.
- Captura del campo `Depends` expandido por `${shlibs:Depends}` en la ruta
  completa con dh (el fallback local solo fija libc6/libstdc++6/libgcc-s1).
- Sonda mínima `engine_probe` compilada con `packaging/engine_probe.spec`
  (agnóstico de OS) dentro del job de Windows, para validar la carga de las
  DLLs de sherpa/vosk/piper con rutas de modelo inexistentes.
- Smoke real del `.deb` en ubuntu-latest (`dpkg -i`, arranque offscreen,
  `dpkg -r`, restos) e icono 256px comprobado tras instalar.
- Compilación ISCC del `nirvana.iss` en runner y checklist manual completo
  de `packaging/win/README.md` (incluido tamaño del instalador ≤ 180 MB;
  el workflow ya emite warning si se supera).
- Verificación visual real del icono del `.exe`: es el punto 2 del
  checklist manual de `packaging/win/README.md`. El chequeo automático del
  workflow es débil por diseño (`ExtractAssociatedIcon` también devuelve
  el icono genérico cuando el exe no trae uno propio); no sirve como
  prueba de identidad del icono.
- Sustituir el maintainer placeholder por el correo real antes de publicar
  (ver `debian/README.md`) y revisar los avisos informativos de lintian.

Depende de: T5, T6, T9.

Qué hacer (`.github/workflows/build.yml`, ampliando el `test.yml` actual):

1. Job `test` como hoy en ubuntu; réplica en windows-latest (pytest
   offscreen) para detectar regresiones de plataforma.
2. Job `build` matriz ubuntu/windows: instalar dependencias, PyInstaller
   con el spec del SO, smoke del onedir (`--no-voice`, offscreen), subir
   artefacto `nirvana-dist-<os>`.
3. Job `installer-windows` (needs build): Inno vía Chocolatey, compilar
   `.iss`, subir `Nirvana-Setup-<versión>.exe`.
4. Job `package-deb` (needs build en ubuntu): montar árbol debian, construir
   `.deb`, smoke en contenedor Ubuntu 24.04 (`dpkg -i` → arranque offscreen
   → `dpkg -r`), subir `nirvana_<versión>_amd64.deb`.
5. Validaciones Windows pendientes del spike y de T5, a cubrir en los jobs
   de windows-latest: ejecución del spec `packaging/win/nirvana.spec` vía
   `packaging/build_windows.ps1`; smoke del onedir `--no-voice` con
   `QT_QPA_PLATFORM=offscreen`; carga real de las DLL de sherpa-onnx
   win64; verificación de que el ejecutable lleva el icono
   (`packaging/icons/generated/nirvana.ico`) y de que el ICO expone los
   siete tamaños en el shell; confirmación de tamaños del onedir y del
   comprimido frente a la proyección de 180–210 MB del spike.
6. Compilación del instalador en Windows (T6 dejó `nirvana.iss` escrito y
   revisado estáticamente; PS1 ya invoca `ISCC.exe` con `/DAppVersion`
   leído de `pyproject.toml`, y `-RequireInno` fuerza exit 1 si falta
   ISCC): ejecutar el checklist completo de `packaging/win/README.md`
   (instalación interactiva, iconos 16–256, primer arranque, smoke
   offscreen, ausencia de `uvloop`, copia única de `onnxruntime`,
   desinstalación limpia con `%APPDATA%\nirvana` preservado,
   reinstalación y tamaño del instalador ≤ 180 MB).
7. Instalación real del `.deb` en Ubuntu 24.04 LTS amd64: construir con la
   ruta completa `dpkg-buildpackage -us -uc -b` (el fallback local sin
   debhelper de `packaging/build_deb.sh` solo sirve para verificar
   contenido; usar `-RequireDeb` en el job de CI para fallar si faltan
   herramientas), `dpkg -i`, arranque `--no-voice` offscreen con
   `QT_QPA_PLATFORM`, verificación del icono de Nirvana en el menú de
   aplicaciones y del lanzador `/usr/bin/nirvana`, `dpkg -r` y
   comprobación de que no quedan restos salvo la configuración del
   usuario (`~/.config/nirvana`, `~/.local/share/nirvana`,
   `~/.local/state/nirvana`).

Aceptación: build reproducible de `.exe` y `.deb` desde `main`; artefactos
por plataforma en cada ejecución; smoke automatizado del deb verde; smoke
Windows limitado a onedir offscreen (asunción 4).

Estimación: 1 día.

## T11 — Cierre documental de la fase

Depende de: todas. Se ejecuta también por hitos (no solo al final).

Qué hacer:

1. README: sección de instalación desde instalador `.exe` y `.deb`,
   comportamiento del primer arranque (descarga de modelos), y retiro de
   referencias ya cubiertas por la nueva política (ruta de modelos, guía de
   descarga manual mantenida solo como alternativa de desarrollo).
2. `CONTEXT.md`: registrar resultados del spike (ya en T1), la decisión del
   resolutor (en T3) y cualquier desviación del diseño; completar
   `THIRD_PARTY.md` con los metadatos de modelos provenientes del
   manifiesto de T7.
3. `LEVELUP.md`: al cerrar cada tarea, mover su subtarea a "(hecha)" y
   recalcular la barra de la Fase 4 (20% → hitos parciales → 100% al
   terminar T10). El archivo se modifica, nunca se recrea.

Aceptación de fin de fase (criterios globales de la Fase 4):

- Build reproducible de `.exe` y `.deb` desde `main`.
- CI en matriz Linux + Windows con artefactos por plataforma.
- Arranque en frío con modelos resueltos por plataforma, sin
  `find_project_root()` en camino congelado.
- Ninguna ruta primaria depende de `arecord`, `spd-say`, `paplay` ni del
  CLI `piper`.
- `.deb` instala, arranca y desinstala limpio en Ubuntu 24.04 LTS.
- `.exe` instala, arranca y desinstala limpio en Windows 10/11 (checklist
  manual de T6).
- Suite completa verde, `compileall` limpio, `git diff --check` limpio, sin
  imports nuevos del núcleo a adaptadores/SDKs, UI offscreen funcional,
  LEVELUP al 100% de la Fase 4.

Estimación: 0.5 día por hito.

---

## Orden recomendado

```text
T1 (spike) ─┬─> T5 (specs) ─┬─> T6 (Inno) ──┐
T2 (MIT) ───┤               └─> T9 (deb) ───┼─> T10 (CI) ─> T11 (cierre)
T3 (rutas) ─┴─> T4 (Parakeet)               │
T3 ─> T7 (manifiesto+descargador) ─> T8 (UI)─┘
```

- T2 y T3 pueden avanzar mientras corre T1.
- T7/T8 solo necesitan T3; no esperan al empaquetado.
- Ninguna tarea empieza sin comprobar que su dependencia sigue vigente.

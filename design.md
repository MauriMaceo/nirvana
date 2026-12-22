# design.md — Fase 4: Empaquetado multisistema (.exe + .deb)

> Flujo Design-First. Este documento especifica el diseño antes de derivar
> `tasks.md`. No se ha tocado código en esta sesión. Las decisiones de fondo
> (D13–D15) viven en `CONTEXT.md`; aquí vive el diseño operativo.

---

## 0. Alcance y mapa con LEVELUP

Dentro: spike de viabilidad (solo informe), resolutor de rutas por plataforma,
estrategia de build (PyInstaller onedir + Inno Setup + `debian/`), política de
descarga de modelos con checksum, licencia MIT + `THIRD_PARTY.md`, CI en matriz
Linux + Windows con artefactos.

Fuera: firma de código, MSI, tiendas, empaquetar NeMo/Parakeet dentro del
instalador, reordenar fases, tocar el código de las Fases 1–3 salvo el mínimo
que exija el resolutor de rutas.

Correspondencia con las subtareas de la Fase 4 en `LEVELUP.md`:

| Subtarea de LEVELUP | Sección de diseño |
| :--- | :--- |
| Resolutor de rutas por plataforma | §3 |
| Spike de viabilidad (informe) | §2 |
| Licencia MIT y THIRD_PARTY.md | §4.4 |
| Descarga de modelos con checksum | §5 |
| STT Windows: Vosk por defecto, NeMo descargable | §5.3 |
| Retirada de Parakeet sin uso | §4.5 |
| PyInstaller onedir + Inno Setup | §4.1, §4.2 |
| Paquete `.deb` | §4.3 |
| CI en matriz con artefactos | §4.6 |

`LEVELUP.md` solo se actualizará al cerrar hitos de esta fase; nunca se
recrea ni se borra.

---

## 1. Arquitectura de empaquetado por plataforma

```text
                       ┌──────────────────────────────────────────┐
                       │ src/nirvana  (mismo código, sin cambios  │
                       │               de lógica de voz/LLM)      │
                       └───────────────┬──────────────────────────┘
                                       │
                       ┌───────────────┴───────────────┐
                       │ packaging/                    │
                       │  pyinstaller/nirvana_win.spec  │
                       │  pyinstaller/nirvana_linux.spec│
                       │  inno/nirvana.iss              │
                       │  debian/{control,rules,        │
                       │          copyright,postinst}   │
                       └───────┬───────────────┬───────┘
                               │               │
               Windows (runner) │               │ Linux (runner)
                               │               │
              ┌────────────────▼───┐   ┌───────▼──────────────┐
              │ PyInstaller onedir │   │ PyInstaller onedir   │
              │ dist/windows/      │   │ dist/linux/          │
              └────────┬───────────┘   └───────┬──────────────┘
                       │                       │
              ┌────────▼───────────┐   ┌───────▼──────────────┐
              │ Inno Setup →       │   │ dpkg-deb →            │
              │ Nirvana-Setup.exe  │   │ nirvana_<ver>_amd64.. │
              └────────┬───────────┘   └───────┬──────────────┘
                       │                       │
                       └──────────┬────────────┘
                                  ▼
                     Primer arranque en la máquina destino
                                  │
              ┌───────────────────▼──────────────────────┐
              │ Resolutor de rutas (§3):                 │
              │  modelos/voces → data_dir por plataforma  │
              │  config → config_dir; estado → state_dir │
              │  sin find_project_root() si hay build    │
              │  congelado                               │
              └───────────────────┬──────────────────────┘
                                  ▼
              ┌───────────────────▼──────────────────────┐
              │ Descargador de assets (§5):              │
              │  manifiesto TOML + sha256 + descompresión │
              │  Python (zipfile/tarfile), sin 7z/unzip   │
              └───────────────────────────────────────────┘
```

Principios:

- El paquete congelado es **autónomo**: no requiere Python en destino ni
  `pip` en tiempo de instalación.
- El `.deb` distribuye el mismo onedir bajo `/opt/nirvana` con un envoltorio
  en `/usr/bin/nirvana`; no se reempaqueta el software como módulos Python
  del sistema.
- Ninguna ruta primaria depende de binarios Linux-only (`arecord`,
  `spd-say`, `paplay`, `piper` CLI): en destino congelado la captura es
  `sounddevice` y la reproducción es el stream `sounddevice` de Piper; los
  respaldos de CLI quedan como recuso de desarrollo en Linux.

---

## 2. Plan del spike de viabilidad (solo informe, 1–2 días)

**Objetivo:** demostrar que PyInstaller onedir congela la pila completa
(PySide6, vosk, sherpa-onnx, piper-tts, sounddevice, NumPy) y medir el coste
antes de comprometer el diseño de instaladores. No se implementa el build
definitivo; se producen notas, no código mantenido (los fragmentos que
sobrevivan se convierten en los specs de §4.1).

**Entorno:** una máquina/runner Windows 10/11 y una Ubuntu LTS, cada una con
venv limpio Python 3.11+ y `pip install -r requirements.txt pyinstaller`.

**Qué se prueba, en orden:**

1. Congelar una app mínima con cada dependencia por separado (una import y
   una llamada inocua), para aisilar qué rompe por librería.
2. Congelar `nirvana` real en modo `--no-voice` (valida PySide6 + Groq +
   NumPy + TOML).
3. Congelar con voz: arrancar, forzar `LocalSTT._ensure_loaded()` con el
   modelo Vosk ya presente en disco, y `PiperTTS.preload()` con una voz
   presente. NeMo/sherpa se prueba como carga opcional (según D14, en
   Windows no es camino por defecto).
4. Verificar `QT_QPA_PLATFORM=offscreen` dentro del bundle (smoke sin GUI
   real) y el arranque normal con GUI en la máquina de pruebas.

**Qué se mide por plataforma:**

- Tiempo de build y comandos exactos que funcionaron.
- Hooks necesarios por dependencia: `--collect-all`, `hiddenimports`,
  `binaries`/`datas` manuales, runtime hooks.
- Tamaño del onedir y del comprimido; desglose aproximado por dependencia
  (du por carpeta `dist/_internal`).
- Tiempo de arranque en frío (tres corridas, mediana) y pico de RSS.
- Errores de arranque (DLL faltante, plugin Qt ausente, `libvosk`,
  `onnxruntime` duplicado entre sherpa y piper, datos de espeak de Piper).
- Presencia de binarios inservibles que se puedan excluir (`--exclude-module`
  de tests, tkinter, etc.).

**Formato del informe:** tabla por dependencia (partes nativas del wheel,
hook aplicado, tamaño aportado, resultado) más una tabla por plataforma
(onedir MB, comprimido MB, arranque s, notas). El informe se registra como
una entrada nueva en `CONTEXT.md` §6 (deuda/riesgos) y una sección breve de
resultados dentro de este `design.md` (§2.1), sin crear archivos `.md`
adicionales.

**Salidas de decisión del spike:**

- Si Vosk small-es cabe dentro del instalador (umbral propuesto: el
  instalador no supera ~180 MB por añadirlo; si no, pasa a descarga).
- Si sherpa-onnx se congela limpio en Windows o queda marcado como
  "opcional, solo descarga" incluso a nivel de bundle (deseable: excluirlo
  del exe y descargar el wheel no es posible en destino congelado, así que
  la alternativa es incluirlo dormido o excluirlo; el spike decide).
- Si piper-tts arrastra `onnxruntime` duplicado y cuánto pesa.

## 2.1 Resultados del spike (T1, ejecutado)

Linux, Python 3.13, PyInstaller 6.22.3, pila real del repo. Windows sin
ejecutar (sin runner disponible en la sesión): estimado por wheels
`win_amd64` y pendiente de validación en T5/T10.

Congelados por dependencia (onedir, Linux):

| Dependencia | Hook necesario | Build (s) | Onedir (MB) | Runtime |
| :--- | :--- | ---: | ---: | :--- |
| PySide6 | ninguno | 16 | 173 | ok (QApplication offscreen) |
| vosk | **`collect-all vosk`** | 16 | 56 | ok solo con hook; sin él falla `open_dll(libvosk.so)` |
| sherpa-onnx | ninguno | 8 | 59 | ok (carga NeMo int8) |
| piper-tts | ninguno | 19 | 101 | ok (carga voz es_MX) |
| sounddevice | ninguno | 17 | 75 | ok (import + versión) |
| NumPy | ninguno | 16 | 71 | ok |

Congelados de pila:

| Objetivo | Hook extra | Build (s) | Onedir (MB) | Zip -9 (MB) | Runtime |
| :--- | :--- | ---: | ---: | ---: | :--- |
| Pila de voz (Vosk+NeMo+Piper, sin Qt) | `collect-all vosk` | 37 | 222 | 115 | Vosk, NeMo y voz Piper cargan |
| App real `--no-voice` (pila completa) | hidden-imports UI/piper/groq + `collect-all vosk` | 47 | 326 | **178** | UI viva en offscreen |

Métricas de la app congelada: arranque en frío ≈ **9–10 s** hasta reposo de
CPU (offscreen, NVMe), RSS máximo ≈ **106 MB**, sin errores en stderr.

Duplicados y exclusiones probadas en runtime:

- `libonnxruntime.so` aparece dos veces (`_internal/` y
  `sherpa_onnx/lib/`). Quitar la copia de `_internal/`: la pila de voz
  sigue cargando. Quitar la de `sherpa_onnx/lib/`: NeMo rompe. Se excluye
  la copia raíz y se conserva la de sherpa.
- `uvloop` (16 MB, arrastrado por el SDK de Groq): retirado del onedir, la
  app sigue viva (exit por timeout del bucle Qt, no por error).

Estimación Windows por wheels comprimidos: PySide6 essentials 78,1 MB +
addons 38,7 MB + shiboken 1,2 MB; piper-tts 33,2 MB; vosk 13,3 MB; numpy
12,0 MB; sounddevice 1,0 MB; sherpa-onnx **2,7 MB** (anormalmente pequeño:
validar la carga de sus DLL en runner Windows). Proyección del instalador
comprimido: **180–210 MB**, ya en el borde del umbral.

Decisiones del spike:

1. Umbral aplicado al **instalador comprimido final** (≤ 180 MB), no al
   onedir descomprimido.
2. **Vosk small-es (38 MB zip) se descarga por manifiesto**, no se incluye:
   con él el comprimido supera el umbral (~190–205 MB).
3. El **motor sherpa-onnx viaja en el bundle** en ambas plataformas; lo
   descargable es el modelo NeMo. Un binario congelado no puede instalar
   paquetes después, así que excluir el motor cerraría NeMo en destino.
4. Exclusiones para los specs: copia raíz de `libonnxruntime.so`
   (conservar `sherpa_onnx/lib`) y `uvloop`.
5. Hooks mínimos: `collect-all vosk`; el resto congela limpio en Linux.

Pendiente para T5/T10: ejecución real del onedir y de los smoke en runner
Windows, y verificación de las DLL de sherpa-onnx win64.

---

## 3. Resolutor de rutas de assets por plataforma

### 3.1 Problema

Hoy `stt_model_paths()` y `default_voices_dir()` usan `find_project_root()`
con `pyproject.toml`/`.git`. En un build congelado no existen y el fallback es
`Path.cwd()/models`, frágil. `find_project_root()` también alimenta la carga
de `.env`, irrelevante en destino.

### 3.2 API propuesta (en `config.py`, sin módulos nuevos)

`config.py` ya es el hogar de rutas; añadir un módulo solo para esto sería
ceremonia. API pública:

```python
def is_frozen_build() -> bool:
    #//True cuando corre dentro de un binario de PyInstaller//

def default_models_dir() -> Path:
    #//Directorio canónico de modelos: data_dir/"models"//

def resolve_vosk_model() -> Path:
    #//Ruta del modelo Vosk activo//

def resolve_nemo_model() -> Path:
    #//Ruta del modelo NeMo/sherpa activo//

def resolve_voice_file(voice: Voice) -> Path:
    #//Ruta del .onnx de una voz del catálogo//
```

Orden de resolución, idéntico para modelos y voces:

1. Override de entorno (`NIRVANA_VOSK_MODEL`, `NIRVANA_STT_MODEL`,
   `NIRVANA_VOICES_DIR`, ya existentes): gana siempre.
2. Directorio de datos por plataforma (`default_data_dir()/models`,
   `/voices`): destino canónico, también usado por el descargador de §5.
3. Fallback de desarrollo: `<raíz del repo>/models` y `/voices`, buscado a
   partir de la ubicación del paquete **solo si `not is_frozen_build()`**.

`stt_model_paths()` se reimplementa sobre `resolve_vosk_model()` y
`resolve_nemo_model()` manteniendo su firma (devuelve la tupla actual), de
modo que `LocalSTT` no cambia. `default_voices_dir()` y
`default_catalog_path()` se reordenan al mismo esquema; el catálogo
empaquetado (`src/nirvana/data/catalog.toml`) se sigue incluyendo como
package-data y se resuelve relativo a `__file__`, que PyInstaller conserva.

`find_project_root()` se degrada a uso interno de `load_environment()`
(carga de `.env` solo en desarrollo) y **se elimina de toda ruta de assets**.
`load_environment()` cortocircuita cuando `is_frozen_build()`.

Windows STT (D14): `LocalSTT` recibe el backend por defecto según
`sys.platform == "win32" → "vosk"` cuando no haya override explícito de
`NIRVANA_STT_BACKEND`; en Linux se mantiene `hibrido`. Es un ajuste de
configuración del composition root, no lógica nueva.

### 3.3 Casos y tests unitarios

Tests nuevos en `tests/test_config.py` (o `tests/test_asset_paths.py` si
crece), todos deterministas y sin red:

1. **Modo desarrollo**: con monkeypatch del directorio de datos, sin
   overrides de entorno, la resolución cae al repo (`models/`, `voices/`).
2. **Modo congelado**: simulando `sys.frozen = True` (monkeypatch de
   `is_frozen_build`), el fallback de repo nunca se consulta; se devuelve la
   ruta de `data_dir` aunque exista el repo al lado.
3. **Precedencia de entorno**: `NIRVANA_VOSK_MODEL` gana sobre `data_dir`
   y sobre el repo.
4. **Catálogo empaquetado**: se resuelve `src/nirvana/data/catalog.toml`
   relativo a `__file__` en ambos modos.
5. **`.env`**: no se lee en modo congelado.
6. **Backend STT por plataforma**: para `win32` el backend por defecto
   resuelto es `vosk`; para Linux, `hibrido`; el override de entorno
   prevalece en ambos.

Los comentarios nuevos que estos cambios añadan usarán `#//COMENTARIO//`;
los docstrings de cabecera se mantienen.

---

## 4. Especificación de build y empaquetado

Estructura nueva (única carpeta de empaquetado, sin tocar `src/`):

```text
packaging/
├── pyinstaller/
│   ├── nirvana_win.spec
│   └── nirvana_linux.spec
├── inno/
│   └── nirvana.iss
├── debian/
│   ├── control
│   ├── rules
│   ├── copyright
│   ├── postinst
│   └── prerm
└── assets/            #//manifiesto de descargas, ver §5//
```

### 4.1 Specs de PyInstaller (onedir, uno por OS)

Contenido común de ambos `.spec`:

- Entrada: `bootstrap.py` vía un pequeño script lanzador
  `packaging/pyinstaller/entry.py` que llama a `nirvana.bootstrap.main()`.
- `name="Nirvana"`, `console=False`, `onedir`, `contents_directory` interno
  por defecto; icono desde `src/nirvana/data/icons/`.
- `datas`: catálogo de voces e iconos (`src/nirvana/data`).
- Colecciones: `collect_all("vosk")`, `collect_all("PySide6")`,
  `collect_all("sounddevice")`, `collect_all("numpy")`; `sherpa_onnx` y
  `piper` según resultado del spike (§2).
- `excludes`: `tests`, `pytest`, `tkinter`.
- Sin `--windowed` extra: el arranque en bandeja (`--background`) ya existe
  como flag de CLI.

Diferencias por plataforma:

- **Linux**: `.so` equivalentes; destino `dist/linux/Nirvana/`; se valida
  además que el onedir arranque con `QT_QPA_PLATFORM=offscreen` (smoke de
  CI sin display real).
- Ambos specs incluyen `collect_all("vosk")` (obligatorio según el spike:
  sin él falta `libvosk.so`) y las exclusiones validadas: copia raíz de
  `libonnxruntime.so` y `uvloop`. El motor sherpa-onnx permanece incluido
  en ambas plataformas.

Los `.spec` versionan rutas relativas al repo; ningún valor absoluto.

### 4.2 Inno Setup (`nirvana.iss`)

- `AppId={{nirvana}}`, nombre "Nirvana", versión leída de `pyproject.toml`
  (se pasa por línea de comando con `/D` en CI o se genera el `.iss` a
  partir de plantilla).
- `DefaultDirName={autopf}\Nirvana`; archivos desde `dist/windows/Nirvana/*`
  en modo recursivo; accesos directos en menú Inicio y opcionalmente
  escritorio.
- Componentes: "Aplicación" (siempre) y "Descargar modelos al primer
  arranque" (marcado por defecto; no instala modelos, solo habilita el
  flujo de §5). **No** se empaqueta NeMo ni Parakeet.
- `Uninstall`: elimina archivos del programa; deja intactos
  `%APPDATA%\nirvana` y los datos descargados del usuario, y lo documenta
  en la nota de desinstalación.
- Sin firma ni MSI (fuera de alcance).

### 4.3 `debian/` (paquete `.deb`)

- `control`: `Package: nirvana`, `Version:` derivada de `pyproject.toml`
  (+sufijo de revisión de empaquetado), `Architecture: amd64`,
  `Depends:` mínimas de sistema del onedir (glibc estándar; sin dependencias
  de pip ni de `python3`), `Section: utils`, descripción en español e inglés
  corta.
- `rules`: orquesta `pyinstaller packaging/pyinstaller/nirvana_linux.spec`
  y monta el árbol: `/opt/nirvana/<onedir>`, `/usr/bin/nirvana` (envoltorio
  de shell que ejecuta `/opt/nirvana/Nirvana/nirvana`), y
  `/usr/share/applications/nirvana.desktop` a partir del
  `scripts/nirvana.desktop` existente con icono instalado en
  `/usr/share/icons/hicolor/scalable/apps/`.
- `copyright`: texto MIT del proyecto y referencia a `THIRD_PARTY.md`.
- `postinst`: `update-desktop-database` si existe; nada más.
- `prerm/postrm`: el postrm respeta los datos del usuario en
  `~/.local/share/nirvana` y `~/.config/nirvana` (no se purgan salvo purge
  explícito, y eso solo borra los assets descargados, no otros datos del
  usuario).
- Criterio de validez: `dpkg -i` → arranque en frío → `dpkg -r` limpio en
  Ubuntu LTS (ver §4.6).

### 4.4 Licencia MIT + THIRD_PARTY.md

- Se añade `LICENSE` (MIT, titular "Nirvana contributors") y se actualiza
  README §14.
- `THIRD_PARTY.md` lista, por dependencia y por modelo descargable: nombre,
  versión usada, licencia y fuente original (PySide6/LGPL-3, Groq SDK,
  piper-tts, sherpa-onnx/Apache-2, vosk/Apache-2, sounddevice/MIT,
  NumPy/BSD, platformdirs, tomli-w, python-dotenv; modelos: Vosk Apache-2,
  NeMo CC-BY-4, voces Piper CC-BY-4). El manifiesto de §5 lleva también el
  campo `license` para que la tabla no se escriba dos veces: el manifiesto
  es fuente canónica de metadatos, `THIRD_PARTY.md` la vista legible.

### 4.5 Retirada de modelos Parakeet sin uso

- Se eliminan del árbol de trabajo las carpetas de Parakeet de `models/`
  (siguen en el historial de git; además están sin cablear por defecto).
- Se retiran de la lista de backends aceptados los valores no soportados
  (`parakeet`) y su documentación en README, dejando `hibrido | vosk | es`.

### 4.6 CI en matriz Linux + Windows

Workflow existente (`test.yml`) se amplía o se acompaña de `build.yml`:

- Job `test`: como hoy, ubuntu; opcionalmente se replica en windows-latest
  (pytest offscreen) para detectar regresiones de plataforma temprano.
- Job `build` (matriz `ubuntu-latest` + `windows-latest`): instalar
  dependencias, ejecutar PyInstaller con el spec del SO, smoke del onedir
  (`--no-voice`, offscreen), subir artefacto `nirvana-dist-<os>`.
- Job `installer-windows` (needs build): instala Inno Setup vía Chocolatey,
  compila `nirvana.iss`, sube `Nirvana-Setup-<versión>.exe`.
- Job `package-deb` (needs build en ubuntu): monta el árbol debian, build
  del `.deb`, smoke de instalación en contenedor Ubuntu LTS
  (`dpkg -i`, arranque `--no-voice` offscreen, `dpkg -r` y verificación de
  que no quedan archivos fuera de `/opt/nirvana` y `/usr/bin`), sube
  `nirvana_<versión>_amd64.deb`.
- El smoke de instalación/desinstalación del `.exe` en runner Windows se
  define como paso manual documentado (el instalador con GUI no es apto para
  CI sin interacción); la parte automatizable es la validación del onedir.

---

## 5. Política de descarga de modelos

### 5.1 Manifiesto

`src/nirvana/data/assets.toml` (package-data, versionado):

```toml
#//Manifiesto de assets descargables: fuente canónica de metadatos//
[[assets]]
id = "vosk-small-es"
kind = "stt"                 #//stt | tts-voice//
engine = "vosk"
url = "https://alphacephei.com/vosk/models/vosk-model-small-es-0.42.zip"
archive = "zip"              #//zip | tar.bz2 | none//
sha256 = "…"
size_bytes = 41_000_000
dest = "models/vosk-model-small-es-0.42"
license = "Apache-2.0"
required_on = ["windows", "linux"]   #//según decisión del spike//

[[assets]]
id = "nemo-es-int8"
kind = "stt"
engine = "sherpa"
optional = true
url = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/…"
archive = "tar.bz2"
sha256 = "…"
size_bytes = 160_000_000
dest = "models/sherpa-onnx-nemo-fast-conformer-transducer-es-1424-int8"
license = "CC-BY-4.0"
required_on = []

[[assets]]
id = "es_MX-claude-high"
kind = "tts-voice"
engine = "piper"
url = "https://huggingface.co/rhasspy/piper-voices/resolve/main/es/es_MX/claude/high/es_MX-claude-high.onnx"
archive = "none"
sha256 = "…"
size_bytes = 65_000_000
dest = "voices/es_MX-claude-high.onnx"
license = "CC-BY-4.0"
required_on = ["windows", "linux"]
```

El `.onnx.json` de cada voz se declara como asset adicional con su propio
`sha256`. El `sha256` se fija en el momento de la implementación (hoy no
existe en el repo) y el manifiesto cambia solo por actualización de asset.

### 5.2 Descargador

- Módulo nuevo `adapters/assets/downloader.py`: red y descompresión son
  detalles de adaptador. Protocolo mínimo en `core/ports.py` (`AssetFetcher`)
  solo si aparece un segundo consumidor; por ahora el bootstrap habla con el
  módulo directamente y la lógica pura (selección de faltantes, verificación
  de tamaño/suma, decisión de "todo presente") vive como funciones puras en
  el mismo módulo, testables sin red.
- Algoritmo: resolver faltantes según manifiesto y plataforma → si no hay
  faltantes, continuar → descargar a `*.part` en `data_dir` → verificar
  `sha256` en streaming → descomprimir con `zipfile`/`tarfile` de la
  biblioteca estándar (sin `unzip`/`7z`/`wget` en destino) → renombrado
  atómico al destino final → reintentar una vez por asset ante error de red.
- Permisos `0700`/`0600` según directorio de destino, en línea con D7/D9.
- Sin secretos, sin claves en el manifiesto.

### 5.3 Comportamiento por plataforma y UI mínima

- **Primer arranque** (tras detectar faltantes): diálogo de Qt con la lista
  (nombre, tamaño total, licencia por asset) y botones "Descargar ahora" /
  "Más tarde". Progreso por asset (bytes descargados/total) y error por
  asset con opción de reintentar o continuar sin él.
- Si se pospone: la app arranca igual; STT queda deshabilitado con aviso en
  la UI y el TTS cae a la voz del sistema (comportimiento ya existente).
  Reintento disponible desde Ajustes ("Comprobar modelos").
- **Vosk small-es NO se incluye** en el instalador: el spike (§2.1) midió
  178 MB de comprimido sin él y el modelo añade 38 MB, con lo que el
  instalador superaría el umbral de 180 MB. Es el primer asset del
  manifiesto y sigue el flujo de descarga de esta sección.
- **NeMo/sherpa** es siempre descarga opcional (checkbox desmarcado) en
  Windows y opción visible en Linux; nunca viaja dentro del instalador.

---

## 6. Riesgos y mitigaciones

| Riesgo | Mitigación |
| :--- | :--- |
| PyInstaller no congela vosk/sherpa/piper limpio | Resuelto por el spike (§2.1): vosk exige `collect-all`; sherpa, piper, sounddevice y NumPy congelan limpio en Linux. Falta la validación en runner Windows. |
| `onnxruntime` duplicado entre sherpa-onnx y piper-tts | Resuelto por el spike: se excluye la copia raíz de `libonnxruntime.so` y se conserva `sherpa_onnx/lib`, necesaria en runtime. |
| Tamaño del instalador fuera de presupuesto | Modelos siempre descargables por manifiesto; Vosk dentro solo si cabe. |
| Rutas rotas en binario congelado | Resolutor de §3 con tests de modo congelado simulado; smoke de arranque en CI. |
| Antivirus/SmartScreen marcan el exe sin firma | Documentado como limitación (firma fuera de alcance); onedir reduce falsos positivos frente a onefile. |
| Política Debian de libs empaquetadas bajo `/opt` | Se asume pragmáticamente para un paquete de nicho; se registra en CONTEXT si Debian exige cambio, y el diseño con deb puro queda como alternativa futura. |
| Descarga rota o checksum cambiado en origen | `sha256` fijado en manifiesto versionado; fallo explícito con reintento y mensaje claro, nunca instalación silenciosa corrupta. |
| Smoke de GUI en CI | `QT_QPA_PLATFORM=offscreen` ya validado en Linux; el instalador Windows se valida manualmente con checklist documentada. |
| Licencias de modelos (CC-BY-4) | `THIRD_PARTY.md` + campo `license` del manifiesto. |
| Regresión en Fases 1–3 | Cambios de código limitados a `config.py`/`bootstrap.py` para rutas y backend por plataforma; suite completa como compuerta en cada PR. |

---

## 7. Preguntas abiertas

1. ¿Fijamos el presupuesto de tamaño del instalador Windows en ~180 MB como
   umbral para incluir Vosk small-es, o prefieres otro número?
2. ¿Objetivo del `.deb`: Ubuntu 24.04 LTS amd64 únicamente (propuesta), o
   incluir 22.04 en la matriz de smoke?
3. ¿Los artefactos de CI se publican como `workflow artifacts` solos
   (propuesta) o también en un release borrador taggeado por versión?
4. En el smoke automatizado del onedir en Windows, ¿te basta
   `--no-voice` + offscreen (propuesta), con la prueba del instalador
   quedando manual?

---

## 8. Qué NO cambia en esta fase

- Núcleo, conversación, prompt, chunker, calibrador y adaptadores de voz:
  intactos salvo el cableado de rutas/backend descrito en §3.
- `LEVELUP.md`: solo recibirá la actualización de barra/subtareas al cerrar
  cada hito de la Fase 4; nunca se recrea.
- Comentarios del código nuevo que esta fase genere: `#//COMENTARIO//` en
  Python y TOML, sin comentarios en JSON, docstrings de cabecera intactos.

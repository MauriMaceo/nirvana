# Empaquetado Windows (T6)

Guía operativa del instalador. La compilación real ocurre en una máquina
Windows (local o runner de T10); desde Linux solo se mantiene este material.

## Construcción

1. Requisitos: venv con `requirements.txt` + `pyinstaller`; Inno Setup 6
   (con `ISCC.exe` en el PATH o en su ruta estándar de instalación).
2. Ejecutar `packaging/build_windows.ps1`. El script:
   - regenera los iconos (`packaging/icons/build.py`);
   - congela el onedir con `packaging/win/nirvana.spec` en
     `dist/windows/Nirvana/`;
   - compila `packaging/win/nirvana.iss` con `/DAppVersion` leído de
     `pyproject.toml`, produciendo `dist/windows/Nirvana-Setup-<versión>.exe`.
3. Si falta Inno Setup, el script avisa y termina sin instalar nada.

## Composición esperada del instalador

- Contenido: solo el onedir de `dist/windows/Nirvana` (app con PySide6,
  vosk, sherpa-onnx, piper-tts, sounddevice, NumPy y los SDK de Groq y OpenAI).
- Iconos: `SetupIconFile` y `UninstallDisplayIcon` desde
  `packaging/icons/generated/nirvana.ico`; el ejecutable lleva el mismo ICO
  embebido por el spec de PyInstaller.
- Sin NeMo ni Vosk small-es dentro: los modelos se descargan por manifiesto
  en el primer arranque (pendiente de T7; hasta entonces la app arranca con
  STT deshabilitado y aviso en la UI).
- Desinstalación: elimina únicamente lo instalado; preserva
  `%APPDATA%\nirvana`, su configuración y los datos descargados.

## Checklist manual (ejecutar en Windows 10/11)

1. Instalar `Nirvana-Setup-<versión>.exe` (modalidad interactiva): destino
   por defecto `{autopf}\Nirvana`; acceso del menú Inicio creado; acceso de
   escritorio solo si se marcó la tarea opcional.
2. Verificar el icono: el `.exe` del instalador y el `{app}\Nirvana.exe`
   muestran la carta con corazón invertido; comprobar en el explorador los
   tamaños 16/24/32/48/64/128/256 del ICO.
3. Primer arranque normal: la ventana abre con el icono de Nirvana y sin
   errores; cerrar la ventana oculta en bandeja con el icono small.
4. Smoke sin voz desde PowerShell:
   `$env:QT_QPA_PLATFORM="offscreen"; & "C:\Program Files\Nirvana\Nirvana.exe" --no-voice --config $env:TEMP\smoke.toml`
   con un `config.toml` mínimo; el proceso debe permanecer vivo hasta
   cortarlo manualmente.
5. Comprobar en `{app}` la ausencia de `uvloop*` y que existe
   `_internal\sherpa_onnx\lib\onnxruntime.dll` (y solo esa copia si T10
   valida la retirada de la raíz).
6. Desinstalar desde "Aplicaciones y características": sin errores; no queda
   `{app}` ni entrada de menú/escritorio; `%APPDATA%\nirvana` sigue
   existiendo con su configuración y modelos descargados.
7. Reinstalar una segunda vez sobre la instalación previa: termina limpio y
   conserva la configuración del usuario.
8. Registrar tamaño final del instalador; objetivo: ≤ 180 MB comprimido
   (proyección del spike: 180–210 MB; si se supera, reportarlo para ajustar
   exclusiones antes de publicar).

#!/bin/bash
#//Build local de Nirvana onedir para Linux con smoke opcional de voz//
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY="$ROOT/.venv/bin/python"
DIST="$ROOT/dist/linux"
SMOKE_CFG="$ROOT/packaging/smoke_config.toml"

"$PY" "$ROOT/packaging/icons/build.py"

"$PY" -m PyInstaller --noconfirm --clean \
  --distpath "$DIST" --workpath "$ROOT/build_pyinstaller/linux" \
  "$ROOT/packaging/linux/nirvana.spec"

#//La copia raiz de onnxruntime es un duplicado del wheel de sherpa:
#//la necesaria en runtime vive en sherpa_onnx/lib (validado en T1/T5)//
rm -f "$DIST/Nirvana/_internal/libonnxruntime.so"

if [ ! -f "$SMOKE_CFG" ]; then
  #//Configuracion minima del smoke: sin voz y sin clave real//
  printf '[assistant]\nname = "Nirvana"\nlanguage = "es"\n[llm]\nprovider = "groq"\nmodel = "llama-3.1-8b-instant"\napi_key = "smoke"\n[tts]\nenabled = false\n' > "$SMOKE_CFG"
fi

#//Smoke sin voz: 124 significa que la UI quedo viva en el bucle de Qt//
set +e
QT_QPA_PLATFORM=offscreen timeout "${SMOKE_TIMEOUT:-15}" \
  "$DIST/Nirvana/Nirvana" --no-voice --config "$SMOKE_CFG"
rc=$?
set -e
if [ "$rc" -ne 0 ] && [ "$rc" -ne 124 ]; then
  echo "smoke --no-voice fallo (rc=$rc)" >&2
  exit 1
fi
echo "smoke --no-voice ok (rc=$rc)"

if [ "${1:-}" = "--with-voice-probe" ]; then
  "$PY" -m PyInstaller --noconfirm --clean \
    --distpath "$DIST" --workpath "$ROOT/build_pyinstaller/probe" \
    "$ROOT/packaging/linux/voice_probe.spec"
  rm -f "$DIST/voice_probe/_internal/libonnxruntime.so"
  QT_QPA_PLATFORM=offscreen NIRVANA_REPO_ROOT="$ROOT" \
    "$DIST/voice_probe/voice_probe"
fi

du -sm "$DIST/Nirvana" | cut -f1

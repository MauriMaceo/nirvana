"""Sonda de voz congelada, solo para validación local del empaquetado.

Carga Vosk, NeMo/sherpa y una voz Piper con los modelos del repositorio,
sin micrófono ni UI. No forma parte del instalador.
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

#//Raiz del repo solo para esta sonda dev: los assets no viajan congelados//
ROOT = Path(
    os.environ.get("NIRVANA_REPO_ROOT")
    or Path(__file__).resolve().parents[1]
)

sys.path.insert(0, str(ROOT / "src"))

from nirvana.adapters.stt.local import LocalSTT  # noqa: E402
from nirvana.adapters.tts.piper import PiperTTS  # noqa: E402
from nirvana.core.models import TTSSettings, Voice  # noqa: E402


def main() -> None:
    stt = LocalSTT("Nirvana")
    t0 = time.time()
    stt._ensure_loaded()
    print(
        "stt-ok vosk", stt.vosk is not None,
        "sherpa", stt.sherpa is not None,
        round(time.time() - t0, 2),
    )
    voice = Voice(
        id="es_MX-claude-high", label="claude",
        file="es_MX-claude-high.onnx",
    )
    tts = PiperTTS(voice, ROOT / "voices", TTSSettings())
    t0 = time.time()
    tts._load_voice()
    print("tts-ok available", tts.available, round(time.time() - t0, 2))


if __name__ == "__main__":
    main()

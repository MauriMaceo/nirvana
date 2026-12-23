#//Spec PyInstaller onedir de Nirvana para Linux (D13, design.md 4.1)//
import os

from PyInstaller.utils.hooks import collect_all

ROOT = os.path.abspath(os.path.join(SPECPATH, "..", ".."))

vosk_datas, vosk_binaries, vosk_hiddenimports = collect_all("vosk")

a = Analysis(
    [os.path.join(ROOT, "packaging", "entry_nirvana.py")],
    pathex=[os.path.join(ROOT, "src")],
    binaries=vosk_binaries,
    datas=vosk_datas
    + [(os.path.join(ROOT, "src", "nirvana", "data"), "nirvana/data")],
    hiddenimports=[
        "nirvana.adapters.ui.qt.app",
        "piper",
        "piper.config",
        "sounddevice",
        "groq",
        "openai",
        "dotenv",
    ]
    + vosk_hiddenimports,
    hookspath=None,
    runtime_hooks=None,
    excludes=["uvloop", "tkinter", "pytest"],
    noarchive=False,
)

#//Se conserva solo la copia de onnxruntime usada por sherpa-onnx//
a.binaries = [
    entry
    for entry in a.binaries
    if not any(
        str(field) == "libonnxruntime.so" for field in entry[:2]
    )
]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Nirvana",
    debug=False,
    console=False,
    disable_windowed_traceback=False,
)

coll = COLLECT(exe, a.binaries, a.datas, name="Nirvana")

#//Spec dev-only de la sonda de voz para validar el bundle en Linux//
import os

from PyInstaller.utils.hooks import collect_all

ROOT = os.path.abspath(os.path.join(SPECPATH, "..", ".."))

vosk_d, vosk_b, vosk_h = collect_all("vosk")
sherpa_d, sherpa_b, sherpa_h = collect_all("sherpa_onnx")
piper_d, piper_b, piper_h = collect_all("piper")

a = Analysis(
    [os.path.join(ROOT, "packaging", "entry_voice_probe.py")],
    pathex=[os.path.join(ROOT, "src")],
    binaries=vosk_b + sherpa_b + piper_b,
    datas=vosk_d + sherpa_d + piper_d,
    hiddenimports=["sounddevice"] + vosk_h + sherpa_h + piper_h,
    excludes=["uvloop", "tkinter", "pytest"],
)

#//La copia raiz de onnxruntime sobra: la necesaria vive en sherpa_onnx//
a.binaries = [
    entry
    for entry in a.binaries
    if not any(
        str(field) == "libonnxruntime.so" for field in entry[:2]
    )
]

exe = EXE(
    PYZ(a.pure),
    a.scripts,
    [],
    exclude_binaries=True,
    name="voice_probe",
    console=True,
)
coll = COLLECT(exe, a.binaries, a.datas, name="voice_probe")

#//Spec de la sonda minima de motores para validar DLLs en Windows (T10)//
import os

from PyInstaller.utils.hooks import collect_all

ROOT = os.path.abspath(os.path.join(SPECPATH, "..", ".."))

vosk_d, vosk_b, vosk_h = collect_all("vosk")
sherpa_d, sherpa_b, sherpa_h = collect_all("sherpa_onnx")
piper_d, piper_b, piper_h = collect_all("piper")

a = Analysis(
    [os.path.join(ROOT, "packaging", "entry_engine_probe.py")],
    binaries=vosk_b + sherpa_b + piper_b,
    datas=vosk_d + sherpa_d + piper_d,
    hiddenimports=["sounddevice"] + vosk_h + sherpa_h + piper_h,
    excludes=["uvloop", "tkinter", "pytest"],
)

#//Se retira la copia raiz de onnxruntime duplicada (validada en el spike)//
a.binaries = [
    entry
    for entry in a.binaries
    if not any(
        str(field) in ("libonnxruntime.so", "onnxruntime.dll")
        for field in entry[:2]
    )
]

exe = EXE(
    PYZ(a.pure),
    a.scripts,
    [],
    exclude_binaries=True,
    name="engine_probe",
    console=True,
)
coll = COLLECT(exe, a.binaries, a.datas, name="engine_probe")

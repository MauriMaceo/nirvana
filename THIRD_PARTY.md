# THIRD_PARTY.md — Componentes de terceros de Nirvana

Relación de licencias de las dependencias y modelos que Nirvana distribuye
o descarga. La fuente canónica de metadatos de los assets descargables es
`src/nirvana/data/assets.toml`; esta tabla es la vista legible para
redistribución.

## Dependencias empaquetadas en el binario

| Componente | Uso | Licencia | Fuente |
| :--- | :--- | :--- | :--- |
| groq (SDK Python) | Cliente del proveedor Groq | Apache-2.0 | pypi.org/project/groq |
| openai (SDK Python) | Cliente OpenAI-compatible (OpenAI, Ollama, vLLM, etc.) | Apache-2.0 | pypi.org/project/openai |
| python-dotenv | Carga opcional de `.env` en desarrollo | BSD-3-Clause | pypi.org/project/python-dotenv |
| piper-tts | Síntesis de voz local | MIT | github.com/rhasspy/piper |
| espeak-ng (datos/NG en el wheel de piper) | Backend fonético de Piper | GPL-3.0-or-later | github.com/espeak-ng/espeak-ng |
| sherpa-onnx | Motor NeMo/offline | Apache-2.0 | github.com/k2-fsa/sherpa-onnx |
| onnxruntime | Runtime ONNX de sherpa/piper | MIT | github.com/microsoft/onnxruntime |
| vosk | STT offline | Apache-2.0 | alphacephei.com/vosk |
| sounddevice + PortAudio | Captura y salida de audio | MIT | python-sounddevice |
| NumPy | Procesado de audio | BSD-3-Clause | numpy.org |
| PySide6 / Qt 6 | Interfaz gráfica | LGPL-3.0 (con componentes GPL-3.0) | qt.io |
| platformdirs | Rutas XDG/Windows | MIT | github.com/platformdirs/platformdirs |
| tomli-w | Escritura TOML | MIT | github.com/hukkin/tomli-w |
| pydantic / httpx / anyio / certifi / distro / jiter / tqdm (arrastre de los SDK Groq y OpenAI) | Transporte de proveedores | MIT / BSD-3 / Apache-2 / MPL-2.0 | PyPI |

## Modelos y voces descargables (nunca dentro del instalador)

| Asset | Motor | Licencia | Fuente |
| :--- | :--- | :--- | :--- |
| vosk-model-small-es-0.42 | Vosk | Apache-2.0 | alphacephei.com/vosk/models |
| sherpa-onnx-nemo-fast-conformer-transducer-es-1424-int8 | NeMo/sherpa | CC-BY-4.0 (modelo NeMo) | github.com/k2-fsa/sherpa-onnx releases |
| es_AR-daniela-high, es_MX-claude-high, es_ES-davefx-medium (+ .onnx.json) | Piper | CC-BY-4.0 (voces Piper) | huggingface.co/rhasspy/piper-voices |

Notas:

- Qt se enlaza dinámicamente desde los wheels oficiales de PySide6; la
  distribución de la aplicación respeta los términos LGPL (sustituibilidad
  del binario completo en `/opt/nirvana` y en el instalador Windows).
- Los assets descargables se verifican por tamaño y `sha256` antes de
  instalarse, y su licencia vive también en el manifiesto TOML.

cd ~/madison

cat > README.md << 'EOF'
# Madison

Asistente personal de inteligencia artificial para apoyo técnico en:

- Electrónica analógica, digital y de potencia.
- Matemáticas aplicadas e ingeniería.
- Programación en Python, C y C++.
- Microcontroladores (ESP32, Arduino).
- FPGA, Verilog y VHDL.
- Diseño de circuitos con KiCad.

## Estado actual

**Fase:** preparación del entorno y validación de proveedores.

Lo que está verificado y funcionando:

- Sistema base limpio y actualizado.
- Python 3.13 con entorno virtual aislado.
- Repositorio Git inicializado con historial.
- Proveedor local validado (Ollama + Qwen3 1.7B).
- Proveedor online validado (Groq + Qwen3.8 27B).

Lo que **no** está hecho todavía:

- Estructura de código del proyecto.
- Módulos de Python para los proveedores.
- Agente con manipulación de archivos.
- Interfaz (CLI o gráfica).
- Voz (STT / TTS).
- Integración con KiCad.

## Entorno

- **Sistema:** LMDE 7 (gigi), base Debian 13 (trixie).
- **Arquitectura:** x86_64.
- **Hardware:** Dell Inspiron 5493, Intel Core i3-1005G1 (2 núcleos / 4 hilos),
  ~7.4 GiB de RAM utilizables (ampliación a 16 GB prevista).
- **Disco:** 226 GB, amplio espacio libre.
- **Python:** 3.13.5 (entorno virtual en `.venv/`, no se usa el Python del sistema
  para dependencias del proyecto).
- **Git:** 2.47.3, rama principal `main`.

## Proveedores de conversación

| Proveedor | Modelo | Rol | Notas |
| :--- | :--- | :--- | :--- |
| **Ollama (local)** | `qwen3:1.7b` | Privacidad, offline, respaldo | ~15 tok/s en este hardware. Razonamiento controlable con `think=true/false`. |
| **Groq (online)** | `qwen/qwen3.8-27b` | Motor principal de conversación y razonamiento técnico | Latencia ~70–200 ms. `reasoning_effort: "none"` para velocidad, valor por defecto para profundidad. |

La estrategia es enrutar cada tarea al proveedor adecuado:

- **Groq** para el grueso del uso: respuestas rápidas, consultas técnicas,
  generación de código y tool calling fiable.
- **Ollama local** para privacidad, funcionamiento sin internet y como respaldo
  cuando Groq no esté disponible o se alcance la cuota.

## Portabilidad y reinstalación

Este proyecto está pensado para reinstalarse en otra computadora.

### Dependencias del sistema (Debian/Ubuntu)

```bash
sudo apt update
sudo apt install -y git python3.13-venv

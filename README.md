# Madison

Asistente personal de inteligencia artificial para apoyo técnico en:

- Electrónica analógica, digital y de potencia.
- Matemáticas aplicadas e ingeniería.
- Programación en Python, C y C++.
- Microcontroladores (ESP32, Arduino).
- FPGA, Verilog y VHDL.
- Diseño de circuitos con KiCad.

## Estado actual

Fase: preparación del entorno y validación de proveedores.

Verificado y funcionando:

- Sistema base limpio y actualizado.
- Python 3.13 con entorno virtual aislado.
- Repositorio Git inicializado con historial.
- Proveedor local validado (Ollama + Qwen3 1.7B).
- Proveedor online validado (Groq + Qwen3.8 27B).

No hecho todavía:

- Módulos de Python para los proveedores.
- Agente con manipulación de archivos.
- Interfaz (CLI o gráfica).
- Voz (STT / TTS).
- Integración con KiCad.

## Entorno

- Sistema: LMDE 7 (gigi), base Debian 13 (trixie).
- Arquitectura: x86_64.
- Hardware: Dell Inspiron 5493, Intel Core i3-1005G1 (2 núcleos / 4 hilos),
  ~7.4 GiB de RAM utilizables (ampliación a 16 GB prevista).
- Disco: 226 GB, amplio espacio libre.
- Python: 3.13.5 (entorno virtual en .venv/).
- Git: 2.47.3, rama principal main.

## Proveedores de conversación

| Proveedor | Modelo | Rol | Notas |
| :--- | :--- | :--- | :--- |
| Ollama (local) | qwen3:1.7b | Privacidad, offline, respaldo | ~15 tok/s. Razonamiento con think=true/false. |
| Groq (online) | qwen/qwen3.8-27b | Motor principal de conversación y razonamiento técnico | Latencia ~70-200 ms. reasoning_effort=none para velocidad. |

Estrategia: Groq para el grueso del uso (rapidez, tool calling). Ollama local
para privacidad, sin internet y como respaldo.

## Portabilidad y reinstalación

Dependencias del sistema:

    sudo apt update
    sudo apt install -y git python3.13-venv

Dependencias de Python:

    python3 -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt

Modelos locales:

    ollama pull qwen3:1.7b

Claves API: no se guardan en el repositorio. Cada máquina las tiene en
archivos locales con permisos 600, fuera del árbol del proyecto:

- Groq: ~/.groq_key

En el código se cargarán desde un archivo .env local (ignorado por Git).

## Estructura del repositorio

    madison/
    ├── .gitignore
    ├── .env.example
    ├── README.md
    ├── requirements.txt
    ├── docs/
    ├── tests/
    └── src/
        └── madison/
            ├── providers/
            ├── agent/
            ├── voice/
            └── ui/

## Reglas de desarrollo

- No instalar paquetes de Python fuera del entorno virtual.
- No usar sudo pip.
- No guardar claves, tokens ni credenciales en el repositorio.
- Verificar cada proveedor antes de escribir código que lo use.
- Avanzar por etapas, comprobando cada una antes de la siguiente.

## Próximos pasos

1. Implementar src/madison/providers/groq.py y probarlo desde consola.
2. Integrar Ollama local en el código.
3. Construir el bucle del agente y sus herramientas de archivo.
4. Interfaz de consola y luego gráfica.
5. Voz (STT/TTS).
6. Integración con KiCad.

## Licencia

Pendiente de definir.

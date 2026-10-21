# Madison

Asistente personal de inteligencia artificial para apoyo técnico en:

- Electrónica analógica, digital y de potencia.
- Matemáticas aplicadas e ingeniería.
- Programación en Python, C y C++.
- Microcontroladores (ESP32, Arduino).
- FPGA, Verilog y VHDL.
- Diseño de circuitos con KiCad.

## Estado actual

Fase: núcleo de conversación en construcción.

### Verificado y funcionando

- Sistema base limpio y actualizado (LMDE 7, Debian 13).
- Python 3.13 con entorno virtual aislado (.venv/).
- Repositorio Git con historial de commits.
- Proveedor local: Ollama + Qwen3 1.7B (~15 tok/s).
- Proveedor online: Groq + Qwen3.8 27B (~70-200 ms).
- Cliente Groq en Python: src/madison/providers/groq.py.
- Cliente Ollama en Python: src/madison/providers/ollama.py.
- Ambos clientes exponen la misma interfaz chat(prompt, model, thinking).
- Carga de claves desde .env local (ignorado por Git).

### En construcción

- Capa de enrutamiento ask(prompt, provider="auto") en providers/__init__.py.
  Elige entre Groq y Ollama, con fallback automático si Groq falla.

### Pendiente

- Agente con manipulación de archivos (lectura, escritura, sandbox).
- Interfaz gráfica (panel izquierdo: chat; panel derecho: controles).
- Voz: STT y TTS (motor previsto: Piper para TTS, ligero y CPU).
- Integración con KiCad (esquemáticos y hojas de trabajo).
- Tests automatizados con pytest.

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
| Ollama (local) | qwen3:1.7b | Privacidad, offline, respaldo | ~15 tok/s. thinking=True no es viable en este hardware (>40 s y no completa). |
| Groq (online) | qwen/qwen3.8-27b | Motor principal de conversación y razonamiento técnico | Latencia ~70-200 ms. reasoning_effort=none para velocidad. |

Estrategia de enrutamiento:

- Groq para el grueso del uso: rapidez, tool calling, cálculos.
- Ollama local para privacidad, sin internet y como respaldo.
- La función ask(provider="auto") intenta Groq primero y cae a local si falla.

## Estructura del repositorio

    madison/
    ├── .env                (local, ignorado por Git)
    ├── .env.example
    ├── .gitignore
    ├── README.md
    ├── requirements.txt
    ├── docs/
    ├── tests/
    └── src/
        └── madison/
            ├── __init__.py
            ├── providers/
            │   ├── __init__.py
            │   ├── groq.py
            │   └── ollama.py
            ├── agent/
            │   └── __init__.py
            ├── voice/
            │   └── __init__.py
            └── ui/
                └── __init__.py

## Uso rápido

Activar el entorno y probar un proveedor:

    cd ~/madison
    source .venv/bin/activate
    PYTHONPATH=src python -m madison.providers.groq "Explica qué es un transistor"
    PYTHONPATH=src python -m madison.providers.ollama "Explica qué es un diodo"

Una vez exista el enrutamiento:

    PYTHONPATH=src python -c "from madison.providers import ask; print(ask('Hola'))"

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

El código carga la clave desde un archivo .env local (ignorado por Git).
La plantilla .env.example documenta las variables necesarias.

## Reglas de desarrollo

- No instalar paquetes de Python fuera del entorno virtual.
- No usar sudo pip.
- No guardar claves, tokens ni credenciales en el repositorio.
- Verificar cada proveedor antes de escribir código que lo use.
- Avanzar por etapas, comprobando cada una antes de la siguiente.
- El thinking local (Qwen3 1.7B) no se usa: es demasiado lento en este hardware.

## Próximos pasos

1. Terminar y probar la capa de enrutamiento ask().
2. Agente mínimo con herramienta leer_archivo() y sandbox.
3. Herramientas de escritura con confirmación humana.
4. Interfaz gráfica (Tkinter).
5. Voz: TTS con Piper y STT ligero.
6. Integración con KiCad mediante servidor MCP.

## Licencia

Pendiente de definir.

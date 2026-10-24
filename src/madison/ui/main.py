"""Interfaz gráfica mínima de Madison (esqueleto funcional)."""

from __future__ import annotations

import threading
import tkinter as tk
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText

from ..providers import ask
from ..voice.tts import hablar


# Máximo de mensajes a mantener en el historial (10 pares usuario/asistente).
# Al excederse, se descartan los más antiguos.
MAX_HISTORIAL_MENSAJES = 20


class MadisonApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Madison")
        self.root.geometry("800x600")

        self.respuesta = ScrolledText(
            root, wrap=tk.WORD, state=tk.DISABLED, height=20,
            font=("TkDefaultFont", 11),
        )
        self.respuesta.pack(fill=tk.BOTH, expand=True, padx=10, pady=(10, 5))

        self.estado = tk.Label(root, text="", font=("TkDefaultFont", 10, "italic"))
        self.estado.pack(anchor=tk.W, padx=10)

        frame_inferior = tk.Frame(root)
        frame_inferior.pack(fill=tk.X, padx=10, pady=(5, 10))

        tk.Label(frame_inferior, text="Proveedor:").pack(side=tk.LEFT)
        self.proveedor = ttk.Combobox(
            frame_inferior, values=["groq", "local", "auto"],
            state="readonly", width=10,
        )
        self.proveedor.set("groq")
        self.proveedor.pack(side=tk.LEFT, padx=(5, 10))

        self.entrada = tk.Entry(frame_inferior, font=("TkDefaultFont", 11))
        self.entrada.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 5))
        self.entrada.bind("<Return>", lambda e: self.enviar())

        self.boton = tk.Button(frame_inferior, text="Enviar", command=self.enviar)
        self.boton.pack(side=tk.LEFT)

        self.boton_hablar = tk.Button(
            frame_inferior, text="🔊", command=self.hablar_ultima,
            state=tk.DISABLED,
        )
        self.boton_hablar.pack(side=tk.LEFT, padx=(5, 0))

        self.en_proceso = False
        self.ultima_respuesta = ""
        self.historial: list[dict] = []

    def _añadir_texto(self, texto: str) -> None:
        self.respuesta.config(state=tk.NORMAL)
        self.respuesta.insert(tk.END, texto + "\n")
        self.respuesta.see(tk.END)
        self.respuesta.config(state=tk.DISABLED)

    def _trim_historial(self) -> None:
        """Recorta el historial para no agotar la cuota de Groq.

        Mantiene los últimos MAX_HISTORIAL_MENSAJES mensajes. Se asegura
        de que el primero sea 'user', para no empezar con una respuesta
        del asistente huérfana.
        """
        if len(self.historial) <= MAX_HISTORIAL_MENSAJES:
            return
        self.historial = self.historial[-MAX_HISTORIAL_MENSAJES:]
        while self.historial and self.historial[0]["role"] != "user":
            self.historial.pop(0)

    def enviar(self) -> None:
        if self.en_proceso:
            return
        prompt = self.entrada.get().strip()
        if not prompt:
            return

        proveedor = self.proveedor.get()
        self.entrada.delete(0, tk.END)
        self._añadir_texto(f"\nTú: {prompt}\n")
        self.historial.append({"role": "user", "content": prompt})

        self.en_proceso = True
        self.boton.config(state=tk.DISABLED)
        self.estado.config(text="Pensando...")

        hilo = threading.Thread(
            target=self._consultar_en_hilo,
            args=(prompt, proveedor),
            daemon=True,
        )
        hilo.start()

    def _consultar_en_hilo(self, prompt: str, proveedor: str) -> None:
        try:
            respuesta = ask(messages=self.historial, provider=proveedor)
            self.root.after(0, self._mostrar_respuesta, respuesta)
        except Exception as e:
            self.root.after(0, self._mostrar_error, e)

    def _mostrar_respuesta(self, respuesta: str) -> None:
        self.ultima_respuesta = respuesta
        self.historial.append({"role": "assistant", "content": respuesta})
        self._trim_historial()
        self._añadir_texto(f"Madison: {respuesta}\n")
        self._finalizar()

    def _mostrar_error(self, e: Exception) -> None:
        self._añadir_texto(f"[Error] {type(e).__name__}: {e}\n")
        self._finalizar()

    def _finalizar(self) -> None:
        self.en_proceso = False
        self.boton.config(state=tk.NORMAL)
        if self.ultima_respuesta:
            self.boton_hablar.config(state=tk.NORMAL)
        self.estado.config(text="")

    def hablar_ultima(self) -> None:
        if not self.ultima_respuesta:
            return
        try:
            hablar(self.ultima_respuesta, esperar=False)
        except RuntimeError as e:
            self._añadir_texto(f"[TTS] {e}\n")


def main() -> None:
    root = tk.Tk()
    MadisonApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
EOF
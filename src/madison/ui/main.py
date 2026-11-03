"""Interfaz gráfica de Madison con PyGObject (GTK3).

Usa el tema GTK del sistema (Cinnamon/XFWM4) y aplica un color de acento
custom (morado o pinky) mediante CSS a botones, scrollbar y borde del Entry.
"""

from __future__ import annotations

import threading

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GLib, Gtk

from ..agent.loop import run as run_agent
from ..providers import ask
from ..voice.tts import hablar
from groq import RateLimitError


MAX_HISTORIAL_MENSAJES = 20
MORADO = "#9c27b0"
PINKY = "#d63384"


class MadisonApp(Gtk.Window):
    def __init__(self) -> None:
        super().__init__(title="Madison")
        self.set_default_size(850, 650)
        self.set_border_width(12)

        self.css = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(),
            self.css,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
        )

        self.accent = "morado"
        self.historial: list[dict] = []
        self.ultima_respuesta = ""
        self.en_proceso = False

        vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.add(vbox)

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        scrolled.set_hexpand(True)
        scrolled.set_vexpand(True)

        self.textview = Gtk.TextView()
        self.textview.set_editable(False)
        self.textview.set_cursor_visible(False)
        self.textview.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.textview.set_left_margin(8)
        self.textview.set_right_margin(8)
        self.textview.set_top_margin(8)
        self.textview.set_bottom_margin(8)
        self.buffer = self.textview.get_buffer()

        self.tag_user = self.buffer.create_tag(
            "usuario", weight=700, foreground="#000000",
            pixels_above_lines=6, pixels_below_lines=2,
        )
        self.tag_assistant = self.buffer.create_tag(
            "asistente", left_margin=24,
            pixels_above_lines=2, pixels_below_lines=8,
        )
        self.tag_separator = self.buffer.create_tag(
            "separador", foreground="#aaaaaa",
        )

        scrolled.add(self.textview)
        vbox.pack_start(scrolled, True, True, 0)

        self.status = Gtk.Label(label="")
        self.status.set_halign(Gtk.Align.START)
        vbox.pack_start(self.status, False, False, 0)

        hbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        vbox.pack_start(hbox, False, False, 0)

        hbox.pack_start(Gtk.Label(label="Proveedor:"), False, False, 0)

        self.provider = Gtk.ComboBoxText()
        for p in ["agente", "groq", "local", "auto"]:
            self.provider.append_text(p)
        self.provider.set_active(0)
        hbox.pack_start(self.provider, False, False, 0)

        self.entry = Gtk.Entry()
        self.entry.set_hexpand(True)
        self.entry.connect("activate", self.on_send)
        hbox.pack_start(self.entry, True, True, 0)

        self.btn_send = Gtk.Button(label="Enviar")
        self.btn_send.get_style_context().add_class("accent")
        self.btn_send.connect("clicked", self.on_send)
        hbox.pack_start(self.btn_send, False, False, 0)

        self.btn_speak = Gtk.Button(label="🔊")
        self.btn_speak.set_sensitive(False)
        self.btn_speak.connect("clicked", self.on_speak)
        hbox.pack_start(self.btn_speak, False, False, 0)

        self.btn_accent = Gtk.Button(label="🎨 Pinky")
        self.btn_accent.connect("clicked", self.on_change_accent)
        hbox.pack_start(self.btn_accent, False, False, 0)

        self.apply_accent()

    def apply_accent(self) -> None:
        color = MORADO if self.accent == "morado" else PINKY
        css = f"""
        button.accent {{
            background-image: none;
            background-color: {color};
            color: white;
            border: none;
            padding: 6px 14px;
            border-radius: 4px;
        }}
        button.accent:hover {{
            background-image: none;
            background-color: {color};
        }}
        button.accent:disabled {{
            background-image: none;
            background-color: #cccccc;
            color: #ffffff;
        }}
        scrollbar slider {{
            background-color: {color};
            min-width: 8px;
            min-height: 20px;
            border-radius: 4px;
        }}
        scrollbar slider:hover {{
            background-color: {color};
        }}
        entry:focus {{
            border-color: {color};
            box-shadow: inset 0 0 0 1px {color};
        }}
        """
        self.css.load_from_data(css.encode("utf-8"))

    def on_send(self, widget) -> None:
        if self.en_proceso:
            return
        prompt = self.entry.get_text().strip()
        if not prompt:
            return

        provider = self.provider.get_active_text() or "agente"
        self.entry.set_text("")

        self._append(f"Tú: {prompt}\n", self.tag_user)
        self._append("─" * 60 + "\n", self.tag_separator)
        self.historial.append({"role": "user", "content": prompt})

        self.en_proceso = True
        self.btn_send.set_sensitive(False)
        self.status.set_markup("<i>Pensando...</i>")

        threading.Thread(
            target=self._consultar, args=(provider,), daemon=True
        ).start()

    def _consultar(self, provider: str) -> None:
     try:
        if provider == "agente":
            respuesta = run_agent(messages=self.historial)
        else:
            respuesta = ask(messages=self.historial, provider=provider)
        GLib.idle_add(self._mostrar_respuesta, respuesta)
     except RateLimitError as e:
        GLib.idle_add(self._mostrar_rate_limit, provider, str(e))
     except Exception as e:
        GLib.idle_add(self._mostrar_error, e)

    def _mostrar_respuesta(self, respuesta: str) -> None:
        self.ultima_respuesta = respuesta
        self.historial.append({"role": "assistant", "content": respuesta})
        self._trim_historial()
        self._append(f"Madison: {respuesta}\n\n", self.tag_assistant)
        self._finalizar()

    def _mostrar_error(self, e: Exception) -> None:
        self._append(f"[Error] {type(e).__name__}: {e}\n\n", self.tag_assistant)
        self._finalizar()
    
    def _mostrar_rate_limit(self, provider: str, detalle: str) -> None:
     """Muestra un mensaje amigable cuando Groq devuelve 429."""
     if provider == "groq":
        mensaje = (
            "⚠️ Límite de Groq alcanzado (1000 tokens/min en el plan gratuito).\n"
            "   Opciones:\n"
            "   • Espera ~30–60 segundos y reintenta.\n"
            "   • Cambia el selector de proveedor a 'local' para seguir sin cuota.\n"
            "   • Cambia a 'auto' para que use local automáticamente si Groq falla.\n"
        )
     else:
        # Otros proveedores (o 'agente'/'auto' que llegaron aquí sin fallback)
        mensaje = (
            "⚠️ Límite del proveedor alcanzado.\n"
            "   Espera unos segundos o cambia a 'local' para seguir sin cuota.\n"
        )

     self._append(mensaje + "\n", self.tag_assistant)
     self._finalizar()

    def _finalizar(self) -> None:
        self.en_proceso = False
        self.btn_send.set_sensitive(True)
        if self.ultima_respuesta:
            self.btn_speak.set_sensitive(True)
        self.status.set_markup("<i></i>")

    def _append(self, text: str, tag) -> None:
        end = self.buffer.get_end_iter()
        self.buffer.insert_with_tags(end, text, tag)
        GLib.idle_add(self._scroll_to_end)

    def _scroll_to_end(self) -> bool:
        end_iter = self.buffer.get_end_iter()
        self.textview.scroll_to_iter(end_iter, 0.0, False, 0.0, 0.0)
        return False

    def _trim_historial(self) -> None:
        if len(self.historial) <= MAX_HISTORIAL_MENSAJES:
            return
        self.historial = self.historial[-MAX_HISTORIAL_MENSAJES:]
        while self.historial and self.historial[0]["role"] != "user":
            self.historial.pop(0)

    def on_speak(self, widget) -> None:
        if not self.ultima_respuesta:
            return
        try:
            hablar(self.ultima_respuesta, esperar=False)
        except RuntimeError as e:
            self._append(f"[TTS] {e}\n\n", self.tag_assistant)

    def on_change_accent(self, widget) -> None:
        self.accent = "pinky" if self.accent == "morado" else "morado"
        widget.set_label("🎨 Morado" if self.accent == "pinky" else "🎨 Pinky")
        self.apply_accent()


def main() -> None:
    win = MadisonApp()
    win.connect("destroy", Gtk.main_quit)
    win.show_all()
    Gtk.main()


if __name__ == "__main__":
    main()

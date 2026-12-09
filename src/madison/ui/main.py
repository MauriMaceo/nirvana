"""Interfaz gráfica de Madison con PyGObject (GTK3).

Incluye:
- Chat con Markdown, ecuaciones y matrices.
- Botón de micrófono con STT (Vosk) y VAD.
- Voz condicional: si entrada por 🎤 → responde por audio (síntesis completa, sin chunking).
- Streaming de tokens con Groq (chat_stream).
- Botón de configuración con engrane Unicode.
"""

from __future__ import annotations

import os
import re
import threading
import time

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GLib, Gtk, Pango

from ..agent.loop import run as run_agent
from ..providers import ask_stream
from ..voice.tts import TTSStream, detener as detener_tts, precargar as precargar_tts
from .latex import latex_a_unicode, contiene_latex


MAX_HISTORIAL_MENSAJES = 20
# Al modelo le enviamos menos contexto que el que se muestra: menos
# prefill = primer token antes. 10 mensajes ≈ 5 turnos.
MAX_CONTEXTO_MENSAJES = int(os.getenv("MADISON_CONTEXTO", "10"))
_DEBUG_TIEMPOS = os.getenv("MADISON_DEBUG_TIEMPOS", "0") == "1"

TEMAS = {
    "morado": {"primario": "#9c27b0", "fondo": "#dcc4e8", "hover": "#4a148c"},
    "pinky":  {"primario": "#d63384", "fondo": "#f5c2d5", "hover": "#880e4f"},
}

PROVIDER_OPTIONS = [
    ("Agente", "agente"),
    ("Local", "local"),
    ("API model", "groq"),
    ("Auto", "auto"),
]

FUENTE_TEXTO = "Noto Sans"
FUENTE_MATH = "Noto Sans Math"
FUENTE_MONO = "Monospace"

BASE_FONT_SIZE = 11
ZOOM_MIN = 1.0
ZOOM_MAX = 2.0
ZOOM_STEP = 0.05
ELEMENT_HEIGHT = 34


class MadisonApp(Gtk.Window):
    def __init__(self) -> None:
        super().__init__(title="Madison")
        self.set_default_size(900, 700)

        self.accent = "morado"
        self.zoom = 1.0
        self.current_provider = "auto"
        self.current_provider_label = "Auto"
        self.historial: list[dict] = []
        self.ultima_respuesta = ""
        self.en_proceso = False
        self.grabando = False
        self._config_win = None
        self._config_swatches: dict[str, Gtk.Button] = {}
        self._provider_popover: Gtk.Popover | None = None
        self._stt = None
        # Estado del streaming
        self._stream_start_mark = None
        self._stream_texto = ""
        self._tts_stream: TTSStream | None = None
        self._t_fin_voz = 0.0

        self.css = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(),
            self.css,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
        )

        main_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        main_box.set_margin_top(14)
        main_box.set_margin_bottom(14)
        main_box.set_margin_start(14)
        main_box.set_margin_end(14)
        main_box.get_style_context().add_class("main-bg")
        self.add(main_box)

        chat_card = Gtk.Box()
        chat_card.get_style_context().add_class("card")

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
        self.textview.get_style_context().add_class("chat-textview")

        self.buffer = self.textview.get_buffer()

        self.tag_user = self.buffer.create_tag(
            "usuario", weight=700, foreground="#000000",
            pixels_above_lines=8, pixels_below_lines=3,
        )
        self.tag_assistant = self.buffer.create_tag(
            "asistente", left_margin=24,
            pixels_above_lines=3, pixels_below_lines=10,
        )
        self.tag_separator = self.buffer.create_tag(
            "separador", foreground="#aaaaaa",
        )
        self.tag_bold = self.buffer.create_tag("md_bold", weight=700)
        self.tag_italic = self.buffer.create_tag(
            "md_italic", style=Pango.Style.ITALIC,
        )
        self.tag_code = self.buffer.create_tag("md_code", background="#f0f0f0")
        self.tag_math = self.buffer.create_tag(
            "md_math", style=Pango.Style.ITALIC,
            foreground="#3a2a6a",
            pixels_above_lines=4, pixels_below_lines=4,
        )
        self.tag_matrix = self.buffer.create_tag(
            "md_matrix", foreground="#3a2a6a",
            pixels_above_lines=4, pixels_below_lines=4,
        )

        self._aplicar_zoom()

        scrolled.add(self.textview)
        chat_card.pack_start(scrolled, True, True, 10)
        main_box.pack_start(chat_card, True, True, 0)

        self.status = Gtk.Label(label="")
        self.status.set_halign(Gtk.Align.START)
        self.status.set_margin_start(6)
        self.status.get_style_context().add_class("status-label")
        main_box.pack_start(self.status, False, False, 0)

        bottom_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        bottom_box.set_margin_top(4)
        bottom_box.set_margin_bottom(4)

        self.provider_btn = Gtk.Button(label=self.current_provider_label)
        self.provider_btn.set_size_request(120, ELEMENT_HEIGHT)
        self.provider_btn.get_style_context().add_class("provider-btn")
        self.provider_btn.set_tooltip_text("Elegir proveedor")
        self.provider_btn.connect("clicked", self._toggle_provider_popover)
        bottom_box.pack_start(self.provider_btn, False, False, 0)

        self.entry = Gtk.Entry()
        self.entry.set_hexpand(True)
        self.entry.set_size_request(-1, ELEMENT_HEIGHT)
        self.entry.connect("activate", self.on_send)
        self.entry.get_style_context().add_class("rounded-entry")
        bottom_box.pack_start(self.entry, True, True, 0)

        self.btn_send = Gtk.Button(label="Enviar")
        self.btn_send.set_size_request(-1, ELEMENT_HEIGHT)
        self.btn_send.get_style_context().add_class("accent")
        self.btn_send.connect("clicked", self.on_send)
        bottom_box.pack_start(self.btn_send, False, False, 0)

        self.btn_mic = self._icon_button(
            "audio-input-microphone-symbolic", "🎤",
            "Grabar pregunta por voz",
        )
        self.btn_mic.set_size_request(ELEMENT_HEIGHT, ELEMENT_HEIGHT)
        self.btn_mic.get_style_context().add_class("icon-btn")
        self.btn_mic.connect("clicked", self.on_mic)
        bottom_box.pack_start(self.btn_mic, False, False, 0)

        self.btn_config = Gtk.Button(label="⚙")
        self.btn_config.set_relief(Gtk.ReliefStyle.NONE)
        self.btn_config.set_size_request(ELEMENT_HEIGHT, ELEMENT_HEIGHT)
        self.btn_config.get_style_context().add_class("icon-btn")
        self.btn_config.get_style_context().add_class("gear-char")
        self.btn_config.set_tooltip_text("Configuración")
        self.btn_config.connect("clicked", self._abrir_configuracion)
        bottom_box.pack_start(self.btn_config, False, False, 0)

        main_box.pack_start(bottom_box, False, False, 0)

        self._recargar_css()

        # Cargar Piper en segundo plano: la primera respuesta por voz no
        # paga el coste de cargar el modelo (~0.5–1.5 s en CPU).
        precargar_tts()

        # Precargar el STT (Parakeet int8 tarda ~3.5 s en cargar).
        threading.Thread(target=self._precargar_stt, daemon=True).start()

    def _precargar_stt(self) -> None:
        """Carga Parakeet en segundo plano para el primer turno de voz."""
        try:
            from ..voice.stt import obtener
            obtener()
        except Exception:
            pass

    def _icon_button(self, icon_name: str, fallback: str, tooltip: str) -> Gtk.Button:
        btn = Gtk.Button()
        btn.set_relief(Gtk.ReliefStyle.NONE)
        theme = Gtk.IconTheme.get_default()
        if theme.has_icon(icon_name):
            img = Gtk.Image.new_from_icon_name(icon_name, Gtk.IconSize.BUTTON)
            btn.set_image(img)
            btn.set_always_show_image(True)
        else:
            btn.set_label(fallback)
        btn.set_tooltip_text(tooltip)
        return btn

    # --- Popover del proveedor ---
    def _toggle_provider_popover(self, btn) -> None:
        if self._provider_popover is not None:
            self._provider_popover.popdown()
            self._provider_popover = None
            return

        popover = Gtk.Popover()
        popover.set_relative_to(btn)
        popover.set_position(Gtk.PositionType.BOTTOM)
        popover.get_style_context().add_class("provider-popover")

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        content.set_margin_top(6)
        content.set_margin_bottom(6)
        content.set_margin_start(6)
        content.set_margin_end(6)
        content.get_style_context().add_class("popover-content")

        for label, value in PROVIDER_OPTIONS:
            opt = Gtk.Button(label=label)
            opt.set_size_request(130, -1)
            opt.get_style_context().add_class("provider-option")
            opt.connect(
                "clicked", self._on_provider_opt_clicked, value, label, popover,
            )
            content.pack_start(opt, False, False, 0)

        popover.add(content)
        popover.connect("closed", self._on_provider_popover_closed)
        popover.show_all()
        popover.popup()
        self._provider_popover = popover

    def _on_provider_opt_clicked(self, btn, value: str, label: str, popover) -> None:
        self.current_provider = value
        self.current_provider_label = label
        self.provider_btn.set_label(label)
        popover.popdown()
        # Local/Auto pueden necesitar Ollama: calentarlo en segundo plano.
        if value in ("local", "auto"):
            threading.Thread(target=self._precargar_local, daemon=True).start()

    def _precargar_local(self) -> None:
        try:
            from ..providers.ollama import precalentar
            precalentar()
        except Exception:
            pass

    def _on_provider_popover_closed(self, popover) -> None:
        self._provider_popover = None

    # --- Zoom ---
    def _aplicar_zoom(self) -> None:
        size = max(9, int(BASE_FONT_SIZE * self.zoom))
        self.textview.override_font(
            Pango.FontDescription.from_string(f"{FUENTE_TEXTO} {size}"),
        )
        self.tag_math.set_property("font-desc", Pango.FontDescription.from_string(
            f"{FUENTE_MATH} {size}",
        ))
        self.tag_matrix.set_property("font-desc", Pango.FontDescription.from_string(
            f"{FUENTE_MONO} {size}",
        ))
        self.tag_code.set_property("font-desc", Pango.FontDescription.from_string(
            f"{FUENTE_MONO} {size}",
        ))

    def _abrir_configuracion(self, widget) -> None:
        if self._config_win is not None:
            self._config_win.present()
            return

        win = Gtk.Window(title="Configuración")
        win.set_transient_for(self)
        win.set_default_size(400, 340)
        win.set_position(Gtk.WindowPosition.CENTER_ON_PARENT)
        win.set_border_width(16)
        win.set_destroy_with_parent(True)
        win.connect("destroy", self._on_config_close)

        vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        win.add(vbox)

        titulo_zoom = Gtk.Label()
        titulo_zoom.set_markup("<b>Zoom del chat</b>")
        titulo_zoom.set_halign(Gtk.Align.START)
        vbox.pack_start(titulo_zoom, False, False, 0)

        adj = Gtk.Adjustment(
            value=self.zoom, lower=ZOOM_MIN, upper=ZOOM_MAX,
            step_increment=ZOOM_STEP, page_increment=ZOOM_STEP * 2, page_size=0,
        )
        scale = Gtk.Scale(orientation=Gtk.Orientation.HORIZONTAL, adjustment=adj)
        scale.set_digits(2)
        scale.set_draw_value(True)
        scale.set_value_pos(Gtk.PositionType.RIGHT)
        scale.connect("format-value", lambda s, v: f"{int(round(v * 100))}%")
        scale.connect("value-changed", self._on_zoom_changed)
        vbox.pack_start(scale, False, False, 0)

        btn_reset = Gtk.Button(label="Restablecer al 100%")
        btn_reset.connect("clicked", lambda w: scale.set_value(1.0))
        vbox.pack_start(btn_reset, False, False, 0)

        sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        vbox.pack_start(sep, False, False, 4)

        titulo_tema = Gtk.Label()
        titulo_tema.set_markup("<b>Tema de énfasis</b>")
        titulo_tema.set_halign(Gtk.Align.START)
        vbox.pack_start(titulo_tema, False, False, 0)

        swatch_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        swatch_row.set_margin_top(4)

        for nombre, clase in (("morado", "swatch-morado"),
                              ("pinky", "swatch-pinky")):
            sw = Gtk.Button()
            sw.get_style_context().add_class("swatch")
            sw.get_style_context().add_class(clase)
            sw.set_tooltip_text(f"Tema {nombre}")
            sw.set_size_request(36, 36)
            sw.connect("clicked", lambda w, n=nombre: self.cambiar_tema(n))
            swatch_row.pack_start(sw, False, False, 0)
            self._config_swatches[nombre] = sw

        vbox.pack_start(swatch_row, False, False, 0)

        win.show_all()
        self._config_win = win
        self._update_swatches()

    def _on_zoom_changed(self, scale) -> None:
        value = scale.get_value()
        rounded = round(value * 20) / 20
        if abs(rounded - value) > 1e-6:
            scale.set_value(rounded)
            return
        self.zoom = rounded
        self._aplicar_zoom()

    def _on_config_close(self, widget) -> None:
        self._config_win = None
        self._config_swatches = {}

    # --- Tema ---
    def cambiar_tema(self, nombre: str) -> None:
        if nombre not in TEMAS or nombre == self.accent:
            return
        self.accent = nombre
        self._recargar_css()
        self._update_swatches()

    def _update_swatches(self) -> None:
        for nombre, sw in self._config_swatches.items():
            ctx = sw.get_style_context()
            if nombre == self.accent:
                ctx.add_class("activo")
            else:
                ctx.remove_class("activo")

    def _recargar_css(self) -> None:
        t = TEMAS[self.accent]
        css = f"""
        window, .main-bg {{
            background-color: {t['fondo']};
        }}
        .card {{
            background-color: #ffffff;
            border-radius: 12px;
        }}
        .chat-textview {{
            background-color: #ffffff;
        }}
        .status-label {{
            color: #333333;
        }}
        button.accent {{
            background-image: none;
            background-color: {t['primario']};
            color: white;
            border: none;
            padding: 0 18px;
            border-radius: 8px;
        }}
        button.accent:hover {{
            background-color: {t['hover']};
        }}
        button.accent:disabled {{
            background-color: #cccccc;
            color: #ffffff;
        }}
        button.provider-btn {{
            background-image: none;
            background-color: {t['primario']};
            color: white;
            border: none;
            padding: 0 14px;
            border-radius: 8px;
        }}
        button.provider-btn:hover {{
            background-color: {t['hover']};
        }}
        button.icon-btn {{
            background-image: none;
            background-color: {t['primario']};
            color: white;
            border: none;
            padding: 0;
            margin: 0;
            border-radius: 8px;
            min-width: {ELEMENT_HEIGHT}px;
            min-height: {ELEMENT_HEIGHT}px;
        }}
        button.icon-btn:hover {{
            background-color: {t['hover']};
        }}
        button.icon-btn:disabled {{
            background-color: #cccccc;
        }}
        button.gear-char {{
            font-size: 20px;
            font-weight: normal;
            padding: 0;
        }}
        entry.rounded-entry {{
            background-image: none;
            background-color: #ffffff;
            border: 1px solid rgba(0,0,0,0.15);
            border-radius: 8px;
            padding: 0 12px;
            box-shadow: none;
        }}
        entry.rounded-entry:focus {{
            border-color: {t['primario']};
        }}
        popover.provider-popover {{
            background-color: transparent;
            border: none;
            box-shadow: none;
        }}
        .popover-content {{
            background-color: #ffffff;
            border-radius: 10px;
        }}
        button.provider-option {{
            background-image: none;
            background-color: {t['primario']};
            color: white;
            border: none;
            padding: 8px 14px;
            border-radius: 6px;
        }}
        button.provider-option:hover {{
            background-color: {t['hover']};
        }}
        scrollbar slider {{
            background-color: {t['primario']};
            min-width: 8px; min-height: 20px;
            border-radius: 4px;
        }}
        scrollbar slider:hover {{
            background-color: {t['hover']};
        }}
        button.swatch {{
            background-image: none;
            box-shadow: none;
            border: 2px solid transparent;
            border-radius: 18px;
            padding: 0;
            min-width: 36px;
            min-height: 36px;
            -gtk-icon-shadow: none;
        }}
        button.swatch.swatch-morado {{ background-color: #9c27b0; }}
        button.swatch.swatch-pinky {{ background-color: #d63384; }}
        button.swatch.activo {{ border-color: #333333; }}
        button.swatch:hover {{ border-color: #888888; }}
        """
        self.css.load_from_data(css.encode("utf-8"))

    # --- Envío ---
    def on_send(self, widget) -> None:
        if self.en_proceso or self.grabando:
            return
        prompt = self.entry.get_text().strip()
        if not prompt:
            return
        self.entry.set_text("")
        self._enviar_prompt(prompt, modo_voz=False)

    def _enviar_prompt(self, prompt: str, modo_voz: bool) -> None:
        if self.en_proceso:
            return
        # Un turno nuevo interrumpe el audio del anterior.
        try:
            detener_tts()
        except Exception:
            pass
        self._cancelar_tts()

        provider = self.current_provider
        prefijo = "🎤 Tú:" if modo_voz else "Tú:"
        self._append(f"{prefijo} {prompt}\n", self.tag_user)
        self._append("─" * 60 + "\n", self.tag_separator)
        self.historial.append({"role": "user", "content": prompt})

        self.en_proceso = True
        self.btn_send.set_sensitive(False)
        self.btn_mic.set_sensitive(False)
        self.status.set_markup("<i>Pensando...</i>")

        # En modo voz el TTS consume los tokens y empieza a hablar con la
        # primera frase, sin esperar la respuesta completa.
        self._tts_stream = TTSStream() if modo_voz else None

        # Groq, Local y Auto emiten tokens (Auto cae a local si Groq falla).
        # El agente sigue siendo no-streaming porque planifica herramientas.
        if provider != "agente":
            self._iniciar_stream_respuesta()

        threading.Thread(
            target=self._consultar,
            args=(provider, modo_voz),
            daemon=True,
        ).start()

    def _contexto(self) -> list[dict]:
        """Últimos mensajes que se envían al modelo.

        La UI conserva todo el hilo visual; al modelo solo le mandamos una
        ventana corta para reducir el prefill (y con ello el TTFT).
        """
        msgs = self.historial[-MAX_CONTEXTO_MENSAJES:]
        while msgs and msgs[0].get("role") != "user":
            msgs.pop(0)
        return msgs

    def _consultar(self, provider: str, modo_voz: bool) -> None:
        contexto = self._contexto()
        t0 = time.time()
        primer = None
        try:
            if provider == "agente":
                respuesta = run_agent(messages=contexto)
                GLib.idle_add(self._mostrar_respuesta, respuesta, modo_voz)
                return

            # groq, local y auto: streaming de tokens.
            buffer: list[str] = []
            try:
                for token in ask_stream(messages=contexto, provider=provider):
                    if primer is None and _DEBUG_TIEMPOS:
                        primer = time.time() - t0
                        print(f"[tiempos] primer token: {primer:.2f}s")
                    buffer.append(token)
                    GLib.idle_add(self._append_token, token)
                    if self._tts_stream is not None:
                        self._tts_stream.alimentar(token)
            except Exception as e:
                GLib.idle_add(self._on_stream_error, e)
                return

            if _DEBUG_TIEMPOS:
                print(f"[tiempos] respuesta completa: {time.time()-t0:.2f}s")
            respuesta = "".join(buffer)
            GLib.idle_add(self._finalizar_stream, respuesta, modo_voz)
        except Exception as e:
            GLib.idle_add(self._mostrar_error, e)

    def _mostrar_respuesta(self, respuesta: str, modo_voz: bool = False) -> None:
        self.ultima_respuesta = respuesta
        self.historial.append({"role": "assistant", "content": respuesta})
        self._trim_historial()
        self._append("Madison: ", self.tag_assistant)
        self._append_markdown(respuesta, self.tag_assistant)
        self._append("\n\n", self.tag_assistant)
        self._finalizar()
        if modo_voz and self._tts_stream is not None:
            ts = self._tts_stream
            self._tts_stream = None
            try:
                ts.alimentar(respuesta)
                ts.cerrar()
            except Exception:
                pass

    def _mostrar_error(self, e: Exception) -> None:
        self._cancelar_tts()
        self._append(f"[Error] {type(e).__name__}: {e}\n\n", self.tag_assistant)
        self._finalizar()

    def _cancelar_tts(self) -> None:
        if self._tts_stream is not None:
            try:
                self._tts_stream.cancelar()
            except Exception:
                pass
            self._tts_stream = None

    def _finalizar(self) -> None:
        self.en_proceso = False
        self.btn_send.set_sensitive(True)
        self.btn_mic.set_sensitive(True)
        self.status.set_markup("<i></i>")

    # --- Streaming ---
    def _iniciar_stream_respuesta(self) -> None:
        """Prepara el buffer para el streaming del LLM."""
        self._append("Madison: ", self.tag_assistant)
        end = self.buffer.get_end_iter()
        self._stream_start_mark = self.buffer.create_mark(
            None, end, left_gravity=True,
        )
        self._stream_texto = ""

    def _append_token(self, token: str) -> None:
        """Añade un token al buffer durante el streaming."""
        if not self._stream_texto:
            self.status.set_markup("<i>Escribiendo...</i>")
        self._stream_texto += token
        self.buffer.insert_with_tags(
            self.buffer.get_end_iter(), token, self.tag_assistant,
        )
        self._scroll_to_end()

    def _finalizar_stream(self, respuesta: str, modo_voz: bool) -> None:
        """Reemplaza el texto plano del stream por markdown formateado."""
        if self._stream_start_mark is not None:
            start_iter = self.buffer.get_iter_at_mark(self._stream_start_mark)
            end_iter = self.buffer.get_end_iter()
            self.buffer.delete(start_iter, end_iter)
            self.buffer.delete_mark(self._stream_start_mark)
            self._stream_start_mark = None
        self._stream_texto = ""

        self._append_markdown(respuesta, self.tag_assistant)
        self._append("\n\n", self.tag_assistant)

        self.ultima_respuesta = respuesta
        self.historial.append({"role": "assistant", "content": respuesta})
        self._trim_historial()
        self._finalizar()

        if modo_voz and self._tts_stream is not None:
            ts = self._tts_stream
            self._tts_stream = None
            # Ya recibió los tokens durante el stream: vaciar lo pendiente.
            ts.cerrar()

    def _on_stream_error(self, e: Exception) -> None:
        """Maneja un error durante el streaming."""
        if self._stream_start_mark is not None:
            self.buffer.delete_mark(self._stream_start_mark)
            self._stream_start_mark = None
        self._stream_texto = ""
        self._mostrar_error(e)

    # --- Micrófono / STT ---
    def on_mic(self, widget) -> None:
        if self.en_proceso or self.grabando:
            return
        # Barge-in: callar a Madison antes de abrir el micrófono, para no
        # grabar su propia voz.
        try:
            detener_tts()
        except Exception:
            pass
        self._cancelar_tts()
        self.grabando = True
        self.btn_mic.set_sensitive(False)
        self.btn_send.set_sensitive(False)
        self.status.set_markup("<i>🎤 Escuchando... habla ahora</i>")

        threading.Thread(target=self._grabar_y_transcribir, daemon=True).start()

    def _grabar_y_transcribir(self) -> None:
        try:
            from ..voice.stt import obtener
            if self._stt is None:
                self._stt = obtener()
            texto = self._stt.escuchar(
                on_parcial=lambda t: GLib.idle_add(self._on_parcial, t),
                on_fin_voz=lambda: GLib.idle_add(self._on_fin_voz),
            )
            GLib.idle_add(self._on_transcripcion, texto)
        except Exception as e:
            GLib.idle_add(self._on_stt_error, e)

    def _on_fin_voz(self) -> None:
        self._t_fin_voz = time.time()
        self.status.set_markup("<i>🧠 Transcribiendo...</i>")

    def _on_parcial(self, texto: str) -> None:
        if texto:
            self.status.set_markup(f"<i>🎤 {texto}</i>")

    def _on_transcripcion(self, texto: str) -> None:
        self.grabando = False
        self.btn_mic.set_sensitive(True)
        self.btn_send.set_sensitive(True)
        self.status.set_markup("<i></i>")
        if _DEBUG_TIEMPOS and self._t_fin_voz:
            print(f"[tiempos] STT tras callar: {time.time()-self._t_fin_voz:.2f}s")
        if not texto.strip():
            self._append(
                "🎤 [Sistema] No se detectó voz. Intenta de nuevo.\n\n",
                self.tag_assistant,
            )
            return
        self._enviar_prompt(texto, modo_voz=True)

    def _on_stt_error(self, e: Exception) -> None:
        self.grabando = False
        self.btn_mic.set_sensitive(True)
        self.btn_send.set_sensitive(True)
        self.status.set_markup("<i></i>")
        self._append(f"[STT] {type(e).__name__}: {e}\n\n", self.tag_assistant)

    # --- Render ---
    def _append(self, text: str, tag) -> None:
        self.buffer.insert_with_tags(self.buffer.get_end_iter(), text, tag)
        self._scroll_to_end()

    def _append_markdown(self, text: str, base_tag) -> None:
        pattern = re.compile(
            r"(\$\$.+?\$\$|\$[^$\n]+?\$|\*\*.+?\*\*|\*[^*]+?\*|`[^`]+?`)",
            re.DOTALL,
        )
        pos = 0
        for match in pattern.finditer(text):
            if match.start() > pos:
                self._insertar_con_latex(text[pos:match.start()], base_tag)
            token = match.group(0)
            if token.startswith("$$"):
                self._insertar_math(latex_a_unicode(token[2:-2].strip()))
            elif token.startswith("$"):
                self._insertar_math(latex_a_unicode(token[1:-1].strip()))
            elif token.startswith("**"):
                self.buffer.insert_with_tags(
                    self.buffer.get_end_iter(), token[2:-2],
                    base_tag, self.tag_bold,
                )
            elif token.startswith("`"):
                self.buffer.insert_with_tags(
                    self.buffer.get_end_iter(), token[1:-1],
                    base_tag, self.tag_code,
                )
            elif token.startswith("*"):
                self.buffer.insert_with_tags(
                    self.buffer.get_end_iter(), token[1:-1],
                    base_tag, self.tag_italic,
                )
            pos = match.end()
        if pos < len(text):
            self._insertar_con_latex(text[pos:], base_tag)
        self._scroll_to_end()

    def _insertar_con_latex(self, texto: str, base_tag) -> None:
        if not texto:
            return
        if not contiene_latex(texto):
            self.buffer.insert_with_tags(
                self.buffer.get_end_iter(), texto, base_tag,
            )
            return
        for linea in texto.split("\n"):
            if contiene_latex(linea):
                self._insertar_math(latex_a_unicode(linea), nueva_linea=True)
            else:
                self.buffer.insert_with_tags(
                    self.buffer.get_end_iter(), linea + "\n", base_tag,
                )

    def _insertar_math(self, texto_renderizado: str, nueva_linea: bool = False) -> None:
        tag = self.tag_matrix if "\n" in texto_renderizado else self.tag_math
        sufijo = "\n" if nueva_linea or "\n" in texto_renderizado else ""
        self.buffer.insert_with_tags(
            self.buffer.get_end_iter(), texto_renderizado + sufijo, tag,
        )

    def _scroll_to_end(self) -> bool:
        self.textview.scroll_to_iter(
            self.buffer.get_end_iter(), 0.0, False, 0.0, 0.0,
        )
        return False

    def _trim_historial(self) -> None:
        if len(self.historial) <= MAX_HISTORIAL_MENSAJES:
            return
        self.historial = self.historial[-MAX_HISTORIAL_MENSAJES:]
        while self.historial and self.historial[0]["role"] != "user":
            self.historial.pop(0)


def main() -> None:
    win = MadisonApp()
    win.connect("destroy", Gtk.main_quit)
    win.show_all()
    Gtk.main()


if __name__ == "__main__":
    main()

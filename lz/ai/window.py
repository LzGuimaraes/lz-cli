"""Assistente GTK com revisão do conteúdo e envio em segundo plano."""

import json
from queue import Empty, SimpleQueue

from ..core import LzError
from ..ui_base import (Gdk, GLib, Gtk, action, attach_style, confirm, in_background, label,
                       textview, vertical)
from . import PROVIDERS, service
from .cli import augment
from .credentials import KEYED, credential
from .transport import Cancellation, ProviderError

TASK_LABELS = {"chat": "Conversar", "explain": "Explicar texto, código ou erro", "translate": "Traduzir",
               "doctor": "Diagnosticar sistema", "find": "Buscar arquivos", "fix": "Sugerir correção",
               "optimize": "Sugerir otimização", "review": "Revisar código ou logs", "security": "Revisão defensiva"}


def combo(entries):
    widget = Gtk.ComboBoxText()
    for identity, text in entries.items():
        widget.append(identity, text)
    return widget


def field(title, widget, mnemonic=None):
    box = vertical(4)
    caption = Gtk.Label.new_with_mnemonic(title)
    caption.set_xalign(0)
    caption.set_mnemonic_widget(mnemonic or widget)
    box.pack_start(caption, False, False, 0)
    box.pack_start(widget, False, False, 0)
    return box


def buffer_text(buffer):
    return buffer.get_text(buffer.get_start_iter(), buffer.get_end_iter(), False)


class Settings(Gtk.Box):
    def __init__(self, owner):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.owner = owner
        self.prefs = service.settings()
        self.status = label("", "feedback", True)
        self.provider = combo(PROVIDERS)
        self.provider.connect("changed", self.select)
        self.model = Gtk.Entry(placeholder_text="Identificador do modelo")
        self.models = Gtk.ComboBoxText()
        self.models.set_no_show_all(True)
        self.models.connect("changed", self.choose_model)
        choices = Gtk.Box(spacing=8)
        choices.pack_start(field("_Provedor ativo", self.provider), True, True, 0)
        choices.pack_start(field("_Modelo", self.model), True, True, 0)
        self.pack_start(choices, False, False, 0)
        self.pack_start(self.models, False, False, 0)
        self.enabled = self.checkbox("Ativar Lz Intelligence", "enabled")
        self.local = self.checkbox("Permitir somente o Ollama local", "local_only")
        self.strict = self.checkbox("Exigir retenção zero no roteamento do OpenRouter", "strict_router")
        self.history = self.checkbox("Salvar histórico de conversas localmente", "history")
        actions = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, min_children_per_line=1,
                              max_children_per_line=4, row_spacing=6, column_spacing=6)
        self.key_button = action("Configurar chave…", self.set_key, owner)
        self.test_button = action("Testar conexão e listar modelos…", self.check, owner)
        for button in (action("Salvar", self.apply, owner, suggested=True), self.key_button, self.test_button):
            actions.add(button)
        self.pack_start(actions, False, False, 0)
        self.pack_start(self.status, False, False, 0)
        self.provider.set_active_id(self.prefs["provider"])

    def checkbox(self, title, key):
        button = Gtk.CheckButton(label=title, active=self.prefs[key])
        self.pack_start(button, False, False, 0)
        return button

    def select(self, widget):
        provider = widget.get_active_id()
        self.models.hide()
        self.model.set_text(self.prefs["models"].get(provider, ""))
        self.key_button.set_sensitive(provider in KEYED)
        self.status.set_text("A conexão será verificada quando solicitada.")

    def choose_model(self, widget):
        if value := widget.get_active_id():
            self.model.set_text(value)

    def apply(self):
        provider = self.provider.get_active_id()
        updated = {**self.prefs, "provider": provider,
                   "enabled": self.enabled.get_active(), "local_only": self.local.get_active(),
                   "strict_router": self.strict.get_active(), "history": self.history.get_active(),
                   "models": {**self.prefs["models"], provider: service.model_id(self.model.get_text().strip())}}
        service.save(updated)
        self.prefs = updated
        self.status.set_text("Preferências salvas.")

    def set_key(self):
        provider = self.provider.get_active_id()
        dialog = Gtk.Dialog(title="Chave da API · " + PROVIDERS[provider], transient_for=self.owner, modal=True)
        dialog.add_button("Cancelar", Gtk.ResponseType.CANCEL)
        dialog.add_button("Remover chave", Gtk.ResponseType.REJECT)
        dialog.add_button("Salvar no chaveiro", Gtk.ResponseType.OK)
        entry = Gtk.Entry(visibility=False, activates_default=True, width_chars=32)
        box = field("_Chave da API", entry)
        box.set_border_width(16)
        dialog.get_content_area().add(box)
        dialog.set_default_response(Gtk.ResponseType.OK)
        dialog.show_all()
        response = dialog.run()
        value = entry.get_text()
        entry.set_text("")
        dialog.destroy()
        if response == Gtk.ResponseType.OK:
            in_background(self.owner, lambda: credential(provider, "store", value),
                          lambda _: self.status.set_text("Chave guardada no chaveiro."))
        elif response == Gtk.ResponseType.REJECT and confirm(self.owner, "Remover a chave deste provedor?"):
            in_background(self.owner, lambda: credential(provider, "clear"),
                          lambda _: self.status.set_text("Chave removida."))

    def check(self):
        provider = self.provider.get_active_id()
        service.require_provider(provider)
        if provider in KEYED and not confirm(self.owner, "Consultar o catálogo de " + PROVIDERS[provider] + "?",
                                             "A consulta utiliza a chave do chaveiro e envia um pedido sem mensagens."):
            return
        self.test_button.set_sensitive(False)
        self.status.set_text("Verificando conexão…")

        def work():
            try:
                return service.models(provider)
            except LzError as exc:
                return {"status": str(exc), "models": [], "limits": getattr(exc, "limits", {})}

        def done(data):
            self.test_button.set_sensitive(True)
            if self.provider.get_active_id() != provider:
                return
            self.models.remove_all()
            for row in data["models"]:
                identity = row["id"]
                tags = " · gratuito" if row.get("free") else ""
                if row.get("prices_usd"):
                    tags += " · " + json.dumps(row["prices_usd"], ensure_ascii=True) + " US$"
                elif row.get("size_bytes"):
                    tags += f" · {row['size_bytes'] / 1024 ** 3:.1f} GiB"
                self.models.append(identity, service.safe_text(identity + tags))
            self.models.set_visible(bool(data["models"]))
            text = data["status"]
            if provider == "ollama" and not data["models"]:
                text += " · Modelos pequenos sugeridos: " + ", ".join(service.http_providers.LOCAL_RECOMMENDATIONS)
            if data["limits"]:
                text += "\n" + json.dumps(data["limits"], ensure_ascii=True)
            self.status.set_text(text)
        in_background(self.owner, work, done)


class Assistant(Gtk.Window):
    def __init__(self):
        super().__init__(title="Lz Intelligence", default_width=640, default_height=610)
        self.get_style_context().add_class("lz")
        self.get_style_context().add_class("lz-tool")
        self.prefs = service.settings()
        self.rows = service.history() if self.prefs["history"] else []
        self.cancel = None
        self.closed = False
        self.poll_id = 0
        header = Gtk.HeaderBar(title="Lz Intelligence", show_close_button=True)
        header.pack_end(action("Configurações", self.configure, self))
        self.set_titlebar(header)
        content = vertical(10, 16)
        filters = Gtk.Box(spacing=8)
        self.provider = combo(PROVIDERS)
        self.provider.set_active_id(self.prefs["provider"])
        self.provider.connect("changed", lambda *_: self.refresh())
        self.task = combo(TASK_LABELS)
        self.task.set_active_id("chat")
        filters.pack_start(field("_Provedor", self.provider), True, True, 0)
        filters.pack_start(field("_Ação", self.task), True, True, 0)
        content.pack_start(filters, False, False, 0)
        self.transcript_scroll, _ = textview()
        self.transcript = self.transcript_scroll.get_child()
        self.transcript.set_monospace(False)
        self.transcript.get_accessible().set_name("Conversa")
        content.pack_start(self.transcript_scroll, True, True, 0)
        self.transcript_scroll.get_style_context().add_class("intelligence-text")
        input_scroll, _ = textview(editable=True)
        self.editor = input_scroll.get_child()
        input_scroll.set_min_content_height(94)
        self.editor.set_monospace(False)
        self.editor.set_accepts_tab(False)
        self.editor.get_accessible().set_name("Mensagem")
        content.pack_start(field("_Mensagem", input_scroll, self.editor), False, False, 0)
        input_scroll.get_style_context().add_class("intelligence-text")
        self.editor.connect("key-press-event", self.key_press)
        self.info = label("", "feedback", True)
        content.pack_start(self.info, False, False, 0)
        buttons = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, min_children_per_line=1,
                              max_children_per_line=4, column_spacing=6, row_spacing=6)
        self.send_button = action("Revisar envio…", self.request, self, suggested=True)
        self.cancel_button = action("Cancelar consulta", self.abort, self)
        self.clear_button = action("Nova conversa", self.clear, self)
        self.selection_button = action("Usar seleção", self.selection, self)
        for button in (self.send_button, self.cancel_button, self.selection_button, self.clear_button):
            buttons.add(button)
        content.pack_start(buttons, False, False, 0)
        self.add(content)
        self.connect("destroy", self.close)
        self.redraw()
        self.refresh()
        self.editor.grab_focus()

    def redraw(self):
        self.transcript.get_buffer().set_text("\n\n".join(
            ("Você" if row["role"] == "user" else "Lz Intelligence") + "\n" + service.safe_text(row["content"])
            for row in self.rows
        ) or "As respostas aparecem aqui.")

    def refresh(self):
        provider = self.provider.get_active_id()
        allowed = self.prefs["enabled"] and (not self.prefs["local_only"] or provider == "ollama")
        model = self.prefs["models"].get(provider)
        self.send_button.set_sensitive(allowed and self.cancel is None)
        self.cancel_button.set_sensitive(self.cancel is not None)
        self.clear_button.set_sensitive(self.cancel is None)
        self.selection_button.set_sensitive(self.cancel is None)
        self.editor.set_editable(self.cancel is None)
        if not self.prefs["enabled"]:
            self.info.set_text("Assistente desativado. Ative em Configurações.")
        elif not allowed:
            self.info.set_text("O modo somente local está ativo. Selecione Ollama.")
        elif self.cancel is None:
            self.info.set_text(model or ("Modelo padrão da conta" if provider == "codex" else "Selecione um modelo em Configurações."))

    def configure(self):
        dialog = Gtk.Dialog(title="Configurações · Lz Intelligence", transient_for=self, modal=True)
        dialog.set_default_size(590, 330)
        dialog.add_button("Fechar", Gtk.ResponseType.CLOSE)
        panel = Settings(dialog)
        panel.set_border_width(16)
        dialog.get_content_area().add(panel)
        dialog.show_all()
        dialog.run()
        dialog.destroy()
        self.prefs = service.settings()
        self.provider.set_active_id(self.prefs["provider"])
        self.refresh()

    def key_press(self, _, event):
        if event.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter) and event.state & Gdk.ModifierType.CONTROL_MASK:
            self.send_button.clicked() if self.send_button.get_sensitive() else None
            return True
        return False

    def selection(self):
        clipboard = Gtk.Clipboard.get(Gdk.SELECTION_PRIMARY)
        def receive(_, text, *_args):
            if self.closed:
                return
            if text:
                self.editor.get_buffer().set_text(text[:service.MAX_INPUT])
            else:
                self.info.set_text("Nenhuma seleção acessível. Cole o trecho na mensagem.")
        clipboard.request_text(receive, None)

    def clear(self):
        if self.rows and not confirm(self, "Iniciar outra conversa e limpar o histórico aberto?"):
            return
        self.rows = []
        service.HISTORY.unlink(missing_ok=True)
        self.editor.get_buffer().set_text("")
        self.redraw()
        self.refresh()

    def request(self):
        if self.cancel is not None:
            return
        provider, task = self.provider.get_active_id(), self.task.get_active_id()
        text = buffer_text(self.editor.get_buffer())
        model = self.prefs["models"].get(provider, "")
        prior = tuple(self.rows[-20:]) if task == "chat" else ()
        paid = provider == "openrouter" and bool(model) and not model.endswith(":free")
        self.send_button.set_sensitive(False)
        self.info.set_text("Preparando prévia…")

        def build():
            try:
                content = augment(task, text)
                return service.prepare(task, content, provider=provider, model=model,
                                       prior=prior, allow_paid=paid)
            except (LzError, OSError) as exc:
                return exc

        def ready(result):
            if self.closed:
                return
            self.refresh()
            if isinstance(result, Exception):
                self.info.set_text(str(result))
            elif self.review(result):
                self.start(result)
        in_background(self, build, ready)

    def review(self, query):
        dialog = Gtk.Dialog(title="Revisar envio · " + PROVIDERS[query.provider], transient_for=self, modal=True)
        dialog.set_default_size(580, 410)
        dialog.add_button("Voltar", Gtk.ResponseType.CANCEL)
        dialog.add_button("Autorizar cobrança e enviar" if query.allow_paid else "Autorizar envio", Gtk.ResponseType.OK)
        dialog.set_default_response(Gtk.ResponseType.CANCEL)
        scroll, _ = textview(query.preview())
        dialog.get_content_area().pack_start(scroll, True, True, 8)
        dialog.show_all()
        approved = dialog.run() == Gtk.ResponseType.OK
        dialog.destroy()
        return approved

    def start(self, query):
        cancel = self.cancel = Cancellation()
        self.refresh()
        self.info.set_text("Aguardando resposta…")
        inbox = SimpleQueue()
        buffer = self.transcript.get_buffer()
        entry = query.messages[-1]
        if not self.rows:
            buffer.set_text("")
        buffer.insert(buffer.get_end_iter(), "\n\nVocê\n" + service.safe_text(entry["content"]) + "\n\nLz Intelligence\n")

        def work():
            try:
                return service.send(query, approved=True, cancel=cancel,
                                    on_text=lambda chunk: inbox.put(chunk))
            except (ProviderError, LzError) as exc:
                return exc

        def drain():
            while True:
                try:
                    chunk = inbox.get_nowait()
                except Empty:
                    break
                buffer.insert(buffer.get_end_iter(), chunk)
            adjustment = self.transcript_scroll.get_vadjustment()
            adjustment.set_value(adjustment.get_upper())
            return True

        def done(result):
            if self.closed:
                return
            self.cancel = None
            GLib.source_remove(self.poll_id)
            self.poll_id = 0
            drain()
            self.refresh()
            if isinstance(result, Exception):
                quota = getattr(result, "limits", {})
                self.info.set_text(str(result) + (" · " + json.dumps(quota) if quota else ""))
                self.redraw()
                return
            self.rows.extend((entry, {"role": "assistant", "content": result["text"]}))
            self.rows = self.rows[-20:]
            self.editor.get_buffer().set_text("")
            usage = {**result["usage"], **result["limits"]}
            self.info.set_text(json.dumps(usage, ensure_ascii=True) if usage else "Resposta concluída.")
            try:
                service.remember(self.rows)
            except (LzError, OSError):
                self.info.set_text("Resposta concluída. Não foi possível gravar o histórico local.")
        self.poll_id = GLib.timeout_add(50, drain)
        in_background(self, work, done)

    def abort(self):
        if self.cancel:
            self.cancel.cancel()
            self.info.set_text("Cancelando consulta…")

    def close(self, *_):
        self.closed = True
        self.abort()
        if self.poll_id:
            GLib.source_remove(self.poll_id)
        if Gtk.main_level():
            Gtk.main_quit()


def show():
    attach_style()
    window = Assistant()
    window.show_all()
    Gtk.main()

"""Central de comandos GTK, com busca local por categoria."""

from dataclasses import dataclass
from pathlib import Path
from threading import Thread

from . import clipboard, search, system
from .core import LzError, audit, config, launch
from .ui_base import Gdk, Gio, GLib, Gtk, attach_style, confirm, guard, label, message, vertical


@dataclass
class Result:
    title: str
    subtitle: str
    icon: str
    invoke: object
    keep_open: bool = False


PANELS = {
    "Monitores": "display", "Som": "sound", "Teclado e atalhos": "keyboard",
    "Rede": "network", "Bluetooth": "bluetooth", "Energia": "power",
    "Aparência": "appearance", "Notificações": "notifications", "Sobre o sistema": "info-overview",
}
PROFILES = {"Desenvolvimento": "development", "Estudo": "study", "Jogos": "gaming", "Noturno": "night"}


class Launcher(Gtk.Window):
    def __init__(self):
        super().__init__(title="Central de comandos Lz")
        self.set_decorated(False)
        self.set_skip_taskbar_hint(True)
        self.set_keep_above(True)
        self.set_type_hint(Gdk.WindowTypeHint.DIALOG)
        self.set_default_size(620, 500)
        self.set_position(Gtk.WindowPosition.CENTER_ALWAYS)
        self.get_style_context().add_class("lz")
        self.apps = sorted((app for app in Gio.AppInfo.get_all() if app.should_show() and app.get_id()),
                           key=lambda item: item.get_display_name().casefold())
        self.sequence = 0
        self.pending = 0
        self.active_xid = None
        try:
            from .windows import Desktop
            self.active_xid = Desktop().active().get_xid()
        except LzError:
            pass
        content = vertical(10, 14)
        self.entry = Gtk.Entry(placeholder_text="Buscar ou executar…")
        self.entry.get_accessible().set_name("Buscar ou executar")
        self.entry.get_style_context().add_class("launcher-entry")
        self.entry.set_icon_from_icon_name(Gtk.EntryIconPosition.PRIMARY, "system-search-symbolic")
        self.entry.set_icon_activatable(Gtk.EntryIconPosition.PRIMARY, False)
        content.pack_start(self.entry, False, False, 0)
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.rows = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE, activate_on_single_click=True)
        self.rows.get_style_context().add_class("result-list")
        scroll.add(self.rows)
        content.pack_start(scroll, True, True, 0)
        self.hint = label("↑ ↓  Navegar     Enter  Abrir     Esc  Fechar", "muted")
        content.pack_end(self.hint, False, False, 0)
        self.add(content)
        self.connect("key-press-event", self.on_key)
        self.connect("destroy", lambda *_: Gtk.main_quit() if Gtk.main_level() else None)
        self.entry.connect("changed", self.updated)
        self.entry.connect("activate", lambda *_: self.activate_selected())
        self.rows.connect("row-activated", lambda _, row: self.execute(row.result))
        self.render(self.quick())

    def builtin(self, *args):
        from .cli import executable
        launch([executable(), *args])

    def quick(self):
        return [
            Result("Aplicativos", "Digite o nome de um aplicativo", "view-app-grid-symbolic",
                   lambda: self.entry.set_text("app: "), True),
            Result("Arquivos e pastas", "Pesquisar Documentos, Downloads e projetos", "folder-symbolic",
                   lambda: self.entry.set_text("arquivo: "), True),
            Result("Conteúdo de arquivos", "Pesquisar texto em pastas de trabalho", "system-search-symbolic",
                   lambda: self.entry.set_text("conteúdo: "), True),
            Result("Calculadora", "Use = seguido de uma expressão", "accessories-calculator-symbolic",
                   lambda: self.entry.set_text("= "), True),
            Result("Área de transferência", "Abrir o histórico local", "edit-paste-symbolic",
                   lambda: self.entry.set_text("clip: "), True),
            Result("Perfis", "Desenvolvimento, estudo, jogos e modo noturno", "preferences-system-symbolic",
                   lambda: self.entry.set_text("perfil: "), True),
            Result("Controle do Lz", "Métricas, ferramentas e configurações", "utilities-system-monitor-symbolic",
                   lambda: self.builtin("gui")),
            Result("Recorte de tela", "Capturar uma região", "camera-photo-symbolic", lambda: self.builtin("capture")),
        ]

    def render(self, results):
        if not self.get_visible() and self.sequence:
            return
        for child in self.rows.get_children():
            self.rows.remove(child)
        for result in results:
            row = Gtk.ListBoxRow()
            row.result = result
            box = Gtk.Box(spacing=10)
            icon = Gtk.Image.new_from_icon_name(result.icon, Gtk.IconSize.MENU)
            icon.get_style_context().add_class("result-icon")
            box.pack_start(icon, False, False, 3)
            text = vertical(2)
            text.pack_start(label(result.title), False, False, 0)
            text.pack_start(label(result.subtitle, "muted"), False, False, 0)
            box.pack_start(text, True, True, 0)
            row.add(box)
            self.rows.add(row)
        self.rows.show_all()
        first = self.rows.get_row_at_index(0)
        if first:
            self.rows.select_row(first)
        self.hint.set_text("↑ ↓  Navegar     Enter  Abrir     Esc  Fechar" if results else "Nenhum resultado.")

    def updated(self, entry):
        self.sequence += 1
        serial = self.sequence
        if self.pending:
            GLib.source_remove(self.pending)
        def start():
            self.pending = 0
            self.find(entry.get_text().strip(), serial)
            return False
        self.pending = GLib.timeout_add(110, start)

    def find(self, query, serial):
        if not query:
            self.render(self.quick())
            return
        prefix, separator, term = query.partition(":")
        mode, term = (search.normalize(prefix), term.strip()) if separator else ("", query)
        if query.startswith("=") or mode in {"calc", "calcular"}:
            expression = query[1:] if query.startswith("=") else term
            try:
                result = search.calculate(expression)
                self.render([Result(result, "Enter para copiar", "accessories-calculator-symbolic",
                                    lambda: clipboard.copy_text(result))])
            except LzError as exc:
                self.render([])
                self.hint.set_text(str(exc))
            return
        prefs = config()
        results = []
        if mode in {"", "app", "apps"}:
            for app in self.apps:
                if search.matches(term, app.get_display_name()):
                    results.append(Result(app.get_display_name(), "Aplicativo", "application-x-executable-symbolic",
                                          lambda app=app: app.launch([], None)))
                    if len(results) >= 12:
                        break
        if mode in {"", "config", "configuracao"}:
            results += [
                Result(name, "Configurações do GNOME", "preferences-system-symbolic",
                       lambda panel=panel: launch(["gnome-control-center", panel]))
                for name, panel in PANELS.items() if search.matches(term, name)
            ]
        if mode in {"", "projeto"}:
            for project in prefs["projects"]:
                if isinstance(project, dict) and search.matches(term, project.get("name", "")):
                    path = Path(project["path"]).expanduser()
                    if path.is_dir():
                        results.append(Result(project["name"], str(path), "folder-development-symbolic",
                                              lambda path=path: launch(["code", str(path)])))
        if mode in {"", "comando", "cmd"}:
            for name, argv in prefs["commands"].items():
                if search.matches(term, name):
                    results.append(Result(name, "Comando personalizado", "utilities-terminal-symbolic",
                                          lambda name=name, argv=argv: self.custom(name, argv), True))
        if mode in {"", "perfil"}:
            results += [Result(name, "Ativar perfil", "preferences-system-symbolic",
                               lambda profile=profile: self.profile(profile), True)
                        for name, profile in PROFILES.items() if search.matches(term, name)]
        if mode in {"clip", "clipboard"}:
            results += [
                Result(entry["preview"], "Fixado" if entry["pinned"] else "Histórico do clipboard",
                       "edit-paste-symbolic", lambda identity=entry["id"]: clipboard.copy_item(identity))
                for entry in clipboard.search(term)
            ]
        if mode in {"janela", "layout"}:
            for count in (2, 3, 4):
                if not term or str(count) in term:
                    results.append(Result(f"Organizar {count} janelas", "Monitor do ponteiro", "view-grid-symbolic",
                                          lambda count=count: self.builtin("window", "tile", str(count))))
            for name, operation in (("Centralizar", "center"), ("Sempre visível", "above"), ("Flutuante", "pip")):
                if not term or search.matches(term, name):
                    args = ("--xid", str(self.active_xid)) if self.active_xid else ()
                    results.append(Result(name, "Janela que estava em foco", "window-restore-symbolic",
                                          lambda op=operation, args=args: self.builtin("window", op, *args)))
        self.render(results)
        if mode in {"processo", "processos"}:
            self.lookup_processes(term, serial)
        if mode in {"", "arquivo", "pasta", "conteudo"} and len(term) >= 2:
            def lookup():
                if mode == "conteudo":
                    from .smartsearch import scan
                    paths = [Path(item["path"]) for item in scan(term, content=True, limit=14, seconds=.5)["results"]]
                else:
                    paths = search.files(term, limit=14)
                found = [Result(path.name, str(path.parent), "folder-symbolic" if path.is_dir()
                                else "text-x-generic-symbolic", lambda path=path: launch(["xdg-open", str(path)]))
                         for path in paths]
                GLib.idle_add(self.complete, serial, results + found)
            Thread(target=lookup, daemon=True).start()

    def lookup_processes(self, term, serial):
        def load():
            import os
            import pwd
            owner = pwd.getpwuid(os.getuid()).pw_name
            entries = [entry for entry in system.processes() if entry["username"] == owner
                       and search.matches(term, f"{entry['name']} {entry['pid']}")]
            mapped = [Result(entry["name"], f"PID {entry['pid']} · CPU {entry['cpu']:g}%",
                             "utilities-system-monitor-symbolic",
                             lambda entry=entry: self.stop(entry), True) for entry in entries[:30]]
            GLib.idle_add(self.complete, serial, mapped)
        Thread(target=load, daemon=True).start()

    def complete(self, serial, results):
        if serial == self.sequence:
            self.render(results)
        return False

    def stop(self, entry):
        if confirm(self, f"Encerrar {entry['name']}?", f"Será enviado SIGTERM ao processo {entry['pid']}."):
            system.terminate(entry["pid"], entry["create_time"])
            self.updated(self.entry)

    def custom(self, name, argv):
        if confirm(self, f"Executar {name}?", "Confirme a execução do comando configurado no Lz."):
            launch(argv)
            audit("comando personalizado")
            self.destroy()

    def profile(self, profile):
        if confirm(self, "Ativar este perfil?", "O ambiente pode abrir aplicativos e aplicar as preferências do perfil."):
            self.builtin({"development": "dev", "study": "study", "gaming": "gaming", "night": "night"}[profile])
            self.destroy()

    def execute(self, result):
        if result.keep_open:
            guard(self, result.invoke)
            return
        self.hide()
        guard(None, result.invoke)
        self.destroy()

    def activate_selected(self):
        selected = self.rows.get_selected_row()
        if selected:
            self.execute(selected.result)

    def on_key(self, _, key):
        if key.keyval == Gdk.KEY_Escape:
            self.destroy()
            return True
        if key.keyval in (Gdk.KEY_Up, Gdk.KEY_Down):
            row = self.rows.get_selected_row()
            index = row.get_index() if row else 0
            change = 1 if key.keyval == Gdk.KEY_Down else -1
            new = self.rows.get_row_at_index(max(0, index + change))
            if new:
                self.rows.select_row(new)
                if len(self.rows.get_children()) > 7:
                    adjustment = self.rows.get_parent().get_vadjustment()
                    rect = new.get_allocation()
                    if rect.y < adjustment.get_value():
                        adjustment.set_value(rect.y)
                    elif rect.y + rect.height > adjustment.get_value() + adjustment.get_page_size():
                        adjustment.set_value(rect.y + rect.height - adjustment.get_page_size())
            return True
        return False


def show():
    attach_style()
    launcher = Launcher()
    launcher.show_all()
    launcher.entry.grab_focus()
    Gtk.main()

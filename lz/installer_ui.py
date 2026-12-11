"""Instalador GTK por conta, usando a mesma verificação e transações da CLI."""

from importlib.resources import files
from threading import Thread

from .core import DATA, LzError, snapshot
from .install import install, install_minimal, owned_write, recovery, uninstall
from .migration import migrate_existing
from .platform_info import install_check
from .ui_base import GLib, Gio, Gtk, action, attach_style, confirm, label, textview, vertical

MODES = {
    "minimal": ("Mínima · CLI", "Instala o comando lz para a conta."),
    "graphical": ("Gráfica · CLI e painel", "Registra o painel e permite abrir o assistente pelo menu Lz."),
    "full": ("Completa · integração GNOME", "Registra painel, atalhos e serviços de sessão, conforme o ambiente."),
}
USER_THEME = "org.gnome.shell.extensions.user-theme"
THEME_EXTENSION = "user-theme@gnome-shell-extensions.gcampax.github.com"


def theme_settings():
    source = Gio.SettingsSchemaSource.get_default()
    schema = source.lookup(USER_THEME, True) if source else None
    if schema is None or not source.lookup("org.gnome.shell", True):
        return None
    shell = Gio.Settings.new("org.gnome.shell")
    if THEME_EXTENSION not in shell.get_strv("enabled-extensions") or shell.get_boolean("disable-user-extensions"):
        return None
    return Gio.Settings.new(USER_THEME)


def apply_theme(progress):
    settings = theme_settings()
    if settings is None:
        raise LzError("Habilite a extensão User Themes antes de selecionar o tema Lz.")
    progress("Salvando as preferências de aparência…")
    backup = snapshot("antes de aplicar tema Lz")
    target = DATA / "themes/Lz/gnome-shell/gnome-shell.css"
    with recovery((target,)):
        owned_write(target, files("lz").joinpath("shell-theme.css").read_text())
        if not settings.set_string("name", "Lz"):
            raise LzError("O GNOME bloqueou a seleção do tema.")
        Gio.Settings.sync()
    progress("Tema Lz selecionado. Snapshot " + backup.name)


class Installer(Gtk.Window):
    def __init__(self, source):
        super().__init__(title="Instalador Lz", default_width=600, default_height=520)
        self.source = source
        self.busy = False
        self.get_style_context().add_class("lz")
        self.get_style_context().add_class("lz-tool")
        self.set_titlebar(Gtk.HeaderBar(title="Instalador Lz", show_close_button=True))
        body = vertical(12, 20)
        body.pack_start(label("Instalação por conta", "section-title"), False, False, 0)
        self.mode = Gtk.ComboBoxText()
        for key, (title, _) in MODES.items():
            self.mode.append(key, title)
        self.mode.set_active_id("minimal")
        self.mode.get_accessible().set_name("Modalidade de instalação")
        body.pack_start(self.mode, False, False, 0)
        self.detail = label("", "muted", True)
        body.pack_start(self.detail, False, False, 0)
        self.mode.connect("changed", lambda *_: self.describe())
        self.theme = Gtk.CheckButton(label="Selecionar o tema Lz do GNOME Shell")
        self.theme.set_sensitive(theme_settings() is not None)
        if not self.theme.get_sensitive():
            self.theme.set_tooltip_text("Disponível quando a extensão User Themes está ativa.")
        body.pack_start(self.theme, False, False, 0)
        self.scroll, self.log = textview()
        self.scroll.set_min_content_height(150)
        self.scroll.get_child().get_accessible().set_name("Relatório do instalador")
        self.scroll.get_style_context().add_class("intelligence-text")
        body.pack_start(self.scroll, True, True, 0)
        self.progress = Gtk.ProgressBar(show_text=True)
        self.progress.set_text("Aguardando verificação")
        body.pack_start(self.progress, False, False, 0)
        actions = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, min_children_per_line=1,
                              max_children_per_line=3, column_spacing=8, row_spacing=6)
        self.check_button = action("Verificar ambiente", self.check, self)
        self.install_button = action("Instalar…", self.start_install, self, suggested=True)
        self.remove_button = action("Desinstalar…", self.start_uninstall, self)
        for button in (self.check_button, self.install_button, self.remove_button):
            actions.add(button)
        body.pack_start(actions, False, False, 0)
        self.add(body)
        self.describe()
        self.connect("delete-event", lambda *_: self.busy)
        self.connect("destroy", lambda *_: Gtk.main_quit() if Gtk.main_level() else None)

    def describe(self):
        self.detail.set_text(MODES[self.mode.get_active_id()][1])

    def run(self, operation):
        self.busy = True
        self.log.set_text("")
        self.progress.set_fraction(0)
        self.progress.set_text("Em execução…")
        widgets = (self.mode, self.theme, self.check_button, self.install_button, self.remove_button)
        theme_available = self.theme.get_sensitive()
        for widget in widgets:
            widget.set_sensitive(False)

        def append(message):
            buffer = self.log
            buffer.insert(buffer.get_end_iter(), message + "\n")
            self.progress.set_fraction(min(.94, self.progress.get_fraction() + .14))

        def finish(error):
            if error:
                append("Falha · " + str(error))
                self.progress.set_text("Operação interrompida")
            else:
                self.progress.set_fraction(1)
                self.progress.set_text("Concluído")
            self.busy = False
            for widget in widgets:
                widget.set_sensitive(True)
            self.theme.set_sensitive(theme_available)

        def work():
            try:
                operation(lambda message: GLib.idle_add(append, message))
            except Exception as exc:
                GLib.idle_add(finish, exc)
            else:
                GLib.idle_add(finish, None)
        Thread(target=work, daemon=True).start()

    def report(self, mode, progress):
        progress("Verificando o ambiente…")
        info = install_check(mode)
        distro = info["distribution"]["pretty_name"] or "Linux"
        progress(f"{distro} · {info['desktop'] or 'desktop não identificado'} · {info['session']}")
        unavailable = [item for item, available in info["capabilities"].items() if not available]
        if unavailable:
            progress("Recursos indisponíveis neste ambiente · " + ", ".join(unavailable))
        if info["missing"]:
            raise LzError("Dependências para este modo: " + ", ".join(info["missing"]) + ".")
        progress("Dependências do modo verificadas.")

    def check(self):
        mode = self.mode.get_active_id()
        self.run(lambda progress: self.report(mode, progress))

    def start_install(self):
        mode = self.mode.get_active_id()
        theme = self.theme.get_active()
        if not confirm(self, "Aplicar a instalação " + MODES[mode][0].lower() + "?",
                       "O tema Lz também será aplicado." if theme else MODES[mode][1]):
            return

        def perform(progress):
            self.report(mode, progress)
            if mode == "full":
                with migrate_existing():
                    install(self.source, progress=progress)
            else:
                install_minimal(self.source, mode=mode, progress=progress)
            if theme:
                apply_theme(progress)
        self.run(perform)

    def start_uninstall(self):
        if confirm(self, "Remover a instalação do Lz desta conta?", "Os snapshots privados ficam disponíveis."):
            self.run(lambda progress: uninstall(progress=progress))


def show(source):
    attach_style()
    Installer(source).show_all()
    Gtk.main()

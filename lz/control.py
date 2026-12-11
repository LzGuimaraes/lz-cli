"""Painel GTK com ações locais, métricas e preferências."""

import json
import time

from . import clipboard, system
from .cli import FEATURES, change_feature, executable
from .core import (LzError, CONFIG_FILE, STATE, backups, config, import_config, launch, read,
                   restore, run, save_config, snapshot, write)
from .daemon import CORNER_ACTIONS, CORNERS
from .ui_base import (GLib, Gtk, action, attach_style, confirm, guard, in_background, label,
                      message, prompt, textview, vertical)


def section(title, subtitle):
    box = vertical(12)
    box.pack_start(label(title, "section-title"), False, False, 0)
    box.pack_start(label(subtitle, "subtitle", True), False, False, 0)
    return box


def buttons(parent, items, width=3):
    grid = Gtk.Grid(column_spacing=8, row_spacing=7, column_homogeneous=True)
    for index, (title, fn) in enumerate(items):
        grid.attach(action(title, fn, parent), index % width, index // width, 1, 1)
    return grid


class Control(Gtk.Window):
    def __init__(self):
        super().__init__(title="Lz Control Center")
        self.set_default_size(1050, 660)
        self.set_wmclass("lz-control", "Lz")
        self.get_style_context().add_class("lz")
        self.feedback = label("Sessão local", "feedback")
        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=125)
        self.stack.set_vhomogeneous(False)
        self.stack.set_hhomogeneous(False)
        self.nav = Gtk.ComboBoxText(hexpand=True)
        self.narrow = None
        self.resize_idle = 0
        self.sidebar = Gtk.StackSidebar(stack=self.stack)
        self.sidebar.get_style_context().add_class("sidebar")
        self.sidebar.set_size_request(174, -1)
        self.nav.connect("changed", lambda widget: self.stack.set_visible_child_name(widget.get_active_id())
                         if widget.get_active_id() else None)
        self.stack.connect("notify::visible-child-name", lambda *_: self.sync_nav())
        header = Gtk.HeaderBar(show_close_button=True, title="Lz")
        header.pack_end(action("Central de comandos", lambda: self.open("launcher"), self))
        self.set_titlebar(header)
        for name, title, page in (
            ("overview", "Visão geral", self.overview),
            ("desktop", "Desktop", self.desktop),
            ("profiles", "Perfis", self.profiles),
            ("audio", "Áudio", self.audio),
            ("clipboard", "Clipboard", self.clipboard),
            ("downloads", "Downloads", self.downloads),
            ("doctor", "Diagnóstico", self.doctor),
            ("intelligence", "Inteligência", self.intelligence),
            ("backup", "Backups", self.backup),
        ):
            holder = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
            content = vertical(0, 22)
            content.pack_start(page(), True, True, 0)
            holder.add(content)
            self.stack.add_titled(holder, name, title)
            self.nav.append(name, title)
        self.stack.set_visible_child_name("overview")
        self.nav.set_active_id("overview")
        main = Gtk.Box()
        main.pack_start(self.sidebar, False, False, 0)
        main.pack_start(self.stack, True, True, 0)
        base = vertical(0)
        base.pack_start(self.nav, False, False, 0)
        base.pack_start(main, True, True, 0)
        footer = Gtk.Box(margin_start=14, margin_end=14, margin_top=8, margin_bottom=8)
        footer.pack_start(self.feedback, True, True, 0)
        base.pack_end(footer, False, False, 0)
        self.add(base)
        self.connect("size-allocate", self.responsive)
        self.connect("destroy", self.close)
        self.connect("delete-event", lambda *_: False)
        self.closed = False
        self.metrics_timer = GLib.timeout_add_seconds(2, self.refresh_metrics)
        self.metrics_idle = GLib.idle_add(self.refresh_metrics_once)

    def close(self, *_):
        self.closed = True
        for source in (self.metrics_timer, self.metrics_idle, self.resize_idle):
            if source:
                GLib.source_remove(source)
        if Gtk.main_level():
            Gtk.main_quit()

    def responsive(self, _, rect):
        narrow = rect.width < 790
        if self.narrow == narrow:
            return
        self.narrow = narrow
        if self.resize_idle:
            GLib.source_remove(self.resize_idle)
        def apply():
            self.resize_idle = 0
            self.sidebar.set_visible(not self.narrow)
            self.nav.set_visible(self.narrow)
            return False
        self.resize_idle = GLib.idle_add(apply)

    def sync_nav(self):
        name = self.stack.get_visible_child_name()
        if name and self.nav.get_active_id() != name:
            self.nav.set_active_id(name)

    def open(self, *args):
        launch([executable(), *args])

    def intelligence(self):
        from .ai.window import Settings
        box = section("Lz Intelligence", "Escolha o provedor, o modelo e as opções de privacidade.")
        try:
            panel = Settings(self)
        except LzError as exc:
            box.pack_start(label(str(exc), "feedback", True), False, False, 0)
        else:
            box.pack_start(panel, False, False, 0)
        row = Gtk.Box()
        row.pack_start(action("Abrir assistente", lambda: self.open("ai", "gui"), self), False, False, 0)
        box.pack_start(row, False, False, 0)
        return box

    def config_editor(self):
        if not CONFIG_FILE.exists():
            save_config(config())
        launch(["xdg-open", str(CONFIG_FILE)])

    def overview(self):
        box = section("Visão geral", "Acompanhe o sistema e acesse as ferramentas da sessão.")
        metrics = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, min_children_per_line=1,
                              max_children_per_line=3, row_spacing=8, column_spacing=8, homogeneous=True)
        self.values = {}
        for name, title in (("cpu", "Uso da CPU"), ("memory", "Memória em uso"), ("disk", "Espaço livre")):
            card = vertical(6, 0)
            card.set_margin_top(3)
            card.get_style_context().add_class("surface")
            content = vertical(6, 14)
            content.pack_start(label(title, "muted"), False, False, 0)
            value = label("Aguardando…", "metric")
            self.values[name] = value
            content.pack_start(value, False, False, 0)
            card.pack_start(content, False, False, 0)
            metrics.add(card)
        box.pack_start(metrics, False, False, 4)
        box.pack_start(label("Acesso rápido"), False, False, 4)
        box.pack_start(buttons(self, [
            ("Recortar tela", lambda: self.open("capture")),
            ("Temporizador", lambda: self.open("timer")),
            ("Notas rápidas", lambda: self.open("notes")),
            ("Dev Center", lambda: self.open("dev-center", "gui")),
            ("Configurações do Lz", self.config_editor),
            ("Monitores do GNOME", lambda: launch(["gnome-control-center", "display"])),
        ], 2), False, False, 0)
        self.session_summary = label("", "muted", True)
        box.pack_start(self.session_summary, False, False, 6)
        return box

    def refresh_metrics_once(self):
        self.metrics_idle = 0
        self.refresh_metrics()
        return False

    def refresh_metrics(self):
        def update(data):
            if self.closed:
                return False
            self.values["cpu"].set_text(f"{data['cpu']:g}%")
            self.values["memory"].set_text(system.gib(data["memory_used"]))
            self.values["disk"].set_text(system.gib(data["disk_free"]))
            profile = read(system.PROFILE_STATE, {}).get("name")
            names = {"development": "Desenvolvimento", "study": "Estudo", "gaming": "Jogos", "night": "Noturno"}
            self.session_summary.set_text("Perfil ativo · " + names[profile] if profile in names
                                          else "Nenhum perfil de utilização ativo.")
            return False
        in_background(self, system.metrics, update)
        return True

    def desktop(self):
        box = section("Desktop", "Organize as janelas, configure as bordas e acesse os atalhos do GNOME.")
        box.pack_start(buttons(self, [
            ("Monitores", lambda: launch(["gnome-control-center", "display"])),
            ("Atalhos", lambda: launch(["gnome-control-center", "keyboard"])),
            ("Terminal flutuante", lambda: self.open("terminal")),
            ("Layout de 2 janelas", lambda: self.open("window", "tile", "2")),
            ("Layout de 3 janelas", lambda: self.open("window", "tile", "3")),
            ("Layout de 4 janelas", lambda: self.open("window", "tile", "4")),
            ("Salvar layout", lambda: self.layout("save")),
            ("Restaurar layout", lambda: self.layout("restore")),
            ("Editar regiões", self.config_editor),
            ("Espaços de trabalho", lambda: launch(["gnome-control-center", "multitasking"])),
        ]), False, False, 0)
        box.pack_start(label("Recursos da sessão"), False, False, 4)
        for feature, title in (("circular", "Passagem do mouse pelas bordas"), ("desktop", "Cantos e tarefas agendadas"),
                               ("launcher", "Central de comandos"), ("windows", "Gestão de janelas"),
                               ("terminal", "Terminal flutuante"), ("capture", "Capturas do Lz"),
                               ("audio", "Controles de áudio"), ("downloads", "Organização de Downloads")):
            is_active = (system.optional("systemctl", "--user", "is-active", FEATURES[feature]) == "active"
                         if feature in FEATURES else config()["features"].get(feature, True))
            switch = Gtk.Switch(active=is_active)
            switch.connect("state-set", lambda widget, active, feature=feature:
                           self.toggle_feature(widget, feature, bool(active)))
            row = Gtk.Box(spacing=10)
            row.pack_start(label(title), True, True, 0)
            row.pack_end(switch, False, False, 0)
            box.pack_start(row, False, False, 0)
        prefs = config()
        layout = Gtk.ComboBoxText()
        for key, title in ((0, "Desativado"), (2, "Duas janelas"), (3, "Três janelas"), (4, "Quatro janelas")):
            layout.append(str(key), title)
        layout.set_active_id(str(prefs["windows"]["auto_layout"]))
        layout.connect("changed", lambda widget: guard(
            self, lambda: self.edit("windows", "auto_layout", int(widget.get_active_id())),
        ))
        layout_row = Gtk.Box(spacing=10)
        layout_row.pack_start(label("Encaixe automático ao abrir janelas"), True, True, 0)
        layout_row.pack_end(layout, False, False, 0)
        box.pack_start(layout_row, False, False, 0)
        box.pack_start(label("Cantos dos monitores"), False, False, 4)
        corner_labels = ("Superior esquerdo", "Superior direito", "Inferior esquerdo", "Inferior direito")
        for corner, title in zip(CORNERS, corner_labels):
            combo = Gtk.ComboBoxText()
            combo.append("", "Sem ação")
            for key, value in CORNER_ACTIONS.items():
                combo.append(key, value)
            combo.set_active_id(prefs["corners"].get(corner, ""))
            combo.connect("changed", lambda widget, corner=corner:
                          guard(self, lambda: self.edit("corners", corner, widget.get_active_id())))
            row = Gtk.Box(spacing=10)
            row.pack_start(label(title), True, True, 0)
            row.pack_end(combo, False, False, 0)
            box.pack_start(row, False, False, 0)
        box.pack_start(label("Terminal flutuante"), False, False, 4)
        for key, title, lower, upper in (("height", "Altura (%)", 20, 90), ("transparency", "Transparência (%)", 0, 65)):
            spinner = Gtk.SpinButton.new_with_range(lower, upper, 1)
            spinner.set_value(prefs["terminal"][key])
            spinner.connect("value-changed", lambda widget, key=key:
                            guard(self, lambda: self.edit("terminal", key, widget.get_value_as_int())))
            row = Gtk.Box(spacing=10)
            row.pack_start(label(title), True, True, 0)
            row.pack_end(spinner, False, False, 0)
            box.pack_start(row, False, False, 0)
        return box

    def edit(self, group, key, value):
        current = config()
        current[group][key] = value
        save_config(current)
        self.feedback.set_text("Preferência salva.")

    def toggle_feature(self, widget, feature, active):
        try:
            change_feature(feature, active)
        except LzError as exc:
            message(self, "Não foi possível alterar o recurso", str(exc))
            return True
        self.feedback.set_text("Recurso ativado." if active else "Recurso desativado.")
        if feature == "clipboard":
            self.refresh_clipboard()
        return False

    def layout(self, operation):
        name = prompt(self, "Nome do layout", "sessao")
        if name:
            self.open("session", operation, name)
            self.feedback.set_text("Solicitação de layout enviada.")

    def profiles(self):
        box = section("Perfis", "Adapte aplicativos, notificações e energia ao que você está fazendo.")
        for key, title, summary in (
            ("dev", "Desenvolvimento", "Abre IDE, navegador e terminal no projeto configurado."),
            ("study", "Estudo", "Silencia notificações, abre os materiais e oferece um Pomodoro."),
            ("gaming", "Jogos", "Silencia notificações e solicita desempenho quando o computador oferece esse modo."),
            ("night", "Noturno", "Ativa a luz noturna e ajusta o brilho quando disponível."),
        ):
            panel = vertical(4, 12)
            panel.get_style_context().add_class("surface")
            panel.pack_start(label(title), False, False, 0)
            panel.pack_start(label(summary, "muted", True), False, False, 0)
            sub = Gtk.Box()
            sub.pack_end(action("Ativar", lambda key=key: self.open(key), self, True), False, False, 0)
            panel.pack_start(sub, False, False, 0)
            box.pack_start(panel, False, False, 0)
        box.pack_start(buttons(self, [
            ("Sair do perfil", self.off_profile),
            ("Configurar perfis e agenda", self.config_editor),
            ("Revisar processos", self.inspect_processes),
        ]), False, False, 6)
        return box

    def off_profile(self):
        pending = system.profile_off()
        self.feedback.set_text("Ajustes pendentes: " + ", ".join(pending) if pending else "Perfil restaurado.")

    def inspect_processes(self):
        in_background(self, system.processes, self.show_processes)

    def show_processes(self, processes):
        dialog = Gtk.Dialog(title="Processos da conta", transient_for=self, modal=True)
        dialog.set_default_size(460, 400)
        dialog.add_button("Fechar", Gtk.ResponseType.CLOSE)
        scroll = Gtk.ScrolledWindow()
        box = vertical(8, 12)
        import getpass
        for row in [entry for entry in processes if entry["username"] == getpass.getuser()][:20]:
            line = Gtk.Box(spacing=8)
            line.pack_start(label(f"{row['name']} · {row['cpu']:g}% CPU"), True, True, 0)
            line.pack_end(action("Encerrar…", lambda row=row: self.stop_process(dialog, row), self), False, False, 0)
            box.pack_start(line, False, False, 0)
        scroll.add(box)
        dialog.get_content_area().pack_start(scroll, True, True, 0)
        dialog.show_all()
        dialog.run()
        dialog.destroy()

    def stop_process(self, parent, row):
        if confirm(parent, f"Encerrar {row['name']}?", f"Processo {row['pid']}, sinal SIGTERM."):
            system.terminate(row["pid"], row["create_time"])
            self.feedback.set_text("Encerramento solicitado.")

    def audio(self):
        box = section("Áudio", "Troque a saída padrão, controle aplicações ativas e salve perfis de volume.")
        self.audio_rows = vertical(10)
        box.pack_start(action("Ler dispositivos e aplicações", lambda: in_background(self, system.audio_nodes, self.render_audio),
                              self), False, False, 0)
        box.pack_start(self.audio_rows, False, False, 0)
        return box

    def render_audio(self, nodes):
        for widget in self.audio_rows.get_children():
            self.audio_rows.remove(widget)
        outputs = [node for node in nodes if node["mode"] == "Audio/Sink"]
        if not outputs:
            self.audio_rows.add(label("Nenhuma saída de áudio ativa."))
        for node in nodes:
            row = Gtk.Box(spacing=8)
            row.pack_start(label(node["label"] or "Dispositivo", wrap=True), True, True, 0)
            volume = Gtk.SpinButton.new_with_range(0, 100, 5)
            current = system.optional("wpctl", "get-volume", str(node["id"])) or ""
            if current.startswith("Volume: "):
                volume.set_value(float(current.split()[1]) * 100)
            row.pack_start(volume, False, False, 0)
            row.pack_start(action("Volume", lambda node=node, volume=volume:
                                  system.audio_volume(node["id"], volume.get_value_as_int()), self), False, False, 0)
            if node["mode"] == "Audio/Sink":
                row.pack_start(action("Usar saída", lambda node=node: system.audio_default(node["id"]), self), False, False, 0)
                row.pack_start(action("Salvar perfil…", lambda node=node, volume=volume:
                                      self.save_audio(node, volume.get_value_as_int()), self), False, False, 0)
            else:
                combo = Gtk.ComboBoxText()
                for output in outputs:
                    combo.append(str(output["id"]), output["label"])
                combo.set_active(0)
                row.pack_start(combo, False, False, 0)
                row.pack_start(action("Direcionar", lambda node=node, combo=combo:
                                      system.audio_route(node["id"], combo.get_active_id()), self), False, False, 0)
            self.audio_rows.add(row)
        for name in config()["audio_profiles"]:
            self.audio_rows.add(action(f"Aplicar {name}", lambda name=name: system.audio_profile(name), self))
        self.audio_rows.show_all()
        return False

    def save_audio(self, node, volume):
        name = prompt(self, "Nome do perfil de áudio")
        if name:
            system.audio_profile(name, node["id"], volume)
            self.render_audio(system.audio_nodes())

    def clipboard(self):
        box = section("Clipboard", "Histórico local de textos e imagens. Pause ou limpe quando precisar.")
        row = Gtk.Box(spacing=10)
        row.pack_start(label("Registrar novos itens"), True, True, 0)
        recording = Gtk.Switch(active=config()["clipboard"]["enabled"])
        recording.connect("state-set", lambda widget, active: self.toggle_feature(widget, "clipboard", bool(active)))
        row.pack_end(recording, False, False, 0)
        box.pack_start(row, False, False, 0)
        self.clip_query = Gtk.SearchEntry(placeholder_text="Pesquisar o histórico")
        self.clip_query.connect("search-changed", lambda *_: self.refresh_clipboard())
        box.pack_start(self.clip_query, False, False, 0)
        self.clip_rows = vertical(7)
        box.pack_start(self.clip_rows, False, False, 0)
        box.pack_start(buttons(self, [("Atualizar", self.refresh_clipboard), ("Limpar histórico…", self.clear_clipboard),
                                    ("Formatar texto…", self.transform_clipboard)], 3), False, False, 0)
        self.refresh_clipboard()
        return box

    def refresh_clipboard(self):
        for child in self.clip_rows.get_children():
            self.clip_rows.remove(child)
        for item in clipboard.search(self.clip_query.get_text(), limit=20):
            row = Gtk.Box(spacing=7)
            row.pack_start(label(item["preview"]), True, True, 0)
            row.pack_end(action("Copiar", lambda item=item: clipboard.copy_item(item["id"]), self), False, False, 0)
            row.pack_end(action("Desafixar" if item["pinned"] else "Fixar", lambda item=item:
                                self.pin(item["id"]), self), False, False, 0)
            self.clip_rows.add(row)
        if not self.clip_rows.get_children():
            self.clip_rows.add(label("Nenhum item encontrado.", "muted"))
        self.clip_rows.show_all()

    def pin(self, identity):
        clipboard.pin(identity)
        self.refresh_clipboard()

    def clear_clipboard(self):
        if confirm(self, "Limpar todo o histórico local?", "A limpeza inclui os itens fixados."):
            clipboard.clear()
            self.refresh_clipboard()

    def transform_clipboard(self):
        dialog = Gtk.Dialog(title="Formatar texto", transient_for=self, modal=True)
        dialog.set_default_size(560, 320)
        dialog.add_button("Fechar", Gtk.ResponseType.CLOSE)
        area = dialog.get_content_area()
        editor, buffer = textview(clipboard.clipboard_object().wait_for_text() or "", editable=True)
        area.pack_start(editor, True, True, 0)
        entries = [("JSON", "json"), ("XML", "xml"), ("SQL", "sql"), ("Maiúsculas", "upper"),
                   ("Minúsculas", "lower"), ("Remover espaços", "trim")]
        def transform(mode):
            value = buffer.get_text(buffer.get_start_iter(), buffer.get_end_iter(), True)
            buffer.set_text(clipboard.format_text(value, mode))
        area.pack_start(buttons(dialog, [(title, lambda mode=mode: transform(mode)) for title, mode in entries]),
                        False, False, 10)
        area.pack_start(action("Copiar resultado", lambda: clipboard.copy_text(
            buffer.get_text(buffer.get_start_iter(), buffer.get_end_iter(), True)), dialog), False, False, 4)
        dialog.show_all()
        dialog.run()
        dialog.destroy()

    def downloads(self):
        box = section("Downloads", "Revise arquivos grandes, duplicados e destinos propostos antes de mover.")
        viewer, self.downloads_buffer = textview("Selecione Pré-visualizar para analisar a pasta.")
        viewer.set_min_content_height(280)
        box.pack_start(buttons(self, [
            ("Pré-visualizar", self.downloads_preview),
            ("Organizar…", lambda: self.downloads_apply(False)),
            ("Desfazer movimentos…", lambda: self.downloads_apply(True)),
        ], 3), False, False, 0)
        box.pack_start(viewer, True, True, 0)
        return box

    def downloads_preview(self):
        def show(plan):
            lines = [f"{len(plan['moves'])} movimento(s) proposto(s)"]
            lines += [f"{item['from']} → {item['to']}" + (" (duplicado no destino)" if item["collision"] else "")
                      for item in plan["moves"]]
            lines += ["", "Conteúdo idêntico", *(" · ".join(group) for group in plan["duplicates"])]
            lines += ["", "Arquivos grandes", *(f"{item['file']} · {system.gib(item['size'])}" for item in plan["large"])]
            self.downloads_buffer.set_text("\n".join(lines))
        in_background(self, lambda: system.downloads_plan(duplicates=True), show)

    def downloads_apply(self, undo):
        question = "Desfazer movimentos registrados?" if undo else "Mover arquivos elegíveis para suas categorias?"
        if confirm(self, question):
            in_background(self, lambda: system.move_downloads(undo), lambda counts: self.feedback.set_text(
                f"{counts[0]} arquivos movidos · {counts[1]} ignorados."))

    def doctor(self):
        box = section("Diagnóstico", "Inspecione recursos, inicialização, sessões e serviços.")
        viewer, self.report = textview("Selecione Executar diagnóstico.")
        viewer.set_min_content_height(290)
        box.pack_start(action("Executar diagnóstico", lambda: in_background(self, system.doctor_report,
                                                                           self.report.set_text), self), False, False, 0)
        box.pack_start(viewer, True, True, 0)
        return box

    def backup(self):
        box = section("Backups", "Salve e restaure configurações e consulte o histórico local.")
        box.pack_start(buttons(self, [
            ("Criar snapshot", lambda: in_background(self, snapshot, self.snapshot_done)),
            ("Exportar configuração…", lambda: self.config_file(False)),
            ("Importar configuração…", lambda: self.config_file(True)),
        ], 3), False, False, 0)
        self.backup_rows = vertical(8)
        box.pack_start(self.backup_rows, False, False, 0)
        viewer, self.history = textview()
        viewer.set_min_content_height(175)
        box.pack_start(label("Histórico de alterações"), False, False, 0)
        box.pack_start(viewer, True, True, 0)
        self.refresh_backups()
        return box

    def snapshot_done(self, path):
        self.feedback.set_text(f"Snapshot salvo · {path.name}")
        self.refresh_backups()

    def refresh_backups(self):
        for child in self.backup_rows.get_children():
            self.backup_rows.remove(child)
        for folder in backups()[:10]:
            row = Gtk.Box(spacing=8)
            info = read(folder / "snapshot.json", {})
            row.pack_start(label(f"{info.get('label', 'Snapshot')} · {folder.name}"), True, True, 0)
            row.pack_end(action("Restaurar…", lambda folder=folder: self.restore_from(folder.name), self), False, False, 0)
            self.backup_rows.add(row)
        self.backup_rows.show_all()
        history = STATE / "historico.jsonl"
        if history.exists():
            events = [json.loads(line) for line in history.read_text().splitlines()[-35:]]
            self.history.set_text("\n".join(f"{event['time'][:16]}  {event['event']}" for event in reversed(events)))

    def restore_from(self, name):
        dialog = Gtk.Dialog(title="Restaurar snapshot", transient_for=self, modal=True)
        checkbox = Gtk.CheckButton(label="Incluir tema e preferências do GNOME", margin=12)
        dialog.get_content_area().add(checkbox)
        dialog.add_button("Cancelar", Gtk.ResponseType.CANCEL)
        dialog.add_button("Restaurar", Gtk.ResponseType.OK)
        dialog.show_all()
        accepted = dialog.run() == Gtk.ResponseType.OK
        desktop = checkbox.get_active()
        dialog.destroy()
        if accepted:
            in_background(self, lambda: restore(name, desktop), self.snapshot_done)

    def config_file(self, importing):
        dialog = Gtk.FileChooserDialog(title="Configuração do Lz", transient_for=self,
                                       action=Gtk.FileChooserAction.OPEN if importing else Gtk.FileChooserAction.SAVE)
        dialog.add_button("Cancelar", Gtk.ResponseType.CANCEL)
        dialog.add_button("Abrir" if importing else "Salvar", Gtk.ResponseType.OK)
        if not importing:
            dialog.set_current_name("lz-config.json")
        file = dialog.get_file() if dialog.run() == Gtk.ResponseType.OK else None
        dialog.destroy()
        if file:
            from pathlib import Path
            path = Path(file.get_path())
            if importing:
                incoming = read(path)
                if not isinstance(incoming, dict):
                    raise LzError("O arquivo precisa conter um objeto JSON.")
                if confirm(self, "Substituir as preferências do Lz?"):
                    import_config(incoming)
            elif path.exists() or path.is_symlink():
                raise LzError("Escolha um destino que ainda não exista.")
            else:
                write(path, config())


def show():
    attach_style()
    window = Control()
    window.show_all()
    Gtk.main()


def show_timer():
    attach_style()
    window = Gtk.Window(title="Temporizador Lz")
    window.get_style_context().add_class("lz")
    window.set_default_size(390, 205)
    box = vertical(12, 20)
    box.pack_start(label("Tempo de foco", "section-title"), False, False, 0)
    timer = label("00:00", "metric")
    box.pack_start(timer, False, False, 0)
    minutes = Gtk.SpinButton.new_with_range(1, 180, 1)
    minutes.set_value(int(config()["profiles"]["study"].get("pomodoro", 25)))
    box.pack_start(minutes, False, False, 0)
    state = {"start": None, "seconds": None}
    def start(duration=None):
        state.update(start=time.monotonic(), seconds=duration)
    def reset():
        state.update(start=None, seconds=None)
        timer.set_text("00:00")
    def tick():
        if state["start"] is not None:
            elapsed = int(time.monotonic() - state["start"])
            remaining = max(0, state["seconds"] - elapsed) if state["seconds"] is not None else elapsed
            timer.set_text(f"{remaining // 60:02d}:{remaining % 60:02d}")
            if state["seconds"] is not None and remaining == 0:
                state["start"] = None
                launch(["notify-send", "Lz", "Seu tempo de foco terminou."])
        return True
    box.pack_start(buttons(window, [("Pomodoro", lambda: start(minutes.get_value_as_int() * 60)),
                                    ("Cronômetro", start), ("Parar", reset)]), False, False, 0)
    window.add(box)
    window.connect("destroy", lambda *_: Gtk.main_quit())
    window.show_all()
    GLib.timeout_add(250, tick)
    Gtk.main()

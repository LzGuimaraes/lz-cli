"""Painéis GTK para notas e diagnóstico de projetos."""

import json
from pathlib import Path

from . import dev_center, notes
from .ai.service import safe_text
from .core import LzError
from .ui_base import GLib, Gtk, action, attach_style, guard, in_background, label, textview, vertical


def window(title, size):
    widget = Gtk.Window(title=title, default_width=size[0], default_height=size[1])
    widget.get_style_context().add_class("lz")
    widget.get_style_context().add_class("lz-tool")
    widget.set_titlebar(Gtk.HeaderBar(title=title, show_close_button=True))
    widget.connect("destroy", lambda *_: Gtk.main_quit() if Gtk.main_level() else None)
    return widget


def show_dev():
    attach_style()
    view = window("Lz Dev Center", (640, 530))
    body = vertical(10, 16)
    project = Gtk.ComboBoxText()
    projects = dev_center.projects()
    for row in projects:
        project.append(row["name"], row["name"])
    project.set_active(0)
    project.get_accessible().set_name("Projeto local")
    toolbar = Gtk.Box(spacing=6)
    toolbar.pack_start(project, True, True, 0)
    toolbar.pack_start(action("Abrir no VS Code", lambda: dev_center.open_project(project.get_active_id(), "code"),
                              view), False, False, 0)
    toolbar.pack_start(action("Adicionar projeto…", lambda: add_project(view, project), view), False, False, 0)
    body.pack_start(toolbar, False, False, 0)
    scroll, buffer = textview()
    scroll.get_style_context().add_class("intelligence-text")
    controls = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=4,
                           column_spacing=6, row_spacing=6)
    status = label("", "feedback", True)
    unit = Gtk.Entry(placeholder_text="Unidade de usuário para logs")
    unit.get_accessible().set_name("Unidade de usuário para logs")

    def report(operation):
        if not controls.get_sensitive():
            return
        controls.set_sensitive(False)
        status.set_text("Consultando…")
        selected_unit = unit.get_text().strip()

        def work():
            try:
                if operation == "projects":
                    return json.dumps(dev_center.list_projects(with_git=True), ensure_ascii=False, indent=2)
                return dev_center.inspect(operation, selected_unit)
            except (LzError, OSError) as exc:
                return str(exc)

        def done(result):
            buffer.set_text(safe_text(result or "Nenhum registro disponível."))
            status.set_text("")
            controls.set_sensitive(True)
        in_background(view, work, done)

    for title, operation in (("Git e projetos", "projects"), ("Containers", "containers"), ("Portas", "ports"),
                             ("Serviços", "services"), ("Referências SSH", "ssh"), ("Logs da unidade", "logs")):
        controls.add(action(title, lambda key=operation: report(key), view))
    body.pack_start(controls, False, False, 0)
    body.pack_start(unit, False, False, 0)
    body.pack_start(scroll, True, True, 0)
    body.pack_start(status, False, False, 0)
    view.add(body)
    view.show_all()
    report("projects")
    Gtk.main()


def add_project(view, choices):
    dialog = Gtk.FileChooserDialog(title="Escolher pasta do projeto", transient_for=view,
                                   action=Gtk.FileChooserAction.SELECT_FOLDER)
    dialog.add_buttons("Cancelar", Gtk.ResponseType.CANCEL, "Adicionar", Gtk.ResponseType.OK)
    path = dialog.get_filename() if dialog.run() == Gtk.ResponseType.OK else None
    dialog.destroy()
    if path:
        name = Path(path).name
        dev_center.add(name, path)
        choices.append(name, name)
        choices.set_active_id(name)


class Notes:
    def __init__(self):
        self.view = window("Lz Quick Notes", (540, 480))
        self.view.set_keep_above(True)
        self.current = None
        self.rows = []
        self.timer = 0
        self.loading = False
        body = vertical(8, 14)
        self.search = Gtk.SearchEntry(placeholder_text="Pesquisar anotações")
        self.search.get_accessible().set_name("Pesquisar anotações")
        self.search.connect("search-changed", lambda *_: self.refresh())
        body.pack_start(self.search, False, False, 0)
        self.choices = Gtk.ComboBoxText()
        self.choices.get_accessible().set_name("Anotação")
        self.choices.connect("changed", lambda combo: guard(self.view, lambda: self.select(combo.get_active_id())))
        body.pack_start(self.choices, False, False, 0)
        scroll, self.buffer = textview(editable=True)
        scroll.get_style_context().add_class("intelligence-text")
        scroll.get_child().set_accepts_tab(False)
        scroll.get_child().get_accessible().set_name("Texto Markdown da nota")
        self.buffer.connect("changed", self.schedule)
        body.pack_start(scroll, True, True, 0)
        actions = Gtk.Box(spacing=8)
        self.pin = Gtk.CheckButton(label="Fixar")
        self.pin.connect("toggled", self.schedule)
        actions.pack_start(self.pin, False, False, 0)
        actions.pack_end(action("Exportar Markdown…", self.export, self.view), False, False, 0)
        actions.pack_end(action("Nova nota", self.new, self.view), False, False, 0)
        body.pack_start(actions, False, False, 0)
        self.status = label("Notas Markdown locais", "feedback", True)
        body.pack_start(self.status, False, False, 0)
        self.view.add(body)
        self.view.connect("delete-event", self.close)
        self.refresh()
        if self.rows:
            self.select(self.rows[0]["id"])
            self.refresh()

    def refresh(self):
        self.loading = True
        try:
            self.rows = notes.find(self.search.get_text())
            self.choices.remove_all()
            self.choices.append("", "Nova nota")
            for row in self.rows:
                lines = row["text"].strip().splitlines()
                title = lines[0].strip("# ")[:76] if lines else "Nota sem título"
                self.choices.append(row["id"], safe_text(("Fixada · " if row.get("pinned") else "") + title))
            self.choices.set_active_id(self.current["id"] if self.current else "")
        finally:
            self.loading = False

    def select(self, identity):
        if self.loading:
            return
        self.flush()
        self.current = next((row for row in self.rows if row["id"] == identity), None)
        self.loading = True
        self.buffer.set_text(self.current["text"] if self.current else "")
        self.pin.set_active(bool(self.current and self.current.get("pinned")))
        self.loading = False

    def new(self):
        self.select(None)
        self.refresh()

    def schedule(self, *_):
        if self.loading:
            return
        if self.timer:
            GLib.source_remove(self.timer)
        self.status.set_text("Salvando…")
        self.timer = GLib.timeout_add(500, self.autosave)

    def autosave(self):
        self.timer = 0
        try:
            self.save()
        except (LzError, OSError) as exc:
            self.status.set_text(str(exc))
        return False

    def save(self):
        text = self.buffer.get_text(self.buffer.get_start_iter(), self.buffer.get_end_iter(), False)
        pinned = self.pin.get_active()
        if not self.current and not text.strip():
            return
        if self.current and self.current["text"] == text and self.current.get("pinned") == pinned:
            return
        self.current = notes.save(self.current["id"] if self.current else None, text, pinned, self.current)
        self.status.set_text("Salva nesta conta")
        self.refresh()

    def flush(self):
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0
        self.save()

    def export(self):
        self.flush()
        if not self.current:
            raise LzError("Escreva uma nota antes de exportar.")
        dialog = Gtk.FileChooserDialog(title="Exportar nota Markdown", transient_for=self.view,
                                       action=Gtk.FileChooserAction.SAVE)
        dialog.add_buttons("Cancelar", Gtk.ResponseType.CANCEL, "Exportar", Gtk.ResponseType.OK)
        dialog.set_current_name("nota.md")
        path = dialog.get_filename() if dialog.run() == Gtk.ResponseType.OK else None
        dialog.destroy()
        if path:
            notes.export(self.current, Path(path))

    def close(self, *_):
        try:
            self.flush()
        except (LzError, OSError) as exc:
            self.status.set_text(str(exc))
            return True
        return False


def show_notes():
    attach_style()
    Notes().view.show_all()
    Gtk.main()

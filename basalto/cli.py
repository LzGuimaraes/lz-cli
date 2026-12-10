"""Interface de linha de comando do Basalto."""

import json
import os
import sys
from pathlib import Path

from . import CLI_NAME, __version__, clipboard, system
from .core import (BasaltoError, DEFAULT, HOME, STATE, backups, config, import_config, read,
                   require_feature, restore, run, save_config, snapshot, unit, write)
from .help_view import ArgumentParser


FEATURES = {
    "circular": "passagem-telas.service",
    "clipboard": "basalto-clipboard.service",
    "desktop": "basalto-desktop.service",
}


def executable():
    return str(HOME / ".local/bin" / CLI_NAME)


def change_feature(feature, enabled):
    if feature in DEFAULT["features"]:
        from .install import set_shortcuts_enabled
        prefs = config()
        set_shortcuts_enabled(feature, enabled)
        prefs["features"][feature] = enabled
        save_config(prefs)
        return
    if feature not in FEATURES:
        raise BasaltoError("Recurso desconhecido: circular, clipboard ou desktop.")
    if enabled and feature in {"clipboard", "circular"} and os.environ.get("XDG_SESSION_TYPE") != "x11":
        raise BasaltoError("Este recurso requer uma sessão X11.")
    unit("enable" if enabled else "disable", FEATURES[feature])
    if feature == "clipboard":
        clipboard.enabled(enabled)
    unit("start" if enabled else "stop", FEATURES[feature])


def parser():
    root = ArgumentParser(prog=CLI_NAME, description="Ferramentas do desktop Basalto")
    root.commands = []
    root.add_argument("--version", action="version", version=__version__)
    sub = root.add_subparsers(dest="operation", title="comandos", metavar="comando")
    def add(name, description):
        root.commands.append((name, description))
        return sub.add_parser(name, help=description, description=description)
    for name, description in (("status", "Sessão, recursos e métricas"), ("doctor", "Diagnóstico somente leitura"),
                              ("monitor", "Monitores e área disponível")):
        item = add(name, description)
        item.add_argument("--json", action="store_true", help="Imprimir JSON")
    profiles = {"dev": "desenvolvimento", "study": "estudo", "gaming": "jogos", "night": "noturno"}
    for name, title in profiles.items():
        item = add(name, f"Ativar perfil de {title}")
        item.add_argument("--off", action="store_true", help="Restaurar preferências do perfil aberto")
        item.add_argument("--no-apps", action="store_true", help="Aplicar somente preferências")
    add("launcher", "Abrir a central de comandos")
    add("gui", "Abrir o Basalto Control Center")
    item = add("terminal", "Alternar o terminal flutuante ou ajustar sua aparência")
    styling = item.add_mutually_exclusive_group()
    styling.add_argument("--style", action="store_true", help="Aplicar a aparência azul do Terminal")
    styling.add_argument("--restore-style", action="store_true", help="Restaurar a aparência anterior do Terminal")
    add("capture", "Selecionar uma região da tela")
    add("timer", "Abrir temporizador ou cronômetro")
    add("daemon", "Executar ações agendadas da sessão")
    item = add("backup", "Criar snapshot privado ou listar snapshots")
    item.add_argument("--list", action="store_true")
    item.add_argument("--label", default="manual")
    item = add("restore", "Restaurar preferências de um snapshot")
    item.add_argument("id")
    item.add_argument("--desktop", action="store_true", help="Incluir preferências gráficas e tema")
    item.add_argument("--yes", action="store_true", help="Confirmar substituição das preferências")
    item = add("clean", "Pré-visualizar e organizar Downloads")
    mode = item.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="Listar sugestões e duplicados")
    mode.add_argument("--organize", action="store_true", help="Mover arquivos elegíveis para categorias")
    mode.add_argument("--undo", action="store_true", help="Desfazer movimentos que ainda correspondam ao arquivo")
    for name in ("enable", "disable"):
        item = add(name, "Ativar um recurso" if name == "enable" else "Desativar um recurso")
        item.add_argument("feature", choices=sorted(set(FEATURES) | set(DEFAULT["features"])))
    item = add("update", "Instalar o código local do projeto Basalto")
    item.add_argument("--apply", action="store_true", help="Aplicar a versão local")
    item = add("rollback", "Voltar à versão instalada anteriormente")
    item.add_argument("--yes", action="store_true", help="Confirmar a troca de versão")
    item = add("window", "Mover, encaixar, centralizar ou flutuar janelas")
    item.add_argument("action", choices=("tile", "center", "next", "previous", "above", "pip"))
    item.add_argument("count", nargs="?", type=int, choices=(2, 3, 4), default=2)
    item.add_argument("--region", type=int, help="Aplicar uma região à janela ativa")
    item.add_argument("--xid", type=int, help="Selecionar uma janela X11")
    item.add_argument("--corner", default="bottom-right", choices=("bottom-right", "bottom-left", "top-right", "top-left"))
    item = add("session", "Salvar ou recuperar posições das janelas")
    item.add_argument("action", choices=("save", "restore"))
    item.add_argument("name", nargs="?", default="sessao")
    item.add_argument("--existing", action="store_true", help="Usar somente janelas já abertas")
    item = add("clipboard", "Consultar ou operar o histórico local")
    item.add_argument("action", choices=("search", "watch", "copy", "pin", "clear", "format"))
    item.add_argument("value", nargs="?", default="")
    item.add_argument("--yes", action="store_true", help="Confirmar limpeza do histórico")
    item = add("config", "Exibir, exportar ou importar configurações")
    item.add_argument("action", nargs="?", choices=("show", "export", "import"), default="show")
    item.add_argument("path", nargs="?", type=Path)
    item.add_argument("--yes", action="store_true", help="Confirmar importação")
    add("help", "Mostrar os comandos disponíveis")
    return root


def json_out(value):
    print(json.dumps(value, indent=2, ensure_ascii=False, default=str))


def required_confirmation(accepted, question):
    if accepted:
        return
    if not sys.stdin.isatty() or input(f"{question} [s/N] ").strip().casefold() != "s":
        raise BasaltoError("Operação cancelada. Use --yes para confirmar em execução não interativa.")


def tool_status(as_json):
    data = system.metrics()
    units = {}
    for key, name in FEATURES.items():
        result = system.optional("systemctl", "--user", "show", "--property=ActiveState", "--value", name)
        units[key] = result or "indisponível"
    units.update({name: "active" if enabled else "disabled" for name, enabled in config()["features"].items()})
    data.update({"version": __version__, "session": os.environ.get("XDG_SESSION_TYPE", "indisponível"),
                 "features": units, "profile": read(system.PROFILE_STATE, {}).get("name")})
    if as_json:
        json_out(data)
    else:
        print(f"Basalto {__version__} · sessão {data['session']} · perfil {data['profile'] or 'nenhum'}")
        print(f"CPU {data['cpu']:g}% · RAM {system.gib(data['memory_used'])} · Disco livre {system.gib(data['disk_free'])}")
        for name, status in units.items():
            print(f"{name}: {status}")


def monitor_status(as_json):
    if os.environ.get("XDG_SESSION_TYPE") == "x11":
        lines = run("xrandr", "--listactivemonitors").stdout.strip()
        if as_json:
            json_out({"backend": "x11", "monitors": lines.splitlines()[1:]})
        else:
            print(lines)
        return
    from .ui_base import Gdk, attach_style
    attach_style()
    gdk = Gdk.Display.get_default()
    screens = []
    for index in range(gdk.get_n_monitors()):
        monitor = gdk.get_monitor(index)
        geom = monitor.get_geometry()
        screens.append({"model": monitor.get_model(), "width": geom.width, "height": geom.height,
                        "x": geom.x, "y": geom.y, "scale": monitor.get_scale_factor()})
    json_out({"backend": os.environ.get("XDG_SESSION_TYPE"), "monitors": screens})


def latest_installation():
    receipt = read(STATE / "installation.json", {})
    if not receipt.get("source"):
        raise BasaltoError("O Basalto precisa estar instalado para atualizar ou reverter.")
    return receipt


def update(apply):
    source = Path(latest_installation()["source"])
    revision = run("git", "-C", str(source), "rev-parse", "--short", "HEAD").stdout.strip()
    if not apply:
        config_rev = latest_installation().get("revision")
        print(f"Instalada: {config_rev}. Código local: {revision}. Use {CLI_NAME} update --apply para instalar.")
        return
    result = run(sys.executable, str(source / "scripts/install.py"), timeout=35)
    print(result.stdout.strip())


def rollback():
    receipt = latest_installation()
    if not receipt.get("previous"):
        raise BasaltoError(f"Ainda não existe uma versão anterior do aplicativo. Use {CLI_NAME} backup --list para snapshots.")
    from .install import switch_release
    switch_release(receipt)


def dispatch(args):
    op = args.operation
    if op == "terminal" and (args.style or args.restore_style):
        from .terminal_style import apply_style, restore_style
        (restore_style if args.restore_style else apply_style)()
        return
    feature = {"launcher": "launcher", "window": "windows", "session": "windows", "terminal": "terminal",
               "capture": "capture", "clean": "downloads"}.get(op)
    if feature:
        require_feature(feature)
    if op == "status":
        tool_status(args.json)
    elif op == "doctor":
        json_out(system.doctor()) if args.json else print(system.doctor_report())
    elif op == "monitor":
        monitor_status(args.json)
    elif op in {"dev", "study", "gaming", "night"}:
        profile = "development" if op == "dev" else op
        if args.off:
            incomplete = system.profile_off()
            print("Ajustes pendentes: " + ", ".join(incomplete) if incomplete else "Preferências restauradas.")
        else:
            messages = system.activate_profile(profile, not args.no_apps)
            if op in {"dev", "study"} and not args.no_apps and os.environ.get("XDG_SESSION_TYPE") == "x11":
                from .windows import Desktop
                import time
                time.sleep(1.5)
                try:
                    Desktop().tile(3 if op == "dev" else 2)
                except BasaltoError as exc:
                    messages.append(str(exc))
            print("Perfil ativo.", *messages, sep="\n")
    elif op == "backup":
        if args.list:
            for folder in backups():
                print(folder.name, "-", read(folder / "snapshot.json", {}).get("label", ""))
        else:
            print(snapshot(args.label))
    elif op == "restore":
        required_confirmation(args.yes, "Substituir as preferências atuais?")
        print("Estado anterior salvo em", restore(args.id, args.desktop))
    elif op == "clean":
        if args.organize or args.undo:
            moved, skipped = system.move_downloads(args.undo)
            print(f"{moved} arquivo(s) movido(s), {skipped} arquivo(s) ignorado(s).")
        else:
            json_out(system.downloads_plan(duplicates=True))
    elif op in {"enable", "disable"}:
        change_feature(args.feature, op == "enable")
        print(f"{args.feature}: {'ativado' if op == 'enable' else 'desativado'}.")
    elif op == "update":
        update(args.apply)
    elif op == "rollback":
        required_confirmation(args.yes, "Voltar à instalação anterior?")
        rollback()
    elif op == "config":
        if args.action == "show":
            json_out(config())
        elif args.path is None:
            raise BasaltoError("Informe o caminho do arquivo JSON.")
        elif args.action == "export":
            if args.path.exists() or args.path.is_symlink():
                raise BasaltoError("Escolha um destino que ainda não exista.")
            write(args.path, config())
            print(args.path)
        else:
            incoming = read(args.path)
            if not isinstance(incoming, dict):
                raise BasaltoError("Arquivo de configuração inválido.")
            required_confirmation(args.yes, "Substituir a configuração Basalto atual?")
            import_config(incoming)
    elif op == "clipboard":
        if args.action == "watch":
            clipboard.watch()
        elif args.action == "search":
            json_out(clipboard.search(args.value))
        elif args.action == "copy":
            clipboard.copy_item(int(args.value))
        elif args.action == "pin":
            clipboard.pin(int(args.value))
        elif args.action == "clear":
            required_confirmation(args.yes, "Limpar o histórico local?")
            clipboard.clear()
        elif args.action == "format":
            print(clipboard.format_text(sys.stdin.read(), args.value))
    elif op in {"window", "session", "terminal"}:
        from .windows import Desktop
        desktop = Desktop()
        if op == "session":
            if args.action == "save":
                print(f"{desktop.session_save(args.name)} janela(s) registrada(s).")
            else:
                moved, missing = desktop.session_restore(args.name, not args.existing)
                print(f"{moved} janela(s) restaurada(s), {missing} indisponível(is).")
        elif op == "terminal":
            desktop.terminal()
        elif args.action == "tile":
            print(f"{desktop.tile(args.count, args.region, args.xid)} janela(s) organizada(s).")
        elif args.action == "center":
            desktop.center(args.xid)
        elif args.action == "above":
            desktop.above(args.xid)
        elif args.action == "pip":
            desktop.pip(args.corner, args.xid)
        else:
            desktop.move_monitor(1 if args.action == "next" else -1, args.xid)
    elif op == "launcher":
        from .launcher import show
        show()
    elif op == "gui":
        from .control import show
        show()
    elif op == "timer":
        from .control import show_timer
        show_timer()
    elif op == "capture":
        from .capture import capture
        from .ui_base import Gtk
        capture()
        Gtk.main()
    elif op == "daemon":
        from .daemon import serve
        serve()


def main():
    root = parser()
    args = root.parse_args()
    if args.operation is None or args.operation == "help":
        root.print_help()
        return 0
    try:
        dispatch(args)
    except (BasaltoError, OSError, ValueError, EOFError) as exc:
        print(f"{CLI_NAME}: {exc}", file=sys.stderr)
        return 1
    return 0

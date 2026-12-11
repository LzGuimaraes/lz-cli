"""Interface de linha de comando do Lz."""

import argparse
import json
import os
import sqlite3
import sys
import traceback
from pathlib import Path

from . import CLI_NAME, __version__, clipboard, system
from .backends import session, x11
from .core import (LzError, DEFAULT, HOME, STATE, backups, config, export_json, import_config, read,
                   require_feature, restore, run, safe_text, save_config, snapshot, unit)
from .help_view import ArgumentParser


FEATURES = {
    "circular": "passagem-telas.service",
    "clipboard": "lz-clipboard.service",
    "desktop": "lz-desktop.service",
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
        raise LzError("Recurso desconhecido: circular, clipboard ou desktop.")
    if enabled and feature in {"clipboard", "circular"} and not x11():
        raise LzError("Este recurso requer uma sessão X11.")
    if enabled and feature == "circular":
        from .install import install_circular
        install_circular()
    unit("enable" if enabled else "disable", FEATURES[feature])
    if feature == "clipboard":
        clipboard.enabled(enabled)
    unit("start" if enabled else "stop", FEATURES[feature])


def parser(focused=None):
    root = ArgumentParser(prog=CLI_NAME, description="Ferramentas do desktop Lz")
    root.commands = []
    root.command_parsers = {}
    root.add_argument("--version", action="version", version=__version__)
    root.add_argument("--debug", action="store_true", help="Mostrar detalhes técnicos em caso de erro")
    sub = root.add_subparsers(dest="operation", title="comandos", metavar="comando")
    def add(name, description):
        root.commands.append((name, description))
        child = sub.add_parser(name, help=description, description=description)
        child.add_argument("--debug", action="store_true", default=argparse.SUPPRESS,
                           help="Mostrar detalhes técnicos em caso de erro")
        root.command_parsers[name] = child
        return child
    for name, description in (("status", "Recursos e métricas"), ("doctor", "Diagnóstico do sistema"),
                              ("monitor", "Gerenciar monitores")):
        item = add(name, description)
        item.add_argument("--json", action="store_true", help="Imprimir JSON")
    profiles = {"dev": "Desenvolvimento", "study": "Estudo e concentração", "gaming": "Jogos", "night": "Modo noturno"}
    for name, title in profiles.items():
        item = add(name, title)
        item.add_argument("--off", action="store_true", help="Restaurar preferências do perfil aberto")
        item.add_argument("--no-apps", action="store_true", help="Aplicar somente preferências")
    add("launcher", "Abrir a central de comandos")
    add("gui", "Abrir o Lz Control Center")
    item = add("ai", "Assistente Lz Intelligence")
    if focused in {None, "ai"}:
        from .ai.cli import register as register_ai
        register_ai(item)
    item = add("terminal", "Alternar o terminal flutuante")
    styling = item.add_mutually_exclusive_group()
    styling.add_argument("--style", action="store_true", help="Aplicar a aparência azul do Terminal")
    styling.add_argument("--restore-style", action="store_true", help="Restaurar a aparência anterior do Terminal")
    add("capture", "Selecionar uma região da tela")
    add("timer", "Abrir temporizador ou cronômetro")
    add("daemon", "Executar tarefas da sessão")
    item = add("backup", "Criar ou listar snapshots")
    item.add_argument("--list", action="store_true")
    item.add_argument("--label", default="manual")
    item = add("restore", "Restaurar um snapshot")
    item.add_argument("id")
    item.add_argument("--desktop", action="store_true", help="Incluir preferências gráficas e tema")
    item.add_argument("--yes", action="store_true", help="Confirmar substituição das preferências")
    item = add("clean", "Organizar Downloads com revisão")
    mode = item.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="Listar sugestões e duplicados")
    mode.add_argument("--organize", action="store_true", help="Mover arquivos elegíveis para categorias")
    mode.add_argument("--undo", action="store_true", help="Desfazer movimentos que ainda correspondam ao arquivo")
    for name in ("enable", "disable"):
        item = add(name, "Ativar um recurso" if name == "enable" else "Desativar um recurso")
        item.add_argument("feature", choices=sorted(set(FEATURES) | set(DEFAULT["features"])))
    item = add("update", "Instalar a versão local")
    item.add_argument("--apply", action="store_true", help="Aplicar a versão local")
    item = add("rollback", "Voltar à versão anterior")
    item.add_argument("--yes", action="store_true", help="Confirmar a troca de versão")
    item = add("install", "Verificar ou instalar o Lz na conta")
    mode = item.add_mutually_exclusive_group()
    mode.add_argument("--full", action="store_true", help="Instalar CLI e integração com o GNOME")
    mode.add_argument("--minimal", action="store_true", help="Instalar somente a CLI")
    mode.add_argument("--graphical", action="store_true", help="Instalar CLI e painel sem serviços de sessão")
    mode.add_argument("--gui", action="store_true", help="Abrir o instalador gráfico")
    item.add_argument("--check", action="store_true", help="Inspecionar dependências sem instalar")
    item.add_argument("--yes", action="store_true", help="Confirmar instalação")
    item = add("uninstall", "Remover a instalação da conta")
    item.add_argument("--yes", action="store_true", help="Confirmar remoção")
    add("platform", "Detectar distribuição, desktop e capacidades")
    item = add("search", "Pesquisar nomes, conteúdo e metadados locais")
    if focused in {None, "search"}:
        from .smartsearch import register
        register(item)
    item = add("versions", "Guardar e recuperar versões de arquivos")
    if focused in {None, "versions"}:
        from .versions import register
        register(item)
    item = add("dev-center", "Consultar projetos e ferramentas de desenvolvimento")
    if focused in {None, "dev-center"}:
        from .dev_center import register
        register(item)
    add("notes", "Abrir notas rápidas")
    item = add("export", "Exportar um perfil portátil")
    item.add_argument("path", type=Path, metavar="PERFIL.json")
    item.add_argument("--desktop", action="store_true", help="Incluir ajustes portáteis do GNOME e do dock")
    item = add("import", "Revisar ou aplicar um perfil portátil")
    item.add_argument("path", type=Path, metavar="PERFIL.json")
    item.add_argument("--apply", action="store_true", help="Aplicar depois da prévia")
    item.add_argument("--yes", action="store_true", help="Confirmar a aplicação")
    sub.add_parser("circular-watch", description=argparse.SUPPRESS)
    item = add("window", "Mover e organizar janelas")
    item.add_argument("action", choices=("tile", "center", "next", "previous", "above", "pip"))
    item.add_argument("count", nargs="?", type=int, choices=(2, 3, 4), default=2)
    item.add_argument("--region", type=int, help="Aplicar uma região à janela ativa")
    item.add_argument("--xid", type=int, help="Selecionar uma janela X11")
    item.add_argument("--corner", default="bottom-right", choices=("bottom-right", "bottom-left", "top-right", "top-left"))
    item = add("session", "Salvar ou restaurar layouts")
    item.add_argument("action", choices=("save", "restore"))
    item.add_argument("name", nargs="?", default="sessao")
    item.add_argument("--existing", action="store_true", help="Usar somente janelas já abertas")
    item = add("clipboard", "Histórico local de cópias")
    item.add_argument("action", choices=("search", "watch", "copy", "pin", "clear", "format"))
    item.add_argument("value", nargs="?", default="")
    item.add_argument("--yes", action="store_true", help="Confirmar limpeza do histórico")
    item = add("config", "Ver, exportar e importar ajustes")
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
    if not sys.stdin.isatty():
        raise LzError("A operação requer confirmação.",
                      hint="Use --yes se já revisou e quer confirmar a operação.")
    try:
        answer = input(f"{question} [s/N] ")
    except EOFError as exc:
        raise LzError("Operação cancelada.") from exc
    if answer.strip().casefold() not in {"s", "sim"}:
        raise LzError("Operação cancelada.")


def clipboard_item_id(value):
    try:
        identity = int(value)
    except ValueError:
        identity = 0
    if not 1 <= identity <= 2 ** 63 - 1:
        raise LzError("Informe um ID numérico positivo para o item do clipboard.",
                      hint="Use lz clipboard search para consultar os IDs disponíveis.", status=2)
    return identity


def tool_status(as_json):
    features = config()["features"]
    data = system.metrics()
    units = {}
    for key, name in FEATURES.items():
        result = system.optional("systemctl", "--user", "show", "--property=ActiveState", "--value", name)
        units[key] = result or "indisponível"
    units.update({name: "active" if enabled else "disabled" for name, enabled in features.items()})
    data.update({"version": __version__, "session": session(),
                 "features": units, "profile": read(system.PROFILE_STATE, {}).get("name")})
    if as_json:
        json_out(data)
    else:
        print(f"Lz {__version__} · sessão {data['session']} · perfil {data['profile'] or 'nenhum'}")
        print(f"CPU {data['cpu']:g}% · RAM {system.gib(data['memory_used'])} · Disco livre {system.gib(data['disk_free'])}")
        for name, status in units.items():
            print(f"{name}: {status}")


def monitor_status(as_json):
    if x11():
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
    json_out({"backend": session(), "monitors": screens})


def latest_installation():
    receipt = read(STATE / "installation.json", {})
    if not receipt.get("source"):
        raise LzError("O Lz precisa estar instalado para atualizar ou reverter.")
    return receipt


def update(apply):
    receipt = latest_installation()
    source = Path(receipt["source"])
    from .install import system_revision
    revision = system_revision(source)
    if not apply:
        config_rev = latest_installation().get("revision")
        print(f"Instalada: {config_rev}. Código local: {revision}. Use {CLI_NAME} update --apply para instalar.")
        return
    if receipt.get("mode") in {"minimal", "graphical"}:
        from .install import install_minimal
        install_minimal(source, mode=receipt["mode"])
    else:
        result = run(sys.executable, str(source / "scripts/install.py"), timeout=35)
        print(result.stdout.strip())


def rollback():
    receipt = latest_installation()
    if not receipt.get("previous"):
        raise LzError(f"Ainda não existe uma versão anterior do aplicativo. Use {CLI_NAME} backup --list para snapshots.")
    from .install import switch_release
    switch_release(receipt)


def installation_source():
    checkout = Path(__file__).resolve().parents[1]
    receipt = read(STATE / "installation.json", {})
    return Path(receipt.get("source", checkout)) if not (checkout / "scripts/install.py").is_file() else checkout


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
            if incomplete:
                raise LzError("Ajustes ainda pendentes: " + ", ".join(incomplete) + ".",
                              hint=f"Confira a sessão gráfica e tente lz {op} --off novamente.")
            print("Preferências restauradas.")
        else:
            messages = system.activate_profile(profile, not args.no_apps)
            if op in {"dev", "study"} and not args.no_apps and x11():
                from .windows import Desktop
                import time
                time.sleep(1.5)
                try:
                    Desktop().tile(3 if op == "dev" else 2)
                except LzError as exc:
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
    elif op == "ai":
        from .ai.cli import dispatch as dispatch_ai
        dispatch_ai(args)
    elif op == "platform":
        from .platform_info import probe
        json_out(probe())
    elif op == "search":
        from .smartsearch import execute
        json_out(execute(args))
    elif op == "versions":
        from .versions import execute
        result = execute(args)
        if isinstance(result, str):
            print(safe_text(result))
        elif result is not None:
            json_out(result)
    elif op == "dev-center":
        from .dev_center import dispatch as dev_dispatch
        dev_dispatch(args)
    elif op == "notes":
        from .productivity_ui import show_notes
        show_notes()
    elif op == "install":
        from .install import install, install_minimal
        from .platform_info import install_check
        if args.gui:
            from .installer_ui import show
            show(installation_source())
            return
        mode = "full" if args.full else "graphical" if args.graphical else "minimal"
        report = install_check(mode)
        if args.check:
            json_out(report)
            return
        if report["missing"]:
            raise LzError("Dependências indisponíveis: " + ", ".join(report["missing"]) + ".",
                          hint="Execute lz install --check com o modo desejado.")
        required_confirmation(args.yes, f"Aplicar a instalação {mode}?")
        source = installation_source()
        if args.full:
            from .migration import migrate_existing
            with migrate_existing():
                install(source)
        else:
            install_minimal(source, mode=mode)
    elif op == "uninstall":
        from .install import uninstall
        required_confirmation(args.yes, "Remover a instalação do Lz desta conta?")
        uninstall()
    elif op == "export":
        from .portable import create
        create(args.path, args.desktop)
        print(args.path)
    elif op == "import":
        from .portable import apply, preview
        if args.yes and not args.apply:
            raise LzError("--yes requer --apply.", status=2)
        changes, warnings = preview(args.path)
        for key, before, after in changes:
            print(f"{'.'.join(key)}: {json.dumps(before)} → {json.dumps(after)}")
        for warning in warnings:
            print(warning)
        if not changes:
            print("As preferências correspondem ao perfil.")
        elif args.apply:
            required_confirmation(args.yes, "Aplicar as alterações exibidas?")
            print("Estado anterior salvo em", apply(changes))
    elif op == "circular-watch":
        from .circular_x11 import main
        main()
    elif op == "config":
        if args.action == "show":
            if args.path is not None:
                raise LzError("A ação show não recebe um caminho.", hint="Use lz config --help.", status=2)
            json_out(config())
        elif args.path is None:
            raise LzError("Informe o caminho do arquivo JSON.",
                          hint=f"Use lz config {args.action} CAMINHO.json.", status=2)
        elif args.action == "export":
            try:
                export_json(args.path, config())
            except FileExistsError as exc:
                raise LzError(f"O destino já existe: {args.path}.", hint="Escolha outro nome para exportar.") from exc
            print(args.path)
        else:
            incoming = read(args.path, required=True)
            if not isinstance(incoming, dict):
                raise LzError("Arquivo de configuração inválido.")
            required_confirmation(args.yes, "Substituir a configuração Lz atual?")
            import_config(incoming)
    elif op == "clipboard":
        if args.action in {"watch", "clear"} and args.value:
            raise LzError(f"A ação {args.action} não recebe um valor.",
                          hint="Use lz clipboard --help.", status=2)
        if args.action == "watch":
            clipboard.watch()
        elif args.action == "search":
            json_out(clipboard.search(args.value))
        elif args.action == "copy":
            clipboard.copy_item(clipboard_item_id(args.value))
        elif args.action == "pin":
            clipboard.pin(clipboard_item_id(args.value))
        elif args.action == "clear":
            required_confirmation(args.yes, "Limpar o histórico local?")
            clipboard.clear()
        elif args.action == "format":
            if args.value not in clipboard.FORMATS:
                raise LzError("Informe um formato de clipboard válido.",
                              hint="Opções: " + ", ".join(clipboard.FORMATS) + ".", status=2)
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


def print_error(command, error, debug=False):
    if isinstance(error, LzError):
        message, hint, status = str(error), error.hint, error.status
    elif isinstance(error, sqlite3.Error):
        message, hint, status = (f"Falha no banco local do clipboard: {error}.",
                                 "Confira o arquivo clipboard.sqlite no diretório de estado do Lz.", 1)
    elif isinstance(error, ImportError):
        name = getattr(error, "name", None)
        message = f"Dependência indisponível: {name}." if name else "Uma dependência do Lz não pôde ser carregada."
        hint, status = "Confira os pré-requisitos em INSTALL.md. Use lz --debug para ver a causa.", 1
    elif isinstance(error, OSError):
        path = f" em {error.filename}" if error.filename else ""
        message, hint, status = (f"Falha de acesso{path}: {error.strerror or type(error).__name__}.",
                                 "Confira se o caminho existe e se sua conta tem acesso.", 1)
    else:
        message, hint, status = (f"Falha inesperada ({type(error).__name__}).",
                                 f"Use lz --debug {command or 'status'} para obter detalhes.", 1)
    name = f"{CLI_NAME} {command}" if command else CLI_NAME
    message = "".join(char if char.isprintable() else " " for char in message)
    print(f"{name}: {message}", file=sys.stderr)
    if hint:
        print("Dica: " + "".join(char if char.isprintable() else " " for char in hint), file=sys.stderr)
    if debug:
        traceback.print_exception(error, file=sys.stderr)
    return status


def close_broken_stdout():
    try:
        with open(os.devnull, "wb") as sink:
            os.dup2(sink.fileno(), sys.stdout.fileno())
    except (AttributeError, OSError):
        pass


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    command = next((value for value in argv if not value.startswith("-")), None)
    root = parser(focused=command or "")
    root.context = root.command_parsers.get(command)
    args = None
    try:
        try:
            args = root.parse_args(argv)
        except SystemExit as exc:
            sys.stdout.flush()
            return exc.code
        if args.operation is None or args.operation == "help":
            root.print_help()
        else:
            dispatch(args)
        sys.stdout.flush()
    except BrokenPipeError:
        close_broken_stdout()
    except KeyboardInterrupt:
        print(f"{CLI_NAME}: Operação interrompida.", file=sys.stderr)
        return 130
    except Exception as exc:
        return print_error(args.operation if args else None, exc, bool(args and args.debug))
    return 0

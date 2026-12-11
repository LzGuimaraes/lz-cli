"""Comandos de Lz Intelligence no mesmo parser da CLI."""

from . import PROVIDERS, TASKS


def register(parser):
    commands = parser.add_subparsers(dest="ai_action", title="ações", metavar="ação")
    commands.add_parser("gui", help="Abrir o assistente gráfico")
    commands.add_parser("status", help="Mostrar seleção e privacidade locais")
    item = commands.add_parser("providers", help="Listar provedores e consultar catálogos")
    item.add_argument("--models", choices=PROVIDERS, metavar="PROVEDOR")
    item.add_argument("--yes", action="store_true", help="Autorizar a consulta ao catálogo")
    item = commands.add_parser("config", help="Configurar Lz Intelligence")
    for name, help_text in (("enable", "Ativação"), ("local-only", "Somente Ollama"),
                            ("history", "Histórico local"), ("strict-router", "Roteamento ZDR no OpenRouter")):
        group = item.add_mutually_exclusive_group()
        group.add_argument("--" + name, dest=name.replace("-", "_"), action="store_true", default=None,
                           help="Ativar " + help_text.lower())
        opposite = "disable" if name == "enable" else "no-" + name
        group.add_argument("--" + opposite, dest=name.replace("-", "_"), action="store_false",
                           help="Desativar " + help_text.lower())
    item.add_argument("--provider", choices=PROVIDERS)
    item.add_argument("--model", help="Modelo do provedor selecionado")
    keys = item.add_mutually_exclusive_group()
    keys.add_argument("--credential", choices=("groq", "gemini", "openrouter"), help="Salvar chave no chaveiro")
    keys.add_argument("--forget-credential", choices=("groq", "gemini", "openrouter"), help="Remover chave do chaveiro")
    for name, description in TASKS.items():
        item = commands.add_parser(name, help=description)
        item.add_argument("text", nargs="*", metavar="TEXTO")
        item.add_argument("--provider", choices=PROVIDERS)
        item.add_argument("--model")
        item.add_argument("--preview", action="store_true", help="Exibir o conteúdo sem enviar")
        item.add_argument("--yes", action="store_true", help="Autorizar o envio ao destino exibido")
        item.add_argument("--allow-paid", action="store_true", help="Autorizar cobrança OpenRouter nesta consulta")
        item.add_argument("--fallback", choices=PROVIDERS, help="Autorizar outro provedor em caso de falha transitória")
        item.add_argument("--fallback-model", help="Modelo do provedor de fallback")


def confirm(question, yes):
    import sys

    from ..core import LzError
    if yes:
        return
    try:
        with open("/dev/tty", "r", encoding="utf-8") as terminal:
            print(question + " [s/N] ", end="", file=sys.stderr, flush=True)
            answer = terminal.readline()
    except OSError:
        raise LzError("Confirmação interativa indisponível.",
                      hint="Use --preview para revisar e --yes para autorizar a mesma consulta.") from None
    if answer.strip().casefold() not in {"s", "sim"}:
        raise LzError("Consulta cancelada.")


def source_text(args):
    import sys

    from ..core import LzError
    from .service import MAX_INPUT

    text = " ".join(args.text)
    if not sys.stdin.isatty() and not text:
        text = sys.stdin.read(MAX_INPUT + 1)
        if len(text.encode()) > MAX_INPUT:
            raise LzError("A entrada padrão deve ter até 64 KiB.")
    return augment(args.ai_action, text)


def augment(task, text):
    import json
    import re

    if task == "doctor":
        from ..platform_info import probe
        from ..system import metrics
        report = probe()
        summary = {key: report[key] for key in ("distribution", "desktop_versions", "session", "capabilities")}
        summary["metrics"] = metrics()
        text = "\n".join(filter(None, (text, json.dumps(summary, ensure_ascii=False, indent=2))))
    if task == "find" and text:
        from ..search import files, normalize
        ignored = {"encontre", "procure", "ache", "arquivo", "arquivos", "um", "uma", "meus",
                   "minhas", "sobre", "que", "com", "de", "da", "do", "os", "as", "no", "na",
                   "onde", "esta", "estao", "find", "file", "files", "the"}
        keywords = [token for token in re.findall(r"[\w.-]+", normalize(text))[:20]
                    if len(token) >= 2 and token not in ignored]
        matches = files(" ".join(keywords), limit=12)
        text += "\n\nResultados locais por nome:\n" + "\n".join(map(str, matches))
    return text


def configure(args, prefs):
    from getpass import getpass
    from .credentials import credential
    from .service import model_id, save

    if args.credential:
        confirm("Salvar a chave no chaveiro desta conta?", False)
        credential(args.credential, "store", getpass("Chave da API: "))
    if args.forget_credential:
        confirm("Remover a chave selecionada do chaveiro?", False)
        credential(args.forget_credential, "clear")
    for field, value in (("enabled", args.enable), ("provider", args.provider), ("history", args.history),
                         ("local_only", args.local_only), ("strict_router", args.strict_router)):
        if value is not None:
            prefs[field] = value
    if args.model is not None:
        prefs["models"][prefs["provider"]] = model_id(args.model)
    save(prefs)


def dispatch(args):
    import json
    import shutil
    import sys
    from ..core import LzError
    from . import service
    from .transport import ProviderError

    action = args.ai_action
    if action in {None, "gui"}:
        if action is None and not (sys.stdin.isatty() and sys.stdout.isatty()):
            raise LzError("Escolha uma ação de IA.", hint="Use lz ai --help ou lz ai gui.")
        from .window import show
        show()
        return
    prefs = service.settings()
    if action in {"config", "status", "providers"}:
        if action == "config":
            configure(args, prefs)
        if action == "providers" and args.models:
            service.require_provider(args.models, prefs)
            if args.models not in {"ollama", "codex"}:
                confirm(f"Consultar o catálogo de {PROVIDERS[args.models]} usando a chave do chaveiro?", args.yes)
            result = service.models(args.models)
        elif action == "providers":
            result = {"providers": PROVIDERS, "codex_cli": bool(shutil.which("codex")),
                      "ollama_cli": bool(shutil.which("ollama")),
                      "ollama_suggestions": service.http_providers.LOCAL_RECOMMENDATIONS}
        else:
            result = prefs
        print(json.dumps(result, ensure_ascii=True, indent=2))
        return

    provider = args.provider or prefs["provider"]
    service.require_provider(provider, prefs)
    text = source_text(args)
    query = service.prepare(action, text, provider=provider, model=args.model, allow_paid=args.allow_paid)
    fallback = None
    if args.fallback_model and not args.fallback:
        raise LzError("--fallback-model requer --fallback.", status=2)
    if args.fallback:
        if args.fallback == provider:
            raise LzError("O fallback deve usar outro provedor.", status=2)
        fallback = service.prepare(action, text, provider=args.fallback, model=args.fallback_model)
    if args.preview:
        print(query.preview())
        if fallback:
            print("Fallback")
            print(fallback.preview())
        return
    print(query.preview(), file=sys.stderr)
    if fallback:
        print("Fallback autorizado somente na primeira falha transitória sem resposta", file=sys.stderr)
        print(fallback.preview(), file=sys.stderr)
    confirm("Autorizar os destinos exibidos?", args.yes)
    streamed = False

    def emit(chunk):
        nonlocal streamed
        streamed = True
        print(chunk, end="", flush=True)

    try:
        result = service.send(query, approved=True, on_text=emit)
    except ProviderError as exc:
        if not fallback or not exc.retryable or streamed:
            if exc.limits:
                print(json.dumps({"limites": exc.limits}, ensure_ascii=True), file=sys.stderr)
            raise
        print(f"Tentando o fallback autorizado {PROVIDERS[fallback.provider]}.", file=sys.stderr)
        result = service.send(fallback, approved=True, on_text=emit)
    print()
    if result["usage"] or result["limits"]:
        print(json.dumps({"consumo": result["usage"], "limites": result["limits"]}, ensure_ascii=True), file=sys.stderr)

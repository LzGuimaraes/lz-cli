"""Diagnóstico, Downloads, áudio e perfis sem privilégios de sistema."""

import hashlib
import json
import os
import platform
import re
import shutil
import signal
import stat
import subprocess
import time
from collections import Counter, defaultdict
from pathlib import Path

from .core import BasaltoError, HOME, STATE, audit, config, launch, read, require_feature, run, save_config, unit, write


CATEGORIES = {
    "Documentos": {"pdf", "txt", "md", "doc", "docx", "odt", "ppt", "pptx", "xlsx", "ods", "csv", "epub"},
    "Imagens": {"png", "jpg", "jpeg", "webp", "gif", "svg", "heic", "avif"},
    "Vídeos": {"mp4", "webm", "mkv", "mov", "avi"},
    "Áudio": {"mp3", "ogg", "flac", "m4a", "wav"},
    "Compactados": {"zip", "7z", "rar", "gz", "xz", "bz2", "tar", "zst"},
    "Instaladores": {"deb", "rpm", "appimage", "iso", "dmg", "msi"},
    "Código": {"py", "js", "ts", "html", "css", "json", "xml", "sql", "sh", "patch"},
}


def optional(*args, timeout=4):
    try:
        output = run(*args, timeout=timeout, check=False)
    except BasaltoError:
        return None
    return output.stdout.strip() if output.returncode == 0 else None


def metrics():
    import psutil
    disk = shutil.disk_usage("/")
    memory = psutil.virtual_memory()
    return {
        "cpu": psutil.cpu_percent(interval=.12),
        "memory_used": memory.total - memory.available,
        "memory_total": memory.total,
        "disk_free": disk.free, "disk_total": disk.total,
        "uptime": int(time.time() - psutil.boot_time()),
    }


def gib(size):
    return f"{size / 1024 ** 3:.1f} GiB"


def processes(interval=.18):
    import psutil
    processes = list(psutil.process_iter(["pid", "name", "username", "memory_percent", "create_time"]))
    for proc in processes:
        try:
            proc.cpu_percent(None)
        except psutil.Error:
            continue
    time.sleep(interval)
    output = []
    for proc in processes:
        try:
            output.append({**proc.info, "cpu": proc.cpu_percent(None)})
        except psutil.Error:
            continue
    return sorted(output, key=lambda row: (row["cpu"], row["memory_percent"] or 0), reverse=True)


def terminate(pid, created):
    import psutil
    try:
        proc = psutil.Process(pid)
        if proc.uids().real != os.getuid() or pid in {1, os.getpid(), os.getppid()}:
            raise BasaltoError("Somente processos desta conta podem ser encerrados.")
        if not created or proc.create_time() != created:
            raise BasaltoError("O processo mudou desde a confirmação.")
        proc.send_signal(signal.SIGTERM)
    except psutil.Error as exc:
        raise BasaltoError("O processo encerrou ou não aceita encerramento por esta conta.") from exc
    audit("SIGTERM", pid=pid)


def smart_cache():
    from gi.repository import Gio, GLib
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
        response = bus.call_sync("org.freedesktop.UDisks2", "/org/freedesktop/UDisks2",
                                 "org.freedesktop.DBus.ObjectManager", "GetManagedObjects", None,
                                 None, Gio.DBusCallFlags.NONE, 2500, None)
    except GLib.Error:
        return []
    objects, = response.unpack()
    reports = []
    for interfaces in objects.values():
        nvme = interfaces.get("org.freedesktop.UDisks2.NVMe.Controller")
        ata = interfaces.get("org.freedesktop.UDisks2.Drive.Ata")
        source = nvme if nvme is not None else ata
        if not source or not source.get("SmartUpdated"):
            continue
        if nvme is not None:
            warnings = nvme.get("SmartCriticalWarning", [])
            health = "alertas " + ", ".join(warnings) if warnings else "sem alertas críticos no registro"
            hours = nvme.get("SmartPowerOnHours")
        else:
            health = "falha indicada" if ata.get("SmartFailing") else "sem falha indicada"
            hours = (ata.get("SmartPowerOnSeconds") or 0) // 3600
        temperature = source.get("SmartTemperature")
        details = [health]
        if temperature and temperature > 250:
            details.append(f"{temperature - 273.15:.1f} °C")
        if hours:
            details.append(f"{hours} h ligado")
        reports.append(f"SMART {'NVMe' if nvme is not None else 'ATA'} (UDisks): " + " · ".join(details))
    return reports


def doctor():
    import psutil
    stats = metrics()
    rows = processes()[:8]
    temperatures = []
    for chip, readings in psutil.sensors_temperatures().items():
        for sensor in readings:
            if sensor.current is not None:
                temperatures.append(f"{chip} {sensor.label or 'sensor'}: {sensor.current:g} °C")
    connections = optional("ss", "-H", "-tun")
    net = Counter(line.split()[1] for line in (connections or "").splitlines() if len(line.split()) > 1)
    nvme = []
    for controller in Path("/sys/class/nvme").glob("nvme*"):
        try:
            nvme.append(f"{controller.name}: {(controller / 'state').read_text().strip()}")
        except OSError:
            continue
    smart = smart_cache()
    if shutil.which("smartctl"):
        for device in (entry for entry in Path("/sys/block").iterdir() if entry.name.startswith("nvme")):
            result = run("smartctl", "-H", f"/dev/{device.name}", check=False)
            smart.extend(line.strip() for line in result.stdout.splitlines()
                         if "Health" in line or "health" in line)
    failed = optional("systemctl", "--failed", "--no-legend", "--plain")
    failed_user = optional("systemctl", "--user", "--failed", "--no-legend", "--plain")
    warnings = optional("journalctl", "--user", "--boot", "-p", "warning", "-n", "12",
                        "--no-pager", "-o", "short-iso")
    from .clipboard import private_text
    warnings = "\n".join("[linha omitida por conter indicação sensível]" if private_text(line) else line
                         for line in (warnings or "").splitlines())
    recommendations = []
    if stats["disk_free"] / stats["disk_total"] < .15:
        recommendations.append("O SSD tem menos de 15% livres. Use o modo de simulação de Downloads para identificar arquivos grandes.")
    if stats["memory_used"] / stats["memory_total"] > .84:
        recommendations.append("A RAM está sob pressão. Revise os processos com maior consumo antes de fechar aplicativos.")
    if not smart:
        recommendations.append("O sistema não apresentou dados SMART legíveis. O estado do controlador não mede desgaste.")
    elif any("alertas " in item and "sem alertas " not in item or "falha indicada" in item and "sem falha" not in item for item in smart):
        recommendations.append("Os dados SMART incluem um alerta. Priorize o backup e verifique o dispositivo.")
    if platform.freedesktop_os_release().get("VERSION_ID") == "25.04":
        recommendations.append("O Ubuntu 25.04 chegou ao fim do suporte em janeiro de 2026. Planeje uma migração LTS quando decidir atualizar.")
    return {
        "system": platform.freedesktop_os_release().get("PRETTY_NAME"), "metrics": stats,
        "processes": [{key: row[key] for key in ("pid", "name", "cpu", "memory_percent")} for row in rows],
        "temperature": temperatures, "connections": None if connections is None else dict(net),
        "boot": optional("systemd-analyze", "time"), "controllers": nvme, "smart": smart,
        "failed": failed, "failed_user": failed_user, "warnings": warnings, "recommendations": recommendations,
    }


def doctor_report():
    report = doctor()
    data = report["metrics"]
    return "\n".join([
        report["system"] or "Linux",
        f"CPU {data['cpu']:g}% · RAM {gib(data['memory_used'])} / {gib(data['memory_total'])} · SSD {gib(data['disk_free'])} livres",
        "", "Temperaturas", *(report["temperature"] or ["Sensores indisponíveis."]),
        "", "Processos com maior consumo",
        *(f"{row['pid']:>7}  {row['name']}  CPU {row['cpu']:g}%  RAM {(row['memory_percent'] or 0):.1f}%"
          for row in report["processes"]),
        "", "Conexões por estado", str(report["connections"]) if report["connections"] is not None else "Indisponível",
        "", "Inicialização", report["boot"] or "Medição indisponível.",
        "", "SSD", *(report["controllers"] + report["smart"] or ["Diagnóstico do dispositivo indisponível."]),
        "", "Serviços de sistema com falhas", report["failed"] or "Sem falhas listadas ou sem acesso.",
        "", "Serviços da conta com falhas", report["failed_user"] or "Sem falhas listadas ou sem acesso.",
        "", "Avisos recentes da sessão", report["warnings"] or "Sem avisos acessíveis.",
        "", "Recomendações", *report["recommendations"],
    ])


def downloads_root():
    path = optional("xdg-user-dir", "DOWNLOAD")
    root = Path(path) if path else HOME / "Downloads"
    if root == HOME or not root.is_dir():
        raise BasaltoError("A pasta Downloads precisa estar configurada e disponível.")
    return root.resolve()


def category(path):
    extension = path.suffix.lower().lstrip(".")
    return next((name for name, known in CATEGORIES.items() if extension in known), None)


def digest(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise OSError("Arquivo não regular.")
        return hashlib.file_digest(stream, "sha256").hexdigest()


def downloads_plan(root=None, duplicates=False):
    require_feature("downloads")
    root = root or downloads_root()
    age = max(1, min(24 * 365, int(config()["downloads"]["minimum_age_hours"]))) * 3600
    plan, sizes, large = [], defaultdict(list), []
    for path in root.iterdir():
        try:
            info = path.stat(follow_symlinks=False)
        except OSError:
            continue
        if not stat.S_ISREG(info.st_mode) or path.name.startswith("."):
            continue
        label = category(path)
        if info.st_size >= 250 * 1024 ** 2:
            large.append({"file": path.name, "size": info.st_size})
        if duplicates and info.st_size > 0:
            sizes[info.st_size].append(path)
        if label and time.time() - info.st_mtime > age:
            dest = root / label / path.name
            plan.append({"from": path.name, "to": str(dest.relative_to(root)),
                         "collision": dest.exists() or dest.is_symlink()})
    matches = []
    for paths in sizes.values():
        if len(paths) < 2:
            continue
        same = defaultdict(list)
        for path in paths:
            try:
                same[digest(path)].append(path.name)
            except OSError:
                continue
        matches.extend(sorted(group) for group in same.values() if len(group) > 1)
    return {"moves": sorted(plan, key=lambda item: item["from"].lower()), "duplicates": matches,
            "large": sorted(large, key=lambda entry: -entry["size"])}


def move_downloads(undo=False):
    root = downloads_root()
    journal = STATE / "downloads-moves.json"
    previous = read(journal, [])
    planned = list(reversed(previous)) if undo else downloads_plan(root)["moves"]
    moved, skipped, remaining = [], [], list(previous)
    for entry in planned:
        original = Path(entry["from"])
        proposed = Path(entry["to"])
        if (original.name != str(original) or proposed.parts != (category(original), original.name)
                or entry.get("collision")):
            skipped.append(str(original))
            continue
        src, dest = (root / proposed, root / original) if undo else (root / original, root / proposed)
        try:
            info = src.stat(follow_symlinks=False)
            if not stat.S_ISREG(info.st_mode) or dest.parent.is_symlink() or src.parent.is_symlink():
                raise OSError("Origem ou destino inválido.")
            if undo and (entry.get("inode") != info.st_ino or entry.get("device") != info.st_dev):
                raise OSError("O arquivo organizado foi substituído.")
            dest.parent.mkdir(exist_ok=True)
            os.link(src, dest, follow_symlinks=False)
            current = src.stat(follow_symlinks=False)
            if (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns) != (
                current.st_dev, current.st_ino, current.st_size, current.st_mtime_ns,
            ):
                raise OSError("A origem mudou durante a operação. Ambas as cópias foram preservadas.")
            src.unlink()
        except OSError:
            skipped.append(str(original))
            continue
        moved.append(entry)
        if undo:
            remaining.remove(entry)
        else:
            remaining.append({**entry, "inode": info.st_ino, "device": info.st_dev})
        write(journal, remaining)
    if moved:
        audit("downloads reorganizados", count=len(moved), undo=undo)
    return len(moved), len(skipped)


def audio_nodes():
    require_feature("audio")
    try:
        dump = json.loads(run("pw-dump", timeout=6).stdout)
    except ValueError as exc:
        raise BasaltoError("O PipeWire retornou uma lista de dispositivos inválida.") from exc
    nodes = []
    for entry in dump:
        if entry.get("type") != "PipeWire:Interface:Node":
            continue
        props = entry.get("info", {}).get("props", {})
        mode = props.get("media.class")
        if mode not in {"Audio/Sink", "Stream/Output/Audio"}:
            continue
        nodes.append({"id": entry["id"], "mode": mode, "serial": props.get("object.serial"),
                      "name": props.get("node.name"),
                      "label": props.get("application.name") or props.get("node.description") or props.get("node.name")})
    return nodes


def audio_volume(identity, percentage):
    run("wpctl", "set-volume", str(int(identity)), f"{max(0, min(100, int(percentage)))}%")


def audio_default(identity):
    if not any(node["id"] == int(identity) and node["mode"] == "Audio/Sink" for node in audio_nodes()):
        raise BasaltoError("Selecione uma saída de áudio ativa.")
    run("wpctl", "set-default", str(int(identity)))


def audio_route(stream, target):
    nodes = {node["id"]: node for node in audio_nodes()}
    if int(stream) not in nodes or nodes[int(stream)]["mode"] != "Stream/Output/Audio":
        raise BasaltoError("O aplicativo já não está reproduzindo áudio.")
    if int(target) not in nodes or nodes[int(target)]["mode"] != "Audio/Sink":
        raise BasaltoError("A saída escolhida já não está ativa.")
    serial = nodes[int(target)]["serial"]
    if not serial:
        raise BasaltoError("O PipeWire não informou o identificador da saída.")
    run("pw-metadata", "-n", "default", str(int(stream)), "target.object", str(int(serial)), "Spa:Id")


def audio_profile(name, identity=None, volume=None):
    if not re.fullmatch(r"[\w -]{1,40}", name):
        raise BasaltoError("Nome de perfil de áudio inválido.")
    prefs = config()
    nodes = {node["id"]: node for node in audio_nodes() if node["mode"] == "Audio/Sink"}
    if identity is not None:
        if identity not in nodes or volume is None or not 0 <= volume <= 100:
            raise BasaltoError("Escolha uma saída ativa e um volume entre 0 e 100.")
        prefs["audio_profiles"][name] = {"node": nodes[identity]["name"], "volume": volume}
        save_config(prefs)
        return
    saved = prefs["audio_profiles"].get(name)
    if not saved:
        raise BasaltoError("Perfil de áudio inexistente.")
    node = next((entry for entry in nodes.values() if entry["name"] == saved.get("node")), None)
    if node is None:
        raise BasaltoError("A saída do perfil está desconectada.")
    audio_default(node["id"])
    audio_volume(node["id"], saved["volume"])


PROFILE_STATE = STATE / "perfil-ativo.json"
NIGHT_SCHEMA = "org.gnome.settings-daemon.plugins.color"
NOTIFY_SCHEMA = "org.gnome.desktop.notifications"
POWER_DEST = "org.gnome.SettingsDaemon.Power"
POWER_PATH = "/org/gnome/SettingsDaemon/Power"
POWER_INTERFACE = "org.gnome.SettingsDaemon.Power.Screen"


def brightness(value=None):
    command = ["gdbus", "call", "--session", "--dest", POWER_DEST, "--object-path", POWER_PATH]
    if value is None:
        result = optional(*command, "--method", "org.freedesktop.DBus.Properties.Get", POWER_INTERFACE, "Brightness")
        match = re.search(r"<(-?\d+)>", result or "")
        return int(match.group(1)) if match and int(match.group(1)) >= 0 else None
    run(*command, "--method", "org.freedesktop.DBus.Properties.Set", POWER_INTERFACE, "Brightness", f"<{int(value)}>")


def profile_off():
    state = read(PROFILE_STATE, {})
    if not state:
        return []
    unavailable = []
    for schema, key, value in state.get("gsettings", []):
        if (schema, key) not in {(NOTIFY_SCHEMA, "show-banners"), (NIGHT_SCHEMA, "night-light-enabled")}:
            continue
        try:
            run("gsettings", "set", schema, key, value)
        except BasaltoError:
            unavailable.append(key)
    if state.get("power") in {"power-saver", "balanced", "performance"}:
        try:
            run("powerprofilesctl", "set", state["power"])
        except BasaltoError:
            unavailable.append("perfil de energia")
    if isinstance(state.get("brightness"), int):
        try:
            brightness(state["brightness"])
        except BasaltoError:
            unavailable.append("brilho")
    if not unavailable:
        PROFILE_STATE.unlink(missing_ok=True)
        audit("perfil desativado", name=state.get("name"))
    return unavailable


def activate_profile(name, launch_apps=True):
    profiles = config()["profiles"]
    if name not in {"development", "study", "gaming", "night"}:
        raise BasaltoError("Perfil desconhecido.")
    state = read(PROFILE_STATE, {})
    if state.get("name") == name:
        return []
    if state and profile_off():
        raise BasaltoError("O perfil anterior ainda tem ajustes pendentes.")
    state = {"name": name, "gsettings": []}
    if name in {"study", "gaming"}:
        state["gsettings"].append([NOTIFY_SCHEMA, "show-banners", run("gsettings", "get", NOTIFY_SCHEMA, "show-banners").stdout.strip()])
    if name == "night":
        state["gsettings"].append([NIGHT_SCHEMA, "night-light-enabled", run("gsettings", "get", NIGHT_SCHEMA, "night-light-enabled").stdout.strip()])
        state["brightness"] = brightness()
    if name == "gaming":
        state["power"] = optional("powerprofilesctl", "get")
    write(PROFILE_STATE, state)
    messages = []
    try:
        if name in {"study", "gaming"}:
            run("gsettings", "set", NOTIFY_SCHEMA, "show-banners", "false")
        if name == "night":
            run("gsettings", "set", NIGHT_SCHEMA, "night-light-enabled", "true")
            if state.get("brightness") is not None:
                brightness(max(10, min(100, int(profiles[name]["brightness"]))))
            else:
                messages.append("O painel não expõe ajuste de brilho.")
        if name == "gaming":
            policy = optional("powerprofilesctl", "list") or ""
            if "performance:" in policy:
                run("powerprofilesctl", "set", "performance")
            else:
                messages.append("O equipamento não oferece modo desempenho.")
        if name == "development" and launch_apps:
            projects = config()["projects"]
            path = Path(projects[0]["path"]).expanduser() if projects else HOME
            launch(["code", str(path)])
            launch(["gnome-terminal", "--working-directory", str(path)])
            launch(["x-www-browser"])
            for service in profiles[name].get("services", []):
                unit("start", service)
        if name == "study" and launch_apps:
            from .cli import executable
            for item in profiles[name].get("materials", []):
                path = Path(item).expanduser()
                if path.exists():
                    launch(["xdg-open", str(path)])
            launch([os.environ.get("BASALTO_EXEC", executable()), "timer"])
    except (BasaltoError, ValueError, OSError):
        profile_off()
        raise
    audit("perfil ativado", name=name)
    return messages

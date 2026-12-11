"""Perfis portáteis com formato versionado e valores restritos."""

import json
import math
import os
from copy import deepcopy

from . import appearance
from .backends import x11
from .core import DEFAULT, LzError, config, export_json, save_config, snapshot

MAX_BYTES = 64 * 1024
# Somente preferências tipadas. Caminhos, comandos, identificadores privados e
# gatilhos automáticos pertencem à configuração da própria máquina.
FIELDS = {
    "terminal": {"height": (10, 100), "transparency": (0, 100)},
    "windows": {"auto_layout": (0, 2, 3, 4)},
    "clipboard": {"days": (1, 3650), "items": (1, 10000)},
    "downloads": {"minimum_age_hours": (0, 87600)},
    "features": dict.fromkeys(DEFAULT["features"], bool),
    "window_regions": {key: list for key in DEFAULT["window_regions"]},
    "profiles": {"study": {"pomodoro": (1, 720)}, "night": {"brightness": (1, 100), "schedule": list}},
}


def valid_value(value, rule, path):
    if rule is bool:
        return type(value) is bool
    if rule is list:
        if not isinstance(value, list):
            return False
        if path[-1] == "schedule":
            return len(value) == 2 and all(type(hour) is int and 0 <= hour <= 23 for hour in value)
        return len(value) == int(path[-1]) and all(
            isinstance(region, list) and len(region) == 4
            and all(type(number) in {float, int} and 0 <= number <= 1 for number in region)
            and region[2] > 0 and region[3] > 0
            and math.fsum((region[0], region[2])) <= 1 + 1e-9
            and math.fsum((region[1], region[3])) <= 1 + 1e-9
            for region in value
        )
    if type(value) is not int:
        return False
    return rule[0] <= value <= rule[1] if len(rule) == 2 else value in rule


def select(values, rules, path=(), *, strict):
    if not isinstance(values, dict):
        raise LzError("Seção inválida em " + ".".join(path or ("preferências",)) + ".")
    if strict and values.keys() - rules.keys():
        raise LzError("O perfil contém preferências fora do formato portátil.")
    result = {}
    for key, value in values.items():
        if key not in rules:
            continue
        rule = rules[key]
        field = (*path, key)
        if isinstance(rule, dict):
            result[key] = select(value, rule, field, strict=strict)
        elif valid_value(value, rule, field):
            result[key] = value
        elif strict:
            raise LzError("Valor inválido em " + ".".join(field) + ".")
    return result


def create(path, desktop=False):
    profile = {"format": "lz-profile", "version": 1, "settings": select(config(), FIELDS, strict=False)}
    if desktop:
        profile["desktop"] = appearance.export_values()
    try:
        export_json(path, profile)
    except FileExistsError:
        raise LzError("O destino já existe. Escolha outro arquivo para exportar.") from None


def read_profile(path):
    try:
        with path.open("rb") as stream:
            raw = stream.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise LzError("O perfil deve ter até 64 KiB.")
        profile = json.loads(raw)
    except (UnicodeError, ValueError, RecursionError):
        raise LzError("Perfil JSON inválido.") from None
    required = {"format", "version", "settings"}
    if (not isinstance(profile, dict) or not required <= profile.keys() <= required | {"desktop"}
            or profile["format"] != "lz-profile" or type(profile["version"]) is not int or profile["version"] != 1):
        raise LzError("Formato de perfil portátil incompatível.")
    return select(profile["settings"], FIELDS, strict=True), appearance.validate(profile.get("desktop", {}))


def load(path):
    return read_profile(path)[0]


def diff(current, incoming, prefix=()):
    for key, value in incoming.items():
        path = (*prefix, key)
        if isinstance(value, dict):
            yield from diff(current[key], value, path)
        elif current[key] != value:
            yield path, current[key], value


def preview(path):
    incoming, desktop = read_profile(path)
    changes = list(diff(config(), incoming))
    desktop_changes, warnings = appearance.preview(desktop)
    changes.extend(desktop_changes)
    if not x11() and any(
        key[0] in {"window_regions", "windows"} or key == ("features", "windows")
        for key, _, _ in changes
    ):
        warnings.append("A aplicação de layouts de janelas requer X11.")
    return changes, warnings


def apply(changes):
    current = config()
    settings = deepcopy(current)
    desktop = []
    for path, before, after in changes:
        if path[0] == "desktop":
            desktop.append((path, before, after))
            continue
        old, target = current, settings
        for part in path[:-1]:
            old, target = old[part], target[part]
        if old[path[-1]] != before:
            raise LzError("As preferências mudaram desde a prévia. Revise o perfil novamente.")
        target[path[-1]] = after
    backup = snapshot("antes de importar perfil portátil")
    if settings != current:
        save_config(settings)
    try:
        appearance.apply(desktop)
    except BaseException:
        if settings != current:
            save_config(current)
        raise
    return backup

"""Preferencias y reglas guardadas en ~/.config/vigia/config.json."""

from __future__ import annotations

import json
import os
from pathlib import Path

CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "vigia"
CONFIG_FILE = CONFIG_DIR / "config.json"

DEFAULTS = {
    "theme": "auto",          # auto | light | dark
    "interval": 2.0,          # segundos entre muestras
    "simple_view": True,      # agrupar por aplicación
    "show_system": False,     # mostrar procesos del sistema en la vista sencilla
    "alert_miners": True,
    "rules": {},              # nombre_ejecutable -> {"limit": 40, "nice": 10}
}


class Config:
    def __init__(self) -> None:
        self.data = dict(DEFAULTS)
        try:
            self.data.update(json.loads(CONFIG_FILE.read_text()))
        except (OSError, ValueError):
            pass

    def __getitem__(self, key):
        return self.data.get(key, DEFAULTS.get(key))

    def __setitem__(self, key, value) -> None:
        self.data[key] = value
        self.save()

    def save(self) -> None:
        try:
            CONFIG_DIR.mkdir(parents=True, exist_ok=True)
            tmp = CONFIG_FILE.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.data, indent=2, ensure_ascii=False))
            tmp.replace(CONFIG_FILE)
        except OSError:
            pass

    # Reglas ---------------------------------------------------------------
    def rule(self, name: str) -> dict:
        return dict(self["rules"].get(name, {}))

    def set_rule(self, name: str, **values) -> None:
        rules = dict(self["rules"])
        rule = dict(rules.get(name, {}))
        for k, v in values.items():
            if v is None:
                rule.pop(k, None)
            else:
                rule[k] = v
        if rule:
            rules[name] = rule
        else:
            rules.pop(name, None)
        self["rules"] = rules

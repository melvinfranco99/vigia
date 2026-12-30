"""Lee los lanzadores .desktop instalados para dar nombres en español a las aplicaciones."""

from __future__ import annotations

import configparser
import os
import shlex
from dataclasses import dataclass
from pathlib import Path

_CATEGORY_MAP = [
    ("WebBrowser", "navegador"), ("Game", "juegos"), ("AudioVideo", "multimedia"), ("Audio", "multimedia"),
    ("Video", "multimedia"), ("Graphics", "graficos"), ("Office", "ofimatica"), ("Development", "desarrollo"),
    ("Chat", "comunicacion"), ("InstantMessaging", "comunicacion"), ("Email", "comunicacion"),
    ("Network", "red"), ("TerminalEmulator", "terminal"), ("System", "sistema"), ("Settings", "escritorio"),
    ("Utility", "aplicacion"),
]


@dataclass
class DesktopApp:
    name: str
    comment: str
    icon: str
    category: str
    kind: str
    exec_line: str
    desktop_file: str


def _localized(sec: configparser.SectionProxy, key: str) -> str:
    for k in (f"{key}[es_ES]", f"{key}[es]", key):
        if k in sec:
            return sec[k]
    return ""


class DesktopIndex:
    def __init__(self) -> None:
        self.by_binary: dict[str, DesktopApp] = {}
        self._load()

    def _dirs(self) -> list[Path]:
        data_home = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share"))
        dirs = [data_home] + [Path(p) for p in os.environ.get("XDG_DATA_DIRS", "/usr/local/share:/usr/share").split(":") if p]
        dirs += [Path("/var/lib/flatpak/exports/share"), data_home / "flatpak/exports/share"]
        return [d / "applications" for d in dirs]

    def _load(self) -> None:
        for d in reversed(self._dirs()):
            if not d.is_dir():
                continue
            for f in d.rglob("*.desktop"):
                try:
                    self._parse(f)
                except Exception:
                    continue

    def _parse(self, path: Path) -> None:
        cp = configparser.ConfigParser(interpolation=None, strict=False)
        cp.optionxform = str  # conserva mayúsculas
        cp.read(path, encoding="utf-8")
        if "Desktop Entry" not in cp:
            return
        sec = cp["Desktop Entry"]
        if sec.get("Type", "Application") != "Application" or sec.get("NoDisplay", "false") == "true":
            return
        exec_line = sec.get("Exec", "")
        try:
            parts = shlex.split(exec_line)
        except ValueError:
            parts = exec_line.split()
        parts = [p for p in parts if p != "env" and "=" not in p.split("/")[0]]
        if not parts:
            return
        binary = os.path.basename(parts[0]).lower()
        if binary in ("flatpak", "sh", "bash") and len(parts) > 1:
            binary = os.path.basename(parts[-1]).lower().split(".")[-1]
        cats = sec.get("Categories", "")
        category = "aplicacion"
        for key, cat in _CATEGORY_MAP:
            if key in cats.split(";"):
                category = cat
                break
        app = DesktopApp(
            name=_localized(sec, "Name") or binary,
            comment=_localized(sec, "Comment") or _localized(sec, "GenericName"),
            icon=sec.get("Icon", ""),
            category=category,
            kind="",
            exec_line=exec_line,
            desktop_file=str(path),
        )
        self.by_binary.setdefault(binary, app)
        wm = sec.get("StartupWMClass", "").lower()
        if wm:
            self.by_binary.setdefault(wm, app)

    def lookup(self, keys: list[str]) -> DesktopApp | None:
        for k in keys:
            if not k:
                continue
            k = os.path.basename(k).lower()
            if k in self.by_binary:
                return self.by_binary[k]
        return None

    def icon_for(self, keys: list[str]) -> str:
        app = self.lookup(keys)
        return app.icon if app else ""

    def apps(self) -> list[DesktopApp]:
        seen, out = set(), []
        for app in self.by_binary.values():
            if app.desktop_file not in seen:
                seen.add(app.desktop_file)
                out.append(app)
        return sorted(out, key=lambda a: a.name.lower())

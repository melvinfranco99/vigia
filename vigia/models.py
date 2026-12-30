"""Modelo de datos de la tabla de procesos."""

from __future__ import annotations

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QSortFilterProxyModel, Qt

from vigia.catalog import category_color, category_label
from vigia.control import TARGETS, Throttler, current_target, find_gpu
from vigia.monitor import Group, Snapshot
from vigia.theme import Theme
from vigia.widgets import app_icon, human_bytes, pct

COLUMNS = ["Programa", "Tipo", "Dónde se ejecuta", "Procesador", "Gráfica", "Memoria", "Límite", "Estado"]
SORT_ROLE = Qt.UserRole + 10
KEY_ROLE = Qt.UserRole + 11


def group_title(g: Group) -> str:
    if g.key == "kernel":
        return "Tareas internas del núcleo de Linux"
    return g.desc.friendly


def group_subtitle(g: Group) -> str:
    if g.key == "kernel":
        return f"{len(g.procs)} tareas · kworker, ksoftirqd, migration…"
    tech = g.root.name
    if g.is_miner:
        miner = next(p for p in g.procs if p.is_miner)
        tech = miner.name
    n = len(g.procs)
    extra = f" · {n} procesos" if n > 1 else f" · PID {g.root.pid}"
    return f"{tech}{extra}"


def target_label(target: str, g: Group, gpus) -> str:
    if target == "cpu":
        return "Procesador (CPU)"
    gpu = find_gpu(gpus, target)
    vendor = f" {gpu.vendor}" if gpu else ""
    return ("Gráfica dedicada" if target == "dgpu" else "Gráfica integrada") + vendor


class ProcessModel(QAbstractTableModel):
    def __init__(self, theme: Theme, throttler: Throttler, desktop, parent=None) -> None:
        super().__init__(parent)
        self.theme = theme
        self.throttler = throttler
        self.desktop = desktop
        self.rows: list[Group] = []
        self.targets: dict[str, str] = {}
        self.gpus = []
        self._icons: dict[str, object] = {}

    def set_theme(self, theme: Theme) -> None:
        self.theme = theme
        self._icons.clear()
        if self.rows:
            self.dataChanged.emit(self.index(0, 0), self.index(len(self.rows) - 1, len(COLUMNS) - 1))

    def set_rows(self, rows: list[Group], snapshot: Snapshot) -> None:
        self.gpus = snapshot.gpus
        old_keys = [g.key for g in self.rows]
        new_keys = [g.key for g in rows]
        self.targets = {g.key: current_target(g, self.gpus) if g.key != "kernel" else "cpu" for g in rows}
        if old_keys == new_keys:
            self.rows = rows
            if rows:
                self.dataChanged.emit(self.index(0, 0), self.index(len(rows) - 1, len(COLUMNS) - 1))
        else:
            self.beginResetModel()
            self.rows = rows
            self.endResetModel()

    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()) -> int:
        return len(COLUMNS)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal and role == Qt.DisplayRole:
            return COLUMNS[section]
        return None

    def group_at(self, row: int) -> Group | None:
        return self.rows[row] if 0 <= row < len(self.rows) else None

    def _icon(self, g: Group):
        key = g.key if g.key == "kernel" else g.root.name
        icon = self._icons.get(key)
        if icon is None:
            name = ""
            if g.key != "kernel" and not g.is_miner:
                name = self.desktop.icon_for([g.root.name, g.root.exe, g.root.cmdline[0] if g.root.cmdline else ""])
                if not name:
                    name = g.root.name.lower()
            color = category_color(g.desc.category)
            icon = app_icon(name, group_title(g), color)
            self._icons[key] = icon
        return icon

    def data(self, index: QModelIndex, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        g = self.rows[index.row()]
        col = index.column()
        t = self.theme
        if role == KEY_ROLE:
            return g.key
        limit = self.throttler.limit_of(g.key)
        paused = all(self.throttler.is_paused(pid) for pid in g.pids) and g.key != "kernel"
        target = self.targets.get(g.key, "cpu")
        if col == 0:
            if role == Qt.DisplayRole:
                return group_title(g)
            if role == Qt.DecorationRole:
                return self._icon(g)
            if role == Qt.UserRole + 2:
                return group_subtitle(g)
            if role == Qt.UserRole + 3:
                return g.is_miner
            if role == SORT_ROLE:
                return group_title(g).lower()
            if role == Qt.ToolTipRole:
                return g.desc.description
        elif col == 1:
            if role == Qt.DisplayRole:
                return category_label(g.desc.category)
            if role == Qt.UserRole + 1:
                return category_color(g.desc.category)
            if role == SORT_ROLE:
                return category_label(g.desc.category)
        elif col == 2:
            if role == Qt.DisplayRole:
                return target_label(target, g, self.gpus)
            if role == Qt.UserRole + 1:
                return {"cpu": t.cpu, "igpu": t.igpu, "dgpu": t.dgpu}[target]
            if role == SORT_ROLE:
                return target
            if role == Qt.ToolTipRole:
                return f"Se ejecuta principalmente en: {TARGETS[target]}"
        elif col == 3:
            if role == Qt.DisplayRole:
                return pct(g.cpu)
            if role in (Qt.UserRole, SORT_ROLE):
                return g.cpu
            if role == Qt.UserRole + 1:
                return t.danger if g.cpu > 50 else t.cpu
            if role == Qt.ToolTipRole:
                return f"Usa el {pct(g.cpu)} de toda la potencia del procesador ({g.cpu_raw:.0f} % de un núcleo)."
        elif col == 4:
            v = g.gpu_total
            if role == Qt.DisplayRole:
                return pct(v) if g.gpu_open or v > 0 else "—"
            if role in (Qt.UserRole, SORT_ROLE):
                return v
            if role == Qt.UserRole + 1:
                return t.dgpu if target == "dgpu" else t.igpu
        elif col == 5:
            if role == Qt.DisplayRole:
                return human_bytes(g.mem)
            if role == SORT_ROLE:
                return g.mem
            if role == Qt.TextAlignmentRole:
                return int(Qt.AlignVCenter | Qt.AlignLeft)
        elif col == 6:
            if role == Qt.DisplayRole:
                if paused:
                    return "En pausa"
                return f"Máx. {limit:.0f} %" if limit else "Sin límite"
            if role == SORT_ROLE:
                return limit or 101
            if role == Qt.ForegroundRole:
                from PySide6.QtGui import QColor
                return QColor(t.warn if (limit or paused) else t.muted)
        elif col == 7:
            if role == Qt.DisplayRole:
                return "Protegido" if g.locked else "Modificable"
            if role == Qt.UserRole + 1:
                return t.muted if g.locked else t.ok
            if role == SORT_ROLE:
                return int(g.locked)
            if role == Qt.ToolTipRole:
                return g.lock_reason or "Puedes cambiar dónde se ejecuta, su límite y su prioridad."
        return None


class ProcessFilter(QSortFilterProxyModel):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.text = ""
        self.mode = "mine"
        self.setSortRole(SORT_ROLE)
        self.setDynamicSortFilter(True)

    def set_text(self, text: str) -> None:
        self.text = text.lower().strip()
        self.invalidateFilter()

    def set_mode(self, mode: str) -> None:
        self.mode = mode
        self.invalidateFilter()

    def filterAcceptsRow(self, row: int, parent) -> bool:
        model: ProcessModel = self.sourceModel()
        g = model.group_at(row)
        if g is None:
            return False
        if self.mode == "mine" and (g.locked and not g.is_miner):
            return False
        if self.mode == "gpu" and model.targets.get(g.key, "cpu") == "cpu" and g.gpu_total <= 0:
            return False
        if self.mode == "miners" and not g.is_miner:
            return False
        if self.text:
            hay = " ".join([group_title(g), g.desc.description, g.root.name, g.root.exe,
                            " ".join(p.name for p in g.procs[:50]), str(g.root.pid)]).lower()
            if self.text not in hay:
                return False
        return True

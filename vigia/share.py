"""Pestaña «Reparto de rendimiento»: repartir el procesador entre varios programas."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QCheckBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea,
                               QSlider, QVBoxLayout, QWidget)

from vigia.models import group_title
from vigia.monitor import Group, Snapshot
from vigia.widgets import SERIES, ShareBar, pct


def rebalance(values: dict[str, int], changed: str, new_value: int, locked: set[str] | None = None) -> dict[str, int]:
    """Ajusta los demás valores para que la suma siga siendo 100.

    Los demás se reparten el resto proporcionalmente a su valor actual (mínimo 1 cada uno).
    """
    locked = locked or set()
    keys = list(values)
    if len(keys) == 1:
        return {changed: 100}
    others = [k for k in keys if k != changed and k not in locked]
    fixed = sum(values[k] for k in keys if k in locked and k != changed)
    max_new = 100 - fixed - len(others)
    new_value = max(1, min(new_value, max_new))
    out = dict(values)
    out[changed] = new_value
    rest = 100 - fixed - new_value
    if not others:
        out[changed] = 100 - fixed
        return out
    base = sum(values[k] for k in others)
    if base <= 0:
        raw = {k: rest / len(others) for k in others}
    else:
        raw = {k: rest * values[k] / base for k in others}
    floor = {k: max(1, int(v)) for k, v in raw.items()}
    diff = rest - sum(floor.values())
    order = sorted(others, key=lambda k: raw[k] - int(raw[k]), reverse=diff > 0)
    i = 0
    while diff != 0 and order:
        k = order[i % len(order)]
        if diff > 0:
            floor[k] += 1
            diff -= 1
        elif floor[k] > 1:
            floor[k] -= 1
            diff += 1
        i += 1
        if i > 1000:
            break
    out.update(floor)
    return out


class ShareTab(QWidget):
    apply_shares = Signal(dict, int)     # {clave: porcentaje}, presupuesto total
    clear_shares = Signal(list)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.groups: dict[str, Group] = {}
        self.selected: list[str] = []
        self.values: dict[str, int] = {}
        self.sliders: dict[str, QSlider] = {}
        self.labels: dict[str, QLabel] = {}
        self.now_labels: dict[str, QLabel] = {}
        self._updating = False

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 10, 0, 0)
        lay.setSpacing(10)

        intro = QLabel("Elige los programas que quieres equilibrar y mueve los deslizadores. "
                       "Los porcentajes siempre suman 100 %: si subes uno, los demás bajan. "
                       "Ejemplo: programa A 70 % y programa B 30 %.")
        intro.setWordWrap(True)
        intro.setProperty("muted", True)
        lay.addWidget(intro)

        top = QHBoxLayout()
        top.setSpacing(12)
        lay.addLayout(top, 1)

        # Lista de candidatos
        left = QFrame()
        left.setObjectName("panel")
        left.setMinimumWidth(300)
        ll = QVBoxLayout(left)
        ll.setContentsMargins(14, 12, 14, 12)
        h = QLabel("Programas disponibles")
        h.setObjectName("h2")
        ll.addWidget(h)
        sub = QLabel("Solo aparecen tus programas modificables, ordenados por consumo.")
        sub.setProperty("muted", True)
        sub.setWordWrap(True)
        ll.addWidget(sub)
        self.cand_area = QScrollArea()
        self.cand_area.setWidgetResizable(True)
        self.cand_widget = QWidget()
        self.cand_layout = QVBoxLayout(self.cand_widget)
        self.cand_layout.setContentsMargins(0, 0, 0, 0)
        self.cand_layout.addStretch()
        self.cand_area.setWidget(self.cand_widget)
        ll.addWidget(self.cand_area, 1)
        top.addWidget(left, 2)

        # Reparto
        right = QFrame()
        right.setObjectName("panel")
        rl = QVBoxLayout(right)
        rl.setContentsMargins(16, 12, 16, 12)
        rl.setSpacing(10)
        h2 = QLabel("Reparto actual (uso real)")
        h2.setObjectName("h2")
        rl.addWidget(h2)
        self.real_bar = ShareBar()
        rl.addWidget(self.real_bar)
        h3 = QLabel("Reparto deseado")
        h3.setObjectName("h2")
        rl.addWidget(h3)
        self.target_bar = ShareBar()
        rl.addWidget(self.target_bar)
        self.grid_holder = QWidget()
        self.grid = QGridLayout(self.grid_holder)
        self.grid.setContentsMargins(0, 4, 0, 4)
        self.grid.setHorizontalSpacing(12)
        self.grid.setVerticalSpacing(10)
        rl.addWidget(self.grid_holder)
        self.empty = QLabel("Marca al menos dos programas a la izquierda para repartir el procesador entre ellos.")
        self.empty.setProperty("muted", True)
        self.empty.setWordWrap(True)
        rl.addWidget(self.empty)

        brow = QHBoxLayout()
        brow.addWidget(QLabel("Potencia total para estos programas:"))
        self.budget = QSlider(Qt.Horizontal)
        self.budget.setRange(10, 100)
        self.budget.setValue(100)
        self.budget_lab = QLabel("100 %")
        self.budget.valueChanged.connect(self._refresh_texts)
        brow.addWidget(self.budget, 1)
        brow.addWidget(self.budget_lab)
        rl.addLayout(brow)
        self.explain = QLabel()
        self.explain.setWordWrap(True)
        self.explain.setProperty("muted", True)
        rl.addWidget(self.explain)
        rl.addStretch()
        btns = QHBoxLayout()
        self.equal_btn = QPushButton("Repartir a partes iguales")
        self.equal_btn.clicked.connect(self._equal)
        self.clear_btn = QPushButton("Quitar límites")
        self.clear_btn.clicked.connect(lambda: self.clear_shares.emit(list(self.selected)))
        self.apply_btn = QPushButton("Aplicar reparto")
        self.apply_btn.setProperty("primary", True)
        self.apply_btn.clicked.connect(lambda: self.apply_shares.emit(dict(self.values), self.budget.value()))
        btns.addWidget(self.equal_btn)
        btns.addWidget(self.clear_btn)
        btns.addStretch()
        btns.addWidget(self.apply_btn)
        rl.addLayout(btns)
        top.addWidget(right, 3)

        self.checks: dict[str, QCheckBox] = {}
        self._rebuild_rows()

    # ------------------------------------------------------------------
    def update_snapshot(self, snap: Snapshot) -> None:
        cands = [g for g in snap.groups if not g.locked and g.key != "kernel"]
        cands.sort(key=lambda g: -g.cpu)
        self.groups = {g.key: g for g in cands}
        visible = [g.key for g in cands[:40]]
        for k in self.selected:
            if k not in visible and k in self.groups:
                visible.append(k)
        # Quitar seleccionados que ya no existen
        gone = [k for k in self.selected if k not in self.groups]
        if gone:
            self.selected = [k for k in self.selected if k in self.groups]
            for k in gone:
                self.values.pop(k, None)
            self._normalize()
            self._rebuild_rows()
        # Lista de candidatos (reconstruye solo si cambia el orden de forma notable)
        current = list(self.checks)
        if set(current) != set(visible):
            for cb in self.checks.values():
                cb.deleteLater()
            self.checks.clear()
            while self.cand_layout.count() > 1:
                self.cand_layout.takeAt(0)
            for i, k in enumerate(visible):
                cb = QCheckBox()
                cb.setChecked(k in self.selected)
                cb.toggled.connect(lambda on, key=k: self._toggle(key, on))
                self.checks[k] = cb
                self.cand_layout.insertWidget(i, cb)
        for k, cb in self.checks.items():
            g = self.groups.get(k)
            if g:
                cb.setText(f"{group_title(g)}  ·  {pct(g.cpu)}")
        self._refresh_texts()

    def _toggle(self, key: str, on: bool) -> None:
        if on and key not in self.selected:
            self.selected.append(key)
            n = len(self.selected)
            if n == 1:
                self.values = {key: 100}
            else:
                self.values = rebalance({**self.values, key: 0}, key, round(100 / n))
        elif not on and key in self.selected:
            self.selected.remove(key)
            self.values.pop(key, None)
            self._normalize()
        self._rebuild_rows()

    def _normalize(self) -> None:
        if not self.selected:
            self.values = {}
            return
        total = sum(self.values.get(k, 0) for k in self.selected)
        if total <= 0:
            self._equal(rebuild=False)
            return
        first = self.selected[0]
        self.values = {k: self.values.get(k, 1) for k in self.selected}
        self.values = rebalance(self.values, first, self.values[first])

    def _equal(self, rebuild: bool = True) -> None:
        n = len(self.selected)
        if not n:
            return
        base = 100 // n
        self.values = {k: base for k in self.selected}
        for k in self.selected[: 100 - base * n]:
            self.values[k] += 1
        if rebuild:
            self._rebuild_rows()

    def _rebuild_rows(self) -> None:
        while self.grid.count():
            w = self.grid.takeAt(0).widget()
            if w:
                w.deleteLater()
        self.sliders.clear()
        self.labels.clear()
        self.now_labels.clear()
        for i, k in enumerate(self.selected):
            g = self.groups.get(k)
            name = QLabel(group_title(g) if g else k)
            name.setStyleSheet(f"font-weight:600; color:{SERIES[i % len(SERIES)]};")
            name.setMinimumWidth(150)
            sl = QSlider(Qt.Horizontal)
            sl.setRange(1, 100)
            sl.setValue(self.values.get(k, 1))
            sl.valueChanged.connect(lambda v, key=k: self._slide(key, v))
            val = QLabel(f"{self.values.get(k, 0)} %")
            val.setMinimumWidth(48)
            now = QLabel()
            now.setProperty("muted", True)
            self.grid.addWidget(name, i, 0)
            self.grid.addWidget(sl, i, 1)
            self.grid.addWidget(val, i, 2)
            self.grid.addWidget(now, i, 3)
            self.sliders[k] = sl
            self.labels[k] = val
            self.now_labels[k] = now
        self.grid.setColumnStretch(1, 1)
        multi = len(self.selected) >= 2
        self.empty.setVisible(not multi)
        self.apply_btn.setEnabled(bool(self.selected))
        self.equal_btn.setEnabled(multi)
        self.clear_btn.setEnabled(bool(self.selected))
        self._refresh_texts()

    def _slide(self, key: str, v: int) -> None:
        if self._updating:
            return
        self._updating = True
        self.values = rebalance(self.values, key, v)
        for k, sl in self.sliders.items():
            if sl.value() != self.values[k]:
                sl.setValue(self.values[k])
        self._updating = False
        self._refresh_texts()

    def _refresh_texts(self) -> None:
        budget = self.budget.value()
        self.budget_lab.setText(f"{budget} %")
        for k, lab in self.labels.items():
            lab.setText(f"{self.values.get(k, 0)} %")
        total_real = sum(self.groups[k].cpu for k in self.selected if k in self.groups) or 0
        real_parts, target_parts = [], []
        for i, k in enumerate(self.selected):
            g = self.groups.get(k)
            color = SERIES[i % len(SERIES)]
            name = group_title(g) if g else k
            share = (g.cpu / total_real * 100) if (g and total_real > 0) else 0
            real_parts.append((name, share, color))
            target_parts.append((name, self.values.get(k, 0), color))
            if k in self.now_labels and g:
                self.now_labels[k].setText(f"ahora {share:.0f} % del reparto")
        self.real_bar.set_parts(real_parts if total_real > 0 else [])
        self.target_bar.set_parts(target_parts)
        if self.selected:
            parts = [f"{group_title(self.groups[k]) if k in self.groups else k} podrá usar hasta el "
                     f"{self.values[k] * budget / 100:.0f} % del procesador" for k in self.selected]
            self.explain.setText("Al aplicar: " + "; ".join(parts) + ". Los límites siguen activos "
                                 "mientras Vigía esté abierto.")
        else:
            self.explain.setText("")

    def set_theme_colors(self, track: str) -> None:
        from PySide6.QtGui import QColor
        for bar in (self.real_bar, self.target_bar):
            bar.track = QColor(track)
            bar.update()

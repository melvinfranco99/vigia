"""Panel lateral con la ficha del programa seleccionado y sus controles."""

from __future__ import annotations

import datetime as dt

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton,
                               QScrollArea, QSlider, QSpinBox, QVBoxLayout, QWidget)

from vigia.catalog import category_color, category_label
from vigia.control import PRIORITIES, TARGETS, device_options, priority_label
from vigia.models import group_subtitle, group_title, target_label
from vigia.monitor import Group
from vigia.widgets import Segmented, chip, human_bytes, hline, pct


def _label(text: str = "", *, obj: str = "", muted: bool = False, wrap: bool = True, select: bool = False) -> QLabel:
    lab = QLabel(text)
    if obj:
        lab.setObjectName(obj)
    if muted:
        lab.setProperty("muted", True)
    lab.setWordWrap(wrap)
    if select:
        lab.setTextInteractionFlags(Qt.TextSelectableByMouse)
    return lab


class DetailPanel(QScrollArea):
    request_device = Signal(str, str)          # clave del grupo, destino
    request_limit = Signal(str, int, bool)     # clave, %, recordar
    request_priority = Signal(str, int, bool)  # clave, nice, recordar
    request_pause = Signal(str, bool)          # clave, pausar?
    request_kill = Signal(str)
    request_kill_root = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setMinimumWidth(340)
        self.group: Group | None = None
        self.gpus = []
        self._current_target = "cpu"
        self._building = False

        body = QFrame()
        body.setObjectName("panel")
        self.setWidget(body)
        lay = QVBoxLayout(body)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(8)

        self.empty = _label("Selecciona un programa de la lista para ver qué es y cambiar cómo funciona.", muted=True)
        self.empty.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.empty)

        self.content = QWidget()
        c = QVBoxLayout(self.content)
        c.setContentsMargins(0, 0, 0, 0)
        c.setSpacing(8)
        lay.addWidget(self.content)
        lay.addStretch()

        self.title = _label(obj="h1")
        self.tech = _label(obj="mono", select=True)
        c.addWidget(self.title)
        c.addWidget(self.tech)
        self.chips = QHBoxLayout()
        self.chips.setSpacing(6)
        c.addLayout(self.chips)

        self.miner_box = QFrame()
        self.miner_box.setObjectName("minerbanner")
        mb = QVBoxLayout(self.miner_box)
        mb.setContentsMargins(12, 10, 12, 10)
        self.miner_text = _label()
        mb.addWidget(self.miner_text)
        c.addWidget(self.miner_box)

        self.lock_box = QFrame()
        self.lock_box.setObjectName("lockbox")
        lb = QHBoxLayout(self.lock_box)
        lb.setContentsMargins(12, 10, 12, 10)
        self.lock_text = _label()
        lb.addWidget(self.lock_text)
        c.addWidget(self.lock_box)

        c.addWidget(_label("¿Qué es?", obj="h2"))
        self.desc = _label()
        c.addWidget(self.desc)

        # --- Dispositivo ---
        c.addWidget(hline())
        c.addWidget(_label("¿Dónde se ejecuta?", obj="h2"))
        self.where = _label()
        c.addWidget(self.where)
        self.seg = Segmented([(k, v) for k, v in [("cpu", "Procesador"), ("igpu", "Gráf. integrada"),
                                                    ("dgpu", "Gráf. dedicada")]])
        self.seg.changed.connect(self._on_seg)
        c.addWidget(self.seg)
        self.device_hint = _label(muted=True)
        c.addWidget(self.device_hint)
        self.apply_device = QPushButton("Cambiar y reiniciar el programa")
        self.apply_device.setProperty("primary", True)
        self.apply_device.clicked.connect(self._emit_device)
        c.addWidget(self.apply_device)

        # --- Rendimiento ---
        c.addWidget(hline())
        c.addWidget(_label("Rendimiento", obj="h2"))
        self.usage = _label()
        c.addWidget(self.usage)
        row = QHBoxLayout()
        row.addWidget(_label("Límite de procesador:", wrap=False))
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(1, 100)
        self.slider.setPageStep(5)
        self.spin = QSpinBox()
        self.spin.setRange(1, 100)
        self.spin.setSuffix(" %")
        self.slider.valueChanged.connect(self.spin.setValue)
        self.spin.valueChanged.connect(self.slider.setValue)
        row.addWidget(self.slider, 1)
        row.addWidget(self.spin)
        c.addLayout(row)
        self.limit_hint = _label(muted=True)
        c.addWidget(self.limit_hint)
        prow = QHBoxLayout()
        prow.addWidget(_label("Prioridad:", wrap=False))
        self.prio = QComboBox()
        for label, nice in PRIORITIES:
            self.prio.addItem(label, nice)
        prow.addWidget(self.prio, 1)
        c.addLayout(prow)
        self.remember = QCheckBox("Recordar estos ajustes para este programa")
        c.addWidget(self.remember)
        brow = QHBoxLayout()
        self.apply_perf = QPushButton("Aplicar rendimiento")
        self.apply_perf.setProperty("primary", True)
        self.apply_perf.clicked.connect(self._emit_perf)
        self.reset_perf = QPushButton("Sin límite")
        self.reset_perf.clicked.connect(self._emit_reset)
        brow.addWidget(self.apply_perf)
        brow.addWidget(self.reset_perf)
        c.addLayout(brow)

        # --- Acciones ---
        c.addWidget(hline())
        arow = QHBoxLayout()
        self.pause_btn = QPushButton("Pausar")
        self.pause_btn.clicked.connect(self._emit_pause)
        self.kill_btn = QPushButton("Finalizar")
        self.kill_btn.setProperty("danger", True)
        self.kill_btn.clicked.connect(lambda: self.group and self.request_kill.emit(self.group.key))
        self.kill_root_btn = QPushButton("Finalizar como administrador")
        self.kill_root_btn.setProperty("danger", True)
        self.kill_root_btn.clicked.connect(lambda: self.group and self.request_kill_root.emit(self.group.key))
        arow.addWidget(self.pause_btn)
        arow.addWidget(self.kill_btn)
        c.addLayout(arow)
        c.addWidget(self.kill_root_btn)

        # --- Términos técnicos ---
        c.addWidget(hline())
        c.addWidget(_label("Términos técnicos traducidos", obj="h2"))
        self.terms = QGridLayout()
        self.terms.setHorizontalSpacing(10)
        self.terms.setVerticalSpacing(4)
        c.addLayout(self.terms)

        c.addWidget(_label("Datos técnicos", obj="h2"))
        self.facts = QGridLayout()
        self.facts.setHorizontalSpacing(10)
        self.facts.setVerticalSpacing(3)
        c.addLayout(self.facts)
        self.cmd = _label(obj="mono", select=True)
        c.addWidget(self.cmd)

        self.content.hide()

    # ------------------------------------------------------------------
    def show_group(self, g: Group | None, gpus, throttler, target: str, *, fresh: bool) -> None:
        self.group = g
        self.gpus = gpus
        if g is None:
            self.content.hide()
            self.empty.show()
            return
        self.empty.hide()
        self.content.show()
        self._building = True
        self.title.setText(group_title(g))
        self.tech.setText(group_subtitle(g))
        self._fill_chips(g, target)

        miners = [p for p in g.procs if p.is_miner]
        if miners:
            m = miners[0]
            reasons = "<br>".join("• " + r for r in m.desc.miner_reasons)
            self.miner_text.setText(f"<b>⚠ Minería de criptomonedas detectada</b><br>Nombre técnico: "
                                    f"<code>{m.name}</code> → <b>{m.desc.friendly}</b><br>{reasons}")
            self.miner_box.show()
        else:
            self.miner_box.hide()
        if g.locked:
            self.lock_text.setText(f"🔒 <b>Protegido.</b> {g.lock_reason}")
            self.lock_box.show()
        else:
            self.lock_box.hide()
        self.desc.setText(g.desc.description)

        # Dispositivo
        self._current_target = target
        self.where.setText(f"Ahora mismo: <b>{target_label(target, g, gpus)}</b>")
        opts = device_options(g, gpus)
        for k, b in self.seg.buttons.items():
            ok, why = opts[k]
            b.setEnabled(ok or k == target)
            b.setToolTip(why or f"Ejecutar en: {TARGETS[k]}")
        if fresh or not self.seg.current():
            self.seg.set_current(target)
        reasons = {why for ok, why in opts.values() if not ok}
        self.device_hint.setText(" ".join(sorted(reasons)) if reasons else
                                 "Al cambiar, el programa se cierra y se vuelve a abrir con la nueva configuración. "
                                 "Guarda antes tu trabajo.")
        self._update_device_button()

        # Rendimiento
        limit = throttler.limit_of(g.key)
        self.usage.setText(f"Usa el <b>{pct(g.cpu)}</b> de la potencia total del procesador"
                           + (f" y el <b>{pct(g.gpu_total)}</b> de la gráfica." if g.gpu_total > 0 else "."))
        if fresh:
            self.slider.setValue(int(limit) if limit else 100)
            nice = g.root.nice
            idx = next((i for i, (_, n) in enumerate(PRIORITIES) if priority_label(nice) == PRIORITIES[i][0]), 2)
            self.prio.setCurrentIndex(idx)
            self.remember.setChecked(False)
        self.limit_hint.setText((f"Límite activo: máximo {limit:.0f} % del procesador." if limit
                                 else "Sin límite: puede usar todo el procesador que necesite.")
                                + " El límite se mantiene mientras Vigía esté abierto.")
        editable = not g.locked and g.key != "kernel"
        for w in (self.slider, self.spin, self.prio, self.apply_perf, self.reset_perf, self.remember,
                  self.pause_btn, self.kill_btn):
            w.setEnabled(editable)
        paused = editable and all(throttler.is_paused(p) for p in g.pids)
        self.pause_btn.setText("Reanudar" if paused else "Pausar")
        self.pause_btn.setProperty("paused", paused)
        self.kill_root_btn.setVisible(g.locked and g.is_miner and g.root.uid != -1)

        if fresh:
            self._fill_terms(g)
            self._fill_facts(g)
        self._building = False

    def _fill_chips(self, g: Group, target: str) -> None:
        while self.chips.count():
            w = self.chips.takeAt(0).widget()
            if w:
                w.deleteLater()
        self.chips.addWidget(chip(category_label(g.desc.category), category_color(g.desc.category)))
        if g.locked:
            self.chips.addWidget(chip("🔒 Protegido", "#64748b"))
        if g.is_miner:
            self.chips.addWidget(chip("⚠ Minería", "#dc2626"))
        self.chips.addStretch()

    def _fill_terms(self, g: Group) -> None:
        while self.terms.count():
            w = self.terms.takeAt(0).widget()
            if w:
                w.deleteLater()
        proc = next((p for p in g.procs if p.is_miner), g.root)
        pairs = [(proc.name, group_title(g))]
        pairs += proc.terms()
        if g.key == "kernel":
            pairs += [("kworker", "Tarea interna del núcleo"), ("ksoftirqd", "Atención de interrupciones"),
                      ("migration", "Reparto entre núcleos"), ("rcu", "Sincronización del núcleo")]
        for i, (term, meaning) in enumerate(pairs[:24]):
            t = _label(term, obj="mono", wrap=True, select=True)
            t.setMaximumWidth(170)
            self.terms.addWidget(t, i, 0, Qt.AlignTop)
            self.terms.addWidget(_label("→ " + meaning), i, 1, Qt.AlignTop)
        self.terms.setColumnStretch(1, 1)

    def _fill_facts(self, g: Group) -> None:
        while self.facts.count():
            w = self.facts.takeAt(0).widget()
            if w:
                w.deleteLater()
        r = g.root
        started = dt.datetime.fromtimestamp(r.create_time).strftime("%d/%m/%Y %H:%M") if r.create_time else "—"
        rows = [
            ("Identificador (PID)", str(r.pid)),
            ("Usuario", r.username),
            ("Procesos del grupo", str(len(g.procs))),
            ("Hilos", str(sum(p.threads for p in g.procs))),
            ("Memoria", human_bytes(g.mem)),
            ("Memoria de gráfica", human_bytes(g.gpu_mem) if g.gpu_mem else "—"),
            ("Prioridad", f"{priority_label(r.nice)} (nice {r.nice})"),
            ("En marcha desde", started),
            ("Ejecutable", r.exe or "—"),
        ]
        for i, (k, v) in enumerate(rows):
            self.facts.addWidget(_label(k, muted=True, wrap=False), i, 0)
            self.facts.addWidget(_label(v, select=True), i, 1)
        self.facts.setColumnStretch(1, 1)
        cmd = " ".join(r.cmdline) if r.cmdline else "(sin línea de órdenes)"
        self.cmd.setText(cmd if len(cmd) < 600 else cmd[:600] + "…")

    # ------------------------------------------------------------------
    def _on_seg(self, _key: str) -> None:
        self._update_device_button()

    def _update_device_button(self) -> None:
        sel = self.seg.current()
        g = self.group
        ok = bool(g) and sel and sel != self._current_target and self.seg.buttons[sel].isEnabled()
        self.apply_device.setEnabled(bool(ok))
        self.apply_device.setText(f"Pasar a {TARGETS.get(sel, '').lower()} y reiniciar" if ok
                                  else "Cambiar y reiniciar el programa")

    def _emit_device(self) -> None:
        if self.group:
            self.request_device.emit(self.group.key, self.seg.current())

    def _emit_perf(self) -> None:
        if self.group:
            self.request_limit.emit(self.group.key, self.slider.value(), self.remember.isChecked())
            self.request_priority.emit(self.group.key, self.prio.currentData(), self.remember.isChecked())

    def _emit_reset(self) -> None:
        if self.group:
            self.slider.setValue(100)
            self.prio.setCurrentIndex(2)
            self.request_limit.emit(self.group.key, 100, self.remember.isChecked())
            self.request_priority.emit(self.group.key, 0, self.remember.isChecked())

    def _emit_pause(self) -> None:
        if self.group:
            self.request_pause.emit(self.group.key, not self.pause_btn.property("paused"))

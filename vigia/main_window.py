"""Ventana principal de Vigía."""

from __future__ import annotations

import os
import shlex
import threading

from PySide6.QtCore import QItemSelectionModel, QModelIndex, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QAction, QIcon, QKeySequence
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFrame,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMainWindow, QMessageBox,
                               QPushButton, QSplitter, QSystemTrayIcon, QTableView, QTabWidget, QToolButton,
                               QVBoxLayout, QWidget)

from vigia import APP_NAME, __version__
from vigia import control, theme as themes
from vigia.config import Config
from vigia.control import TARGETS, Throttler
from vigia.detail import DetailPanel
from vigia.models import COLUMNS, KEY_ROLE, ProcessFilter, ProcessModel, group_title
from vigia.monitor import Group, Sampler, Snapshot
from vigia.share import ShareTab
from vigia.widgets import BadgeDelegate, BarDelegate, ProgramDelegate, Segmented, StatCard, human_bytes, pct


class SamplerThread(QThread):
    snapshot = Signal(object)

    def __init__(self, interval: float) -> None:
        super().__init__()
        self.interval = interval
        self._stop = threading.Event()
        self._wake = threading.Event()
        self.sampler: Sampler | None = None

    def run(self) -> None:
        self.sampler = Sampler()
        self._stop.wait(0.6)
        while not self._stop.is_set():
            try:
                snap = self.sampler.sample()
                self.snapshot.emit(snap)
            except Exception as exc:  # pragma: no cover - defensa ante errores inesperados
                print("Vigía: error al tomar muestra:", exc)
            self._wake.wait(self.interval)
            self._wake.clear()

    def refresh_now(self) -> None:
        self._wake.set()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        self.wait(5000)


class MainWindow(QMainWindow):
    def __init__(self, app) -> None:
        super().__init__()
        self.app = app
        self.config = Config()
        self.theme = themes.resolve(self.config["theme"])
        themes.apply(app, self.theme)
        self.throttler = Throttler()
        self.throttler.start()
        self.snapshot: Snapshot | None = None
        self.groups_by_key: dict[str, Group] = {}
        self.known_miners: set[tuple[int, float]] = set()
        self.rules_applied: set[str] = set()
        self.selected_key: str | None = None

        self.setWindowTitle(f"{APP_NAME} — Monitor de procesos")
        self.setWindowIcon(QIcon.fromTheme("vigia", QIcon(_icon_path())))
        self.resize(1360, 840)

        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(18, 14, 18, 10)
        outer.setSpacing(12)

        # Cabecera ----------------------------------------------------------
        header = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(QIcon(_icon_path()).pixmap(40, 40))
        header.addWidget(logo)
        tbox = QVBoxLayout()
        tbox.setSpacing(0)
        title = QLabel(APP_NAME)
        title.setObjectName("title")
        subtitle = QLabel("Qué está haciendo tu ordenador, explicado en español")
        subtitle.setObjectName("subtitle")
        tbox.addWidget(title)
        tbox.addWidget(subtitle)
        header.addLayout(tbox)
        header.addStretch()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Buscar programa…  (Ctrl+F)")
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(280)
        header.addWidget(self.search)
        self.launch_btn = QPushButton("Abrir programa en…")
        self.launch_btn.setToolTip("Abre un programa nuevo eligiendo si usa el procesador o la tarjeta gráfica")
        self.launch_btn.clicked.connect(self.open_launch_dialog)
        header.addWidget(self.launch_btn)
        self.theme_btn = QToolButton()
        self.theme_btn.setToolTip("Cambiar entre modo claro y modo oscuro")
        self.theme_btn.setAccessibleName("Cambiar entre modo claro y modo oscuro")
        self.theme_btn.clicked.connect(self.toggle_theme)
        self.theme_btn.setMinimumSize(38, 38)
        header.addWidget(self.theme_btn)
        about = QToolButton()
        about.setText("?")
        about.setToolTip("Acerca de Vigía")
        about.setMinimumSize(38, 38)
        about.clicked.connect(self.show_about)
        header.addWidget(about)
        outer.addLayout(header)

        # Tarjetas de resumen ----------------------------------------------
        cards = QHBoxLayout()
        cards.setSpacing(12)
        self.card_cpu = StatCard("Procesador (CPU)", self.theme.cpu)
        self.card_mem = StatCard("Memoria (RAM)", self.theme.accent)
        cards.addWidget(self.card_cpu)
        cards.addWidget(self.card_mem)
        self.gpu_cards: dict[str, StatCard] = {}
        self._gpu_card_row = cards
        self.card_procs = StatCard("Programas en marcha", self.theme.muted)
        cards.addWidget(self.card_procs)
        outer.addLayout(cards)

        # Banner de minería --------------------------------------------------
        self.banner = QFrame()
        self.banner.setObjectName("minerbanner")
        bl = QHBoxLayout(self.banner)
        bl.setContentsMargins(14, 10, 14, 10)
        self.banner_text = QLabel()
        self.banner_text.setWordWrap(True)
        bl.addWidget(self.banner_text, 1)
        self.banner_show = QPushButton("Ver detalles")
        self.banner_show.clicked.connect(self.show_miners)
        bl.addWidget(self.banner_show)
        self.banner.hide()
        outer.addWidget(self.banner)

        # Pestañas -----------------------------------------------------------
        self.tabs = QTabWidget()
        outer.addWidget(self.tabs, 1)

        proc_tab = QWidget()
        pl = QVBoxLayout(proc_tab)
        pl.setContentsMargins(0, 10, 0, 0)
        bar = QHBoxLayout()
        self.filter_seg = Segmented([("mine", "Mis programas"), ("all", "Todos"), ("gpu", "Usan la gráfica"),
                                     ("miners", "Minería")])
        self.filter_seg.set_current("mine")
        bar.addWidget(self.filter_seg)
        bar.addStretch()
        self.simple_cb = QCheckBox("Vista sencilla (agrupar por aplicación)")
        self.simple_cb.setChecked(self.config["simple_view"])
        bar.addWidget(self.simple_cb)
        pl.addLayout(bar)

        split = QSplitter(Qt.Horizontal)
        self.model = ProcessModel(self.theme, self.throttler, None)
        self.proxy = ProcessFilter()
        self.proxy.setSourceModel(self.model)
        self.table = QTableView()
        self.table.setModel(self.proxy)
        self.table.setSortingEnabled(True)
        self.table.sortByColumn(3, Qt.DescendingOrder)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(48)
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setMouseTracking(True)
        hh = self.table.horizontalHeader()
        hh.setHighlightSections(False)
        hh.setSectionResizeMode(0, QHeaderView.Stretch)
        hh.setMinimumSectionSize(60)
        for col, w in zip(range(1, len(COLUMNS)), [120, 150, 100, 80, 85, 95, 100]):
            hh.setSectionResizeMode(col, QHeaderView.Interactive)
            self.table.setColumnWidth(col, w)
        self._install_delegates()
        split.addWidget(self.table)
        self.detail = DetailPanel()
        split.addWidget(self.detail)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        split.setSizes([1000, 400])
        pl.addWidget(split, 1)
        self.tabs.addTab(proc_tab, "Procesos")

        self.share_tab = ShareTab()
        self.tabs.addTab(self.share_tab, "Reparto de rendimiento")

        self.status = self.statusBar()
        self.status.showMessage("Analizando el sistema…")

        # Señales -----------------------------------------------------------
        self.search.textChanged.connect(self.proxy.set_text)
        self.filter_seg.changed.connect(self._on_filter)
        self.simple_cb.toggled.connect(self._on_simple)
        self.table.selectionModel().selectionChanged.connect(self._on_select)
        self.detail.request_device.connect(self.change_device)
        self.detail.request_limit.connect(self.set_limit)
        self.detail.request_priority.connect(self.set_priority)
        self.detail.request_pause.connect(self.pause)
        self.detail.request_kill.connect(self.kill)
        self.detail.request_kill_root.connect(self.kill_root)
        self.share_tab.apply_shares.connect(self.apply_shares)
        self.share_tab.clear_shares.connect(self.clear_shares)
        find = QAction(self)
        find.setShortcut(QKeySequence.Find)
        find.triggered.connect(lambda: (self.tabs.setCurrentIndex(0), self.search.setFocus()))
        self.addAction(find)
        refresh = QAction(self)
        refresh.setShortcut(QKeySequence.Refresh)
        refresh.triggered.connect(lambda: self.sampler.refresh_now())
        self.addAction(refresh)

        self.tray = None
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = QSystemTrayIcon(QIcon(_icon_path()), self)
            self.tray.setToolTip(APP_NAME)
            self.tray.activated.connect(lambda *_: (self.showNormal(), self.raise_(), self.activateWindow()))
            self.tray.show()

        self._update_theme_button()
        self.sampler = SamplerThread(float(self.config["interval"]))
        self.sampler.snapshot.connect(self.on_snapshot)
        self.sampler.start()

    # ------------------------------------------------------------------ tema
    def _install_delegates(self) -> None:
        t = self.theme
        self._delegates = [ProgramDelegate(t, self.table), BadgeDelegate(t, self.table), BadgeDelegate(t, self.table),
                           BarDelegate(t, "cpu", self.table), BarDelegate(t, "igpu", self.table),
                           BadgeDelegate(t, self.table)]
        self.table.setItemDelegateForColumn(0, self._delegates[0])
        self.table.setItemDelegateForColumn(1, self._delegates[1])
        self.table.setItemDelegateForColumn(2, self._delegates[2])
        self.table.setItemDelegateForColumn(3, self._delegates[3])
        self.table.setItemDelegateForColumn(4, self._delegates[4])
        self.table.setItemDelegateForColumn(7, self._delegates[5])

    def toggle_theme(self) -> None:
        self.theme = themes.LIGHT if self.theme.name == "dark" else themes.DARK
        self.config["theme"] = self.theme.name
        themes.apply(self.app, self.theme)
        self._install_delegates()
        self.model.set_theme(self.theme)
        self.card_cpu.set_color(self.theme.cpu)
        self.card_mem.set_color(self.theme.accent)
        for key, card in self.gpu_cards.items():
            card.set_color(self.theme.dgpu if key == "dgpu" else self.theme.igpu)
        self.share_tab.set_theme_colors(self.theme.surface2)
        self._update_theme_button()
        if self.snapshot:
            self._refresh_detail(fresh=True)

    def _update_theme_button(self) -> None:
        dark = self.theme.name == "dark"
        self.theme_btn.setText("☀  Modo claro" if dark else "☾  Modo oscuro")
        self.theme_btn.setToolTip("Cambiar a modo claro" if dark else "Cambiar a modo oscuro")
        self.share_tab.set_theme_colors(self.theme.surface2)

    # ------------------------------------------------------------- muestras
    def on_snapshot(self, snap: Snapshot) -> None:
        first = self.snapshot is None
        self.snapshot = snap
        if self.model.desktop is None and self.sampler.sampler:
            self.model.desktop = self.sampler.sampler.desktop
        if self.simple_cb.isChecked():
            groups = snap.groups
        else:
            groups = [Group(f"pid:{p.pid}", p, [p]) for p in snap.procs.values()]
        self.groups_by_key = {g.key: g for g in groups}
        for g in snap.groups:
            self.groups_by_key.setdefault(g.key, g)
        # Mantener al día los PID de los grupos limitados (aparecen procesos hijos nuevos)
        for key in self.throttler.limits():
            g = self.groups_by_key.get(key)
            if g:
                self.throttler.update_pids(key, g.pids)
        self._apply_rules(snap)
        self.model.set_rows(groups, snap)
        self._restore_selection()
        self._update_cards(snap)
        self._update_miners(snap)
        self.share_tab.update_snapshot(snap)
        self._refresh_detail(fresh=False)
        limited = len(self.throttler.limits())
        self.status.showMessage(
            f"{len(snap.procs)} procesos · {len(snap.groups)} aplicaciones · "
            f"{limited} con límite activo · actualizado cada {self.sampler.interval:.0f} s"
        )
        if first:
            self.table.sortByColumn(self.proxy.sortColumn() if self.proxy.sortColumn() >= 0 else 3,
                                    self.proxy.sortOrder())

    def _update_cards(self, snap: Snapshot) -> None:
        cores = len(snap.cpu_per_core)
        busy = sum(1 for c in snap.cpu_per_core if c > 50)
        self.card_cpu.set(pct(snap.cpu_total), f"{cores} núcleos · {busy} muy ocupados", snap.cpu_total)
        mp = snap.mem_used / snap.mem_total * 100 if snap.mem_total else 0
        self.card_mem.set(pct(mp), f"{human_bytes(snap.mem_used)} de {human_bytes(snap.mem_total)}", mp)
        for g in snap.gpus:
            key = g.key
            card = self.gpu_cards.get(key)
            if card is None:
                card = StatCard(g.label, self.theme.dgpu if key == "dgpu" else self.theme.igpu)
                card.setToolTip(g.name)
                self._gpu_card_row.insertWidget(2 + len(self.gpu_cards), card)
                self.gpu_cards[key] = card
            busy_v = snap.gpu_busy.get(g.pci)
            asleep = g.vendor == "NVIDIA" and not g.runtime_active()
            users = sum(1 for grp in snap.groups if g.pci in grp.gpu_open)
            card.set("En reposo" if asleep else pct(busy_v or 0.0),
                     f"{g.name} · {users} programas", 0.0 if asleep else (busy_v or 0.0))
        apps = [grp for grp in snap.groups if not grp.locked]
        self.card_procs.set(str(len(snap.groups)), f"{len(apps)} tuyos · {len(snap.procs)} procesos en total",
                            None)

    def _update_miners(self, snap: Snapshot) -> None:
        miners = snap.miners
        if not miners:
            self.banner.hide()
            return
        names = []
        for m in miners[:4]:
            names.append(f"<code>{m.name}</code> (PID {m.pid}) → <b>{m.desc.friendly}</b>")
        cpu = sum(m.cpu for m in miners)
        more = f" y {len(miners) - 4} más" if len(miners) > 4 else ""
        self.banner_text.setText(
            "<b>⚠ Se ha detectado minería de criptomonedas en este ordenador.</b><br>"
            + "; ".join(names) + more + f"<br>Consumo actual: {pct(cpu)} del procesador. "
            "Puedes limitarla, pasarla a la tarjeta gráfica o al procesador, o detenerla.")
        self.banner.show()
        new = [m for m in miners if (m.pid, m.create_time) not in self.known_miners]
        for m in miners:
            self.known_miners.add((m.pid, m.create_time))
        if new and self.tray and self.config["alert_miners"]:
            self.tray.showMessage("Minería de criptomonedas detectada",
                                  f"{new[0].desc.friendly} ({new[0].name}) se está ejecutando.",
                                  QSystemTrayIcon.Warning, 8000)

    def show_miners(self) -> None:
        self.tabs.setCurrentIndex(0)
        self.filter_seg.set_current("miners")
        self._on_filter("miners")
        if self.proxy.rowCount():
            self.table.selectRow(0)

    def _apply_rules(self, snap: Snapshot) -> None:
        rules = self.config["rules"]
        if not rules:
            return
        for g in snap.groups:
            if g.key in self.rules_applied or g.locked:
                continue
            rule = rules.get(g.root.name)
            if not rule:
                continue
            self.rules_applied.add(g.key)
            if "limit" in rule:
                self.throttler.set_limit(g.key, group_title(g), g.pids, float(rule["limit"]))
            if "nice" in rule and int(rule["nice"]) >= g.root.nice:
                control.set_priority(g.pids, int(rule["nice"]))
            self.status.showMessage(f"Regla guardada aplicada a {group_title(g)}", 5000)

    # ------------------------------------------------------------ selección
    def _on_filter(self, mode: str) -> None:
        self.proxy.set_mode(mode)

    def _on_simple(self, on: bool) -> None:
        self.config["simple_view"] = on
        self.selected_key = None
        self.sampler.refresh_now()

    def _on_select(self, *_):
        idx = self.table.selectionModel().selectedRows()
        if not idx:
            return
        key = self.proxy.data(idx[0], KEY_ROLE)
        if key != self.selected_key:
            self.selected_key = key
            self._refresh_detail(fresh=True)

    def _restore_selection(self) -> None:
        if not self.selected_key:
            return
        for row in range(self.proxy.rowCount()):
            idx = self.proxy.index(row, 0)
            if self.proxy.data(idx, KEY_ROLE) == self.selected_key:
                sm = self.table.selectionModel()
                if not sm.isRowSelected(row, QModelIndex()):
                    sm.blockSignals(True)
                    sm.select(idx, QItemSelectionModel.ClearAndSelect | QItemSelectionModel.Rows)
                    sm.blockSignals(False)
                    self.table.viewport().update()
                return

    def _refresh_detail(self, fresh: bool) -> None:
        g = self.groups_by_key.get(self.selected_key) if self.selected_key else None
        if g is None and self.selected_key and not fresh:
            self.detail.show_group(None, [], self.throttler, "cpu", fresh=True)
            return
        if not self.snapshot:
            return
        target = self.model.targets.get(g.key, "cpu") if g else "cpu"
        if g and g.key not in self.model.targets:
            target = control.current_target(g, self.snapshot.gpus)
        self.detail.show_group(g, self.snapshot.gpus, self.throttler, target, fresh=fresh)

    def _group(self, key: str) -> Group | None:
        return self.groups_by_key.get(key)

    # -------------------------------------------------------------- acciones
    def change_device(self, key: str, target: str) -> None:
        g = self._group(key)
        if not g or not self.snapshot:
            return
        name = group_title(g)
        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Question)
        msg.setWindowTitle("Cambiar dónde se ejecuta")
        msg.setText(f"¿Pasar «{name}» a {TARGETS[target].lower()}?")
        msg.setInformativeText(
            "Un programa que ya está funcionando no puede moverse en caliente: Vigía lo cerrará y lo volverá a "
            "abrir con la nueva configuración.\n\nGuarda antes cualquier trabajo pendiente en ese programa.")
        ok = msg.addButton("Cambiar y reiniciar", QMessageBox.AcceptRole)
        msg.addButton("Cancelar", QMessageBox.RejectRole)
        msg.exec()
        if msg.clickedButton() is not ok:
            return
        limit = self.throttler.limit_of(key)
        self.throttler.remove(key)
        self.setCursor(Qt.WaitCursor)
        try:
            res = control.relaunch(g, target, self.snapshot.gpus)
        finally:
            self.unsetCursor()
        if res.ok:
            new_key = f"app:{res.pid}" if self.simple_cb.isChecked() else f"pid:{res.pid}"
            if limit:
                self.throttler.set_limit(new_key, group_title(g), [res.pid], limit)
            self.selected_key = new_key
            QMessageBox.information(self, "Programa reiniciado",
                                    f"«{name}» se ha vuelto a abrir en {TARGETS[target].lower()} "
                                    f"(nuevo PID {res.pid}).\n\n{res.message}\n\nRegistro de salida: {res.log}")
        else:
            QMessageBox.warning(self, "No se pudo cambiar", res.message)
        self.sampler.refresh_now()

    def set_limit(self, key: str, value: int, remember: bool) -> None:
        g = self._group(key)
        if not g or g.locked:
            return
        self.throttler.set_limit(key, group_title(g), g.pids, float(value))
        if remember:
            self.config.set_rule(g.root.name, limit=None if value >= 100 else value)
        self.status.showMessage(f"{group_title(g)}: " + ("límite quitado" if value >= 100
                                                         else f"limitado al {value} % del procesador"), 5000)
        self.model.layoutChanged.emit()
        self._refresh_detail(fresh=False)

    def set_priority(self, key: str, nice: int, remember: bool) -> None:
        g = self._group(key)
        if not g or g.locked or g.root.nice == nice:
            if remember and g:
                self.config.set_rule(g.root.name, nice=None if nice == 0 else nice)
            return
        ok, msg = control.set_priority(g.pids, nice)
        if remember:
            self.config.set_rule(g.root.name, nice=None if nice == 0 else nice)
        if not ok:
            QMessageBox.warning(self, "Prioridad", msg)
        elif msg:
            self.status.showMessage(msg, 5000)
        self.sampler.refresh_now()

    def pause(self, key: str, do_pause: bool) -> None:
        g = self._group(key)
        if not g or g.locked:
            return
        if do_pause:
            errors = self.throttler.pause(g.pids)
            if errors:
                QMessageBox.warning(self, "Pausar", "Algunos procesos no se pudieron pausar por falta de permisos.")
            self.status.showMessage(f"{group_title(g)} en pausa. Pulsa «Reanudar» para continuar.", 6000)
        else:
            self.throttler.resume(g.pids)
            self.status.showMessage(f"{group_title(g)} reanudado.", 4000)
        self._refresh_detail(fresh=False)
        self.model.layoutChanged.emit()

    def kill(self, key: str) -> None:
        g = self._group(key)
        if not g or g.locked:
            return
        r = QMessageBox.question(self, "Finalizar programa",
                                 f"¿Cerrar «{group_title(g)}» ({len(g.procs)} procesos)?\n\n"
                                 "Se perderá cualquier trabajo sin guardar.")
        if r != QMessageBox.Yes:
            return
        self.throttler.remove(key)
        alive = control.terminate(g.pids)
        if alive:
            QMessageBox.warning(self, "Finalizar", "Algunos procesos no se pudieron cerrar.")
        self.sampler.refresh_now()

    def kill_root(self, key: str) -> None:
        g = self._group(key)
        if not g:
            return
        r = QMessageBox.question(self, "Finalizar como administrador",
                                 f"«{group_title(g)}» pertenece a otra cuenta. Se pedirá la contraseña de "
                                 "administrador para cerrarlo. ¿Continuar?")
        if r != QMessageBox.Yes:
            return
        pids = [p.pid for p in g.procs if p.is_miner] or g.pids
        if not control.terminate_as_root(pids):
            QMessageBox.warning(self, "Finalizar", "No se concedió el permiso o el proceso no se pudo cerrar.")
        self.sampler.refresh_now()

    def apply_shares(self, shares: dict, budget: int) -> None:
        names = []
        for key, share in shares.items():
            g = self._group(key)
            if not g or g.locked:
                continue
            limit = max(1.0, share * budget / 100)
            self.throttler.set_limit(key, group_title(g), g.pids, limit)
            names.append(f"{group_title(g)} {limit:.0f} %")
        self.status.showMessage("Reparto aplicado: " + ", ".join(names), 8000)
        self.model.layoutChanged.emit()

    def clear_shares(self, keys: list) -> None:
        for key in keys:
            self.throttler.remove(key)
        self.status.showMessage("Límites quitados.", 4000)
        self.model.layoutChanged.emit()

    # ---------------------------------------------------------- diálogos
    def open_launch_dialog(self) -> None:
        if not self.snapshot or not self.sampler.sampler:
            return
        dlg = LaunchDialog(self.sampler.sampler.desktop, self.snapshot.gpus, self)
        if dlg.exec() != QDialog.Accepted:
            return
        cmd, target, extra_env = dlg.result_command()
        if not cmd:
            return
        res = control.launch_new(cmd, target, self.snapshot.gpus, kind=dlg.kind(), extra_env=extra_env)
        if res.ok:
            self.status.showMessage(f"Abierto en {TARGETS[target].lower()} (PID {res.pid}).", 8000)
        else:
            QMessageBox.warning(self, "No se pudo abrir", res.message)
        self.sampler.refresh_now()

    def show_about(self) -> None:
        QMessageBox.about(self, f"Acerca de {APP_NAME}",
                          f"<h3>{APP_NAME} {__version__}</h3>"
                          "<p>Monitor de procesos en español para Arch Linux.</p>"
                          "<p>Muestra qué programas están en marcha, si usan el procesador o la tarjeta gráfica, "
                          "detecta la minería de criptomonedas y permite repartir el rendimiento.</p>"
                          "<p><b>Cómo funciona:</b> los límites de procesador se aplican pausando y reanudando el "
                          "programa muchas veces por segundo (como <i>cpulimit</i>) y solo duran mientras Vigía "
                          "está abierto. El cambio CPU ↔ GPU reinicia el programa con la configuración adecuada.</p>"
                          "<p>Licencia MIT · <a href='https://github.com/melvinfranco99/vigia'>"
                          "github.com/melvinfranco99/vigia</a></p>")

    def closeEvent(self, ev) -> None:
        if self.throttler.limits():
            r = QMessageBox.question(self, "Cerrar Vigía",
                                     "Hay límites de rendimiento activos. Al cerrar Vigía se quitarán y los programas "
                                     "volverán a funcionar sin límite. ¿Cerrar?")
            if r != QMessageBox.Yes:
                ev.ignore()
                return
        self.sampler.stop()
        self.throttler.stop()
        if self.tray:
            self.tray.hide()
        ev.accept()


class LaunchDialog(QDialog):
    """Abrir un programa nuevo eligiendo el dispositivo."""

    def __init__(self, desktop, gpus, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Abrir programa en…")
        self.setMinimumWidth(520)
        self.desktop = desktop
        self.apps = desktop.apps()
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Elige una aplicación instalada o escribe una orden:"))
        self.combo = QComboBox()
        self.combo.setEditable(True)
        self.combo.addItem("", "")
        for a in self.apps:
            self.combo.addItem(a.name, a.exec_line)
        self.combo.lineEdit().setPlaceholderText("Ej.: blender, xmrig --config=config.json…")
        lay.addWidget(self.combo)
        lay.addWidget(QLabel("¿Dónde debe ejecutarse?"))
        opts = [("cpu", "Procesador")]
        if control.find_gpu(gpus, "igpu"):
            opts.append(("igpu", "Gráfica integrada"))
        if control.find_gpu(gpus, "dgpu"):
            opts.append(("dgpu", "Gráfica dedicada"))
        self.seg = Segmented(opts)
        self.seg.set_current(opts[-1][0])
        lay.addWidget(self.seg)
        hint = QLabel("La salida del programa se guarda en ~/.local/state/vigia/.")
        hint.setProperty("muted", True)
        lay.addWidget(hint)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Abrir")
        bb.button(QDialogButtonBox.Cancel).setText("Cancelar")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def result_command(self) -> tuple[list[str], str, dict[str, str]]:
        idx = self.combo.currentIndex()
        text = self.combo.currentText().strip()
        exec_line = self.combo.itemData(idx) if idx > 0 and self.combo.itemText(idx) == text else text
        try:
            parts = shlex.split(exec_line or "")
        except ValueError:
            parts = (exec_line or "").split()
        parts = [p for p in parts if not (p.startswith("%") and len(p) == 2)]
        env_prefix = []
        while parts and "=" in parts[0] and not parts[0].startswith("/"):
            env_prefix.append(parts.pop(0))
        if parts and parts[0] == "env":
            parts.pop(0)
            while parts and "=" in parts[0]:
                env_prefix.append(parts.pop(0))
        extra = dict(kv.split("=", 1) for kv in env_prefix)
        return parts, self.seg.current(), extra

    def kind(self) -> str:
        from vigia.catalog import CATALOG
        cmd, _, _ = self.result_command()
        if not cmd:
            return ""
        e = CATALOG.get(os.path.basename(cmd[0]))
        return e.kind if e else ""


def _icon_path() -> str:
    here = os.path.dirname(os.path.abspath(__file__))
    for p in (os.path.join(here, "data", "vigia.svg"), "/usr/share/icons/hicolor/scalable/apps/vigia.svg"):
        if os.path.exists(p):
            return p
    return ""

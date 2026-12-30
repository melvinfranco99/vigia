"""Punto de entrada de la aplicación gráfica."""

from __future__ import annotations

import argparse
import signal
import sys

from vigia import APP_ID, APP_NAME, __version__


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="vigia", description="Monitor de procesos en español para Arch Linux.")
    parser.add_argument("--version", action="version", version=f"{APP_NAME} {__version__}")
    parser.add_argument("--resumen", action="store_true",
                        help="muestra en la terminal un resumen de los procesos y sale")
    args = parser.parse_args(argv)

    if args.resumen:
        return _summary()

    from PySide6.QtCore import QTimer
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtWidgets import QApplication

    QGuiApplication.setDesktopFileName("vigia")
    app = QApplication(sys.argv[:1])
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setOrganizationDomain(APP_ID)
    app.setStyle("Fusion")

    from vigia.main_window import MainWindow

    win = MainWindow(app)
    win.show()

    # Permite cerrar con Ctrl+C desde la terminal liberando antes los procesos limitados.
    signal.signal(signal.SIGINT, lambda *_: win.close())
    signal.signal(signal.SIGTERM, lambda *_: win.close())
    timer = QTimer()
    timer.start(300)
    timer.timeout.connect(lambda: None)
    return app.exec()


def _summary() -> int:
    import time

    from vigia.models import group_title
    from vigia.widgets import human_bytes, pct
    from vigia.monitor import Sampler

    s = Sampler()
    time.sleep(1.0)
    snap = s.sample()
    print(f"{APP_NAME} {__version__} — {len(snap.procs)} procesos, CPU {pct(snap.cpu_total)}")
    for g in snap.gpus:
        print(f"  {g.label}: {g.name}")
    if snap.miners:
        print("\n⚠ MINERÍA DE CRIPTOMONEDAS DETECTADA:")
        for m in snap.miners:
            print(f"  {m.name} (PID {m.pid}) → {m.desc.friendly}")
            for term, meaning in m.terms():
                print(f"      {term:<28} → {meaning}")
    print("\nProgramas que más consumen:")
    for g in sorted(snap.groups, key=lambda g: -g.cpu)[:15]:
        lock = "🔒" if g.locked else "  "
        print(f"  {lock} {pct(g.cpu):>7}  {human_bytes(g.mem):>9}  {group_title(g)}  [{g.root.name}]")
    return 0

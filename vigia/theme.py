"""Temas claro y oscuro."""

from __future__ import annotations

import os
from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QGuiApplication, QPalette


@dataclass(frozen=True)
class Theme:
    name: str
    bg: str
    surface: str
    surface2: str
    border: str
    text: str
    muted: str
    accent: str
    accent_text: str
    danger: str
    danger_bg: str
    warn: str
    ok: str
    cpu: str
    igpu: str
    dgpu: str
    selection: str


LIGHT = Theme("light", bg="#f4f6f8", surface="#ffffff", surface2="#eef2f5", border="#d9e0e6",
              text="#17212b", muted="#5b6b7a", accent="#0f8b8d", accent_text="#ffffff",
              danger="#c62828", danger_bg="#fdecea", warn="#b45309", ok="#15803d",
              cpu="#2563eb", igpu="#0f8b8d", dgpu="#7c3aed", selection="#d5eeee")
DARK = Theme("dark", bg="#0f1419", surface="#171e26", surface2="#1f2832", border="#2b3742",
             text="#e6edf3", muted="#93a4b4", accent="#2bb3b1", accent_text="#06201f",
             danger="#f87171", danger_bg="#3a1618", warn="#fbbf24", ok="#4ade80",
             cpu="#60a5fa", igpu="#2dd4bf", dgpu="#a78bfa", selection="#16393b")


def system_prefers_dark() -> bool:
    try:
        return QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
    except Exception:
        return False


def resolve(name: str) -> Theme:
    if name == "dark":
        return DARK
    if name == "light":
        return LIGHT
    return DARK if system_prefers_dark() else LIGHT


def apply(app, t: Theme) -> None:
    pal = QPalette()
    pal.setColor(QPalette.Window, QColor(t.bg))
    pal.setColor(QPalette.WindowText, QColor(t.text))
    pal.setColor(QPalette.Base, QColor(t.surface))
    pal.setColor(QPalette.AlternateBase, QColor(t.surface2))
    pal.setColor(QPalette.Text, QColor(t.text))
    pal.setColor(QPalette.Button, QColor(t.surface))
    pal.setColor(QPalette.ButtonText, QColor(t.text))
    pal.setColor(QPalette.Highlight, QColor(t.accent))
    pal.setColor(QPalette.HighlightedText, QColor(t.accent_text))
    pal.setColor(QPalette.ToolTipBase, QColor(t.surface))
    pal.setColor(QPalette.ToolTipText, QColor(t.text))
    pal.setColor(QPalette.PlaceholderText, QColor(t.muted))
    pal.setColor(QPalette.Disabled, QPalette.Text, QColor(t.muted))
    pal.setColor(QPalette.Disabled, QPalette.ButtonText, QColor(t.muted))
    pal.setColor(QPalette.Disabled, QPalette.WindowText, QColor(t.muted))
    app.setPalette(pal)
    app.setStyleSheet(stylesheet(t))


CHECK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "check.svg")


def stylesheet(t: Theme) -> str:
    return f"""
* {{ font-size: 10pt; }}
QMainWindow, QWidget#root {{ background: {t.bg}; }}
QToolTip {{ background: {t.surface}; color: {t.text}; border: 1px solid {t.border}; padding: 6px; border-radius: 6px; }}
QLabel {{ color: {t.text}; }}
QLabel[muted="true"] {{ color: {t.muted}; }}
QLabel#title {{ font-size: 17pt; font-weight: 700; }}
QLabel#subtitle {{ color: {t.muted}; }}
QLabel#h1 {{ font-size: 15pt; font-weight: 700; }}
QLabel#h2 {{ font-size: 11pt; font-weight: 700; margin-top: 6px; }}
QLabel#mono {{ font-family: monospace; color: {t.muted}; }}
QLabel#chip {{ border-radius: 9px; padding: 2px 9px; font-size: 9pt; font-weight: 600; }}
QFrame#card {{ background: {t.surface}; border: 1px solid {t.border}; border-radius: 12px; }}
QFrame#panel {{ background: {t.surface}; border: 1px solid {t.border}; border-radius: 12px; }}
QFrame#lockbox {{ background: {t.surface2}; border: 1px solid {t.border}; border-radius: 10px; }}
QFrame#minerbanner {{ background: {t.danger_bg}; border: 1px solid {t.danger}; border-radius: 12px; }}
QFrame#minerbanner QLabel {{ color: {t.text}; }}
QFrame#sep {{ background: {t.border}; max-height: 1px; min-height: 1px; border: none; }}
QLineEdit, QComboBox, QSpinBox {{ background: {t.surface}; border: 1px solid {t.border}; border-radius: 8px; padding: 6px 10px; color: {t.text}; }}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{ border: 1px solid {t.accent}; }}
QComboBox QAbstractItemView {{ background: {t.surface}; color: {t.text}; selection-background-color: {t.selection}; selection-color: {t.text}; border: 1px solid {t.border}; }}
QPushButton {{ background: {t.surface}; color: {t.text}; border: 1px solid {t.border}; border-radius: 8px; padding: 7px 14px; }}
QPushButton:hover {{ border-color: {t.accent}; }}
QPushButton:focus {{ border: 2px solid {t.accent}; }}
QPushButton:disabled {{ color: {t.muted}; background: {t.surface2}; }}
QPushButton[primary="true"] {{ background: {t.accent}; color: {t.accent_text}; border: 1px solid {t.accent}; font-weight: 600; }}
QPushButton[primary="true"]:disabled {{ background: {t.surface2}; color: {t.muted}; border-color: {t.border}; }}
QPushButton[danger="true"] {{ color: {t.danger}; border-color: {t.danger}; }}
QPushButton[seg="true"] {{ border-radius: 0; padding: 7px 12px; }}
QPushButton[seg="true"]:checked {{ background: {t.accent}; color: {t.accent_text}; border-color: {t.accent}; }}
QPushButton[seg="first"] {{ border-top-right-radius: 0; border-bottom-right-radius: 0; }}
QToolButton {{ background: transparent; border: 1px solid {t.border}; border-radius: 8px; padding: 6px; color: {t.text}; }}
QToolButton:hover {{ border-color: {t.accent}; }}
QTabWidget::pane {{ border: none; }}
QTabBar::tab {{ background: transparent; color: {t.muted}; padding: 9px 16px; border: none; border-bottom: 2px solid transparent; font-weight: 600; }}
QTabBar::tab:selected {{ color: {t.text}; border-bottom: 2px solid {t.accent}; }}
QTabBar::tab:hover {{ color: {t.text}; }}
QTableView {{ background: {t.surface}; alternate-background-color: {t.surface}; border: 1px solid {t.border}; border-radius: 12px;
             gridline-color: transparent; selection-background-color: {t.selection}; selection-color: {t.text}; outline: 0; }}
QTableView::item {{ border-bottom: 1px solid {t.surface2}; padding: 4px; }}
QHeaderView::section {{ background: {t.surface}; color: {t.muted}; border: none; border-bottom: 1px solid {t.border};
                        padding: 8px 6px; font-weight: 600; font-size: 9pt; }}
QScrollArea {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {t.border}; border-radius: 4px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {t.border}; border-radius: 4px; min-width: 30px; }}
QSlider::groove:horizontal {{ height: 6px; background: {t.surface2}; border-radius: 3px; border: 1px solid {t.border}; }}
QSlider::sub-page:horizontal {{ background: {t.accent}; border-radius: 3px; }}
QSlider::handle:horizontal {{ background: {t.surface}; border: 2px solid {t.accent}; width: 16px; height: 16px; margin: -7px 0; border-radius: 9px; }}
QSlider::handle:horizontal:disabled {{ border-color: {t.border}; }}
QSlider::sub-page:horizontal:disabled {{ background: {t.border}; }}
QCheckBox {{ color: {t.text}; spacing: 8px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border: 2px solid {t.muted}; border-radius: 4px; background: {t.surface}; }}
QCheckBox::indicator:hover {{ border-color: {t.accent}; }}
QCheckBox::indicator:checked {{ background: {t.accent}; border-color: {t.accent}; image: url("{CHECK}"); }}
QLabel#statvalue {{ font-size: 18pt; font-weight: 700; }}
QStatusBar {{ color: {t.muted}; }}
QSplitter::handle {{ background: transparent; width: 8px; }}
QMenu {{ background: {t.surface}; color: {t.text}; border: 1px solid {t.border}; padding: 4px; }}
QMenu::item:selected {{ background: {t.selection}; }}
QDialog {{ background: {t.bg}; }}
QListWidget {{ background: {t.surface}; border: 1px solid {t.border}; border-radius: 8px; color: {t.text}; }}
"""

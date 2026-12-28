from pathlib import Path
from PySide6.QtCore import Qt, QByteArray
from PySide6.QtGui import QIcon, QPixmap, QPainter
from PySide6.QtSvg import QSvgRenderer

ASSETS = Path(__file__).resolve().parent.parent / "assets"

PATHS = {
    "catalog": "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
    "installed": "M3 4h18v13H3z M8 21h8 M12 17v4 M8 10l3 3 5-6",
    "refresh": "M20 10a8 8 0 0 0-14-4L3 9m0-6v6h6 M4 14a8 8 0 0 0 14 4l3-3m0 6v-6h-6",
    "download": "M12 3v12m-5-5 5 5 5-5 M4 15v5h16v-5",
    "play": "M7 4l13 8-13 8z",
    "settings": "M3 7h3m6 0h9M3 17h9m6 0h3 M6 7a3 3 0 1 1 6 0 3 3 0 1 1-6 0 M12 17a3 3 0 1 1 6 0 3 3 0 1 1-6 0",
    "folder": "M2 6a1 1 0 0 1 1-1h6l3 3h9a1 1 0 0 1 1 1v10H2z",
    "search": "M17 10.5a6.5 6.5 0 1 1-13 0 6.5 6.5 0 1 1 13 0M16 16l5 5",
    "more": "M5 12h.2M12 12h.2M19 12h.2",
}


def icon(key, color="#c4c6da"):
    width = 3.5 if key == "more" else 1.85
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="none" stroke="{color}" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round" d="{PATHS[key]}"/></svg>'
    image = QPixmap(48, 48)
    image.fill(Qt.transparent)
    p = QPainter(image)
    QSvgRenderer(QByteArray(svg.encode())).render(p)
    p.end()
    return QIcon(image)


STYLE = """
QWidget {color:#ebecf5; font-size:14px; background:transparent;}
QMainWindow,QDialog,QMessageBox {background:#101116;}
QLabel#muted {color:#a3a6b8;font-size:13px;}
QLabel#brand {font-size:19px;font-weight:700;}
QLabel#title {font-size:27px;font-weight:700;}
QLabel#caption {font-size:12px;color:#9396ab;font-weight:600;letter-spacing:1px;}
QLabel#name {font-size:17px;font-weight:600;}
QWidget#sidebar {background:#17181f;border-right:1px solid #292a34;}
QFrame#card {background:#1b1c25;border:1px solid #2b2d39;border-radius:14px;}
QFrame#card:hover {border-color:#505267;background:#1e1f29;}
QFrame#foot {border-top:1px solid #252733;}
QLineEdit,QPushButton {border:1px solid #343644; border-radius:8px;background:#22232e;padding:8px 12px;}
QPushButton {font-weight:600;font-size:13px;}
QPushButton:hover {background:#30323f;border-color:#545768;}
QPushButton:focus,QLineEdit:focus {border-color:#9d8dfc;}
QPushButton:disabled {color:#9496a9;background:#22232c;border-color:#292b36;}
QPushButton#nav,QPushButton#more {border:0;background:transparent;color:#bbbdd0;text-align:left;padding:12px;}
QPushButton#more {padding:7px;}
QPushButton#nav:hover,QPushButton#more:hover {background:#242532;}
QPushButton#nav:checked {background:#30294b;color:#c2b2ff;}
QPushButton#primary {background:#7554de;border:1px solid #8767ec;color:white;}
QPushButton#primary:hover {background:#8664ee;}
QPushButton#open {background:#2e2846;border-color:#493e6c;color:#c8baff;}
QPushButton#open:hover {background:#403364;}
QPushButton#primary:disabled,QPushButton#open:disabled {background:#2c293c;color:#aba6c3;border-color:#3b374d;}
QProgressBar {height:4px;border:none;border-radius:2px;background:#353746;}
QProgressBar::chunk {background:#a087ff;border-radius:2px;}
QScrollArea {border:0;}
QScrollBar:vertical {background:transparent;width:8px;}
QScrollBar::handle:vertical {background:#3b3d4e;border-radius:4px;min-height:36px;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;}
QMenu {background:#222330;border:1px solid #444658;padding:5px;}
QMenu::item {padding:8px 22px 8px 12px;}
QMenu::item:selected {background:#463775;}
QCheckBox {spacing:10px;padding:5px;}
QToolTip {background:#282937;color:white;border:1px solid #50516a;padding:5px;}
"""

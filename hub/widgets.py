from pathlib import Path
from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QCheckBox, QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel,
                               QLineEdit, QProgressBar, QPushButton, QVBoxLayout)
from .catalog import PROJECTS
from .style import ASSETS, icon


def label(text, style="muted"):
    w = QLabel(text)
    w.setTextFormat(Qt.PlainText)
    w.setObjectName(style)
    return w


def button(text, callback, symbol="", style="", color="#c4c6da"):
    b = QPushButton(text)
    b.setCursor(Qt.PointingHandCursor)
    b.setObjectName(style)
    if symbol:
        b.setIcon(icon(symbol, color))
        b.setIconSize(QSize(18, 18))
    b.clicked.connect(lambda checked=False: callback())
    return b


class Settings(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Ajustes")
        self.setMinimumWidth(510)
        layout = QVBoxLayout(self)
        layout.setSpacing(14)
        layout.setContentsMargins(26, 26, 26, 26)
        layout.addWidget(label("Ajustes", "title"))
        layout.addWidget(label("Pasta de instalações", "name"))
        line = QHBoxLayout()
        self.folder = QLineEdit(str(parent.base))
        self.folder.setReadOnly(True)
        line.addWidget(self.folder)
        line.addWidget(button("Escolher", self.choose, "folder"))
        layout.addLayout(line)
        layout.addWidget(label("Trocar de pasta não move os projetos já instalados."))
        self.preview = QCheckBox("Incluir versões de teste (alpha, beta e preview)")
        self.preview.setChecked(parent.previews)
        layout.addWidget(self.preview)
        self.auto = QCheckBox("Atualizar projetos instalados ao iniciar o Hub")
        self.auto.setChecked(parent.auto)
        layout.addWidget(self.auto)
        layout.addWidget(label("Os launchers mantêm suas próprias configurações e requisitos."))
        actions = QHBoxLayout()
        actions.addStretch()
        actions.addWidget(button("Cancelar", self.reject))
        actions.addWidget(button("Salvar", self.accept, style="primary"))
        layout.addLayout(actions)

    def choose(self):
        folder = QFileDialog.getExistingDirectory(self, "Pasta de instalações", self.folder.text())
        if folder:
            self.folder.setText(str(Path(folder)))


class Card(QFrame):
    def __init__(self, hub, project):
        super().__init__()
        self.setObjectName("card")
        self.setMinimumWidth(232)
        self.setFixedHeight(160)
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 15, 16, 15)
        v.setSpacing(0)
        top = QHBoxLayout()
        top.setSpacing(10)
        badge = QLabel()
        badge.setPixmap(QIcon(str(ASSETS / f"{project}.ico")).pixmap(48, 48))
        top.addWidget(badge)
        titles = QVBoxLayout()
        titles.setSpacing(2)
        titles.addWidget(label(PROJECTS[project], "name"))
        titles.addWidget(label(project))
        top.addLayout(titles)
        top.addStretch()
        more = button("", lambda: hub.more(project, more), "more", "more")
        more.setAccessibleName("Opções de " + PROJECTS[project])
        top.addWidget(more, 0, Qt.AlignTop)
        v.addLayout(top)
        v.addStretch()
        self.info = label("")
        v.addWidget(self.info)
        self.bar = QProgressBar()
        self.bar.setFixedHeight(4)
        self.bar.setTextVisible(False)
        self.bar.hide()
        v.addWidget(self.bar)
        v.addSpacing(10)
        self.actions = QHBoxLayout()
        self.main = button("", lambda: hub.action(project), style="primary")
        self.main.setFixedHeight(35)
        self.actions.addWidget(self.main, 1)
        self.open = button("", lambda: hub.run(project), "play", "open")
        self.open.setToolTip("Abrir a versão instalada")
        self.open.setAccessibleName(self.open.toolTip())
        self.actions.addWidget(self.open)
        v.addLayout(self.actions)

    def render(self, hub, p):
        pkg, local = hub.package(p), hub.installed.get(p)
        updating = hub.upgrade(p)
        self.bar.hide()
        self.open.setVisible(updating)
        style, tint, active = "", "#a3a6b8", False
        text, symbol, info = "", "", ""
        if p in hub.errors:
            text, info = "Verificar pasta", "Instalação incompleta"
            self.info.setToolTip(hub.errors[p])
        elif local and not updating:
            text, symbol, style, active = "Abrir", "play", "open", True
            info, tint = "Instalado   ·   " + local["package"]["version"], "#72dabe"
        elif pkg:
            text, symbol, style, active = ("Atualizar" if updating else "Instalar"), "download", "primary", True
            info = f"{pkg.version}    ·    {pkg.size / 1_000_000:.0f} MB"
            if updating:
                tint = "#b4a2ff"
            elif pkg.preview:
                tint = "#e5be83"
            self.info.setToolTip(pkg.name)
        elif p not in hub.available:
            text, info = "Consultando…", "GitHub Releases"
        elif hub.available[p] is None:
            text, info = "Indisponível", "Falha ao consultar o GitHub"
        elif hub.available[p]:
            text, info = "Somente prévias", "Ative as versões de teste em Ajustes"
        else:
            text, info = "Indisponível", "Sem pacote compatível"
        if hub.busy == p:
            text, active = "Em andamento…", False
        elif p in hub.running:
            text, active = "Em execução", False
        self.main.setText(text)
        self.main.setIcon(icon(symbol, "#ffffff") if symbol else QIcon())
        self.main.setObjectName(style)
        self.main.style().unpolish(self.main)
        self.main.style().polish(self.main)
        self.main.setEnabled(active and (not hub.busy or style == "open"))
        self.open.setEnabled(p != hub.busy and p not in hub.running)
        self.info.setText(info)
        self.info.setStyleSheet(f"color:{tint};font-size:13px")

    def progress(self, stage, n, total):
        self.bar.show()
        self.bar.setRange(0, 100 if total else 0)
        percent = int(100 * n / total) if total else 0
        self.bar.setValue(percent)
        self.info.setText(f"{stage}   {percent}%" if total else stage + "…")

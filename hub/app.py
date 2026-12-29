import json
from pathlib import Path
import sys
import time

from PySide6.QtCore import (QLockFile, QObject, QRunnable, QStandardPaths, QThreadPool,
                            QTimer, QUrl, Qt, Signal)
from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtWidgets import (QApplication, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QMainWindow, QMenu, QMessageBox, QScrollArea, QVBoxLayout, QWidget)

from . import catalog, install, self_update
from .catalog import PROJECTS, VERSION
from .style import ASSETS, STYLE, icon
from .widgets import Card, Settings, button, label


class Signals(QObject):
    result = Signal(str, object, str)
    progress = Signal(str, str, int, int)


class Worker(QRunnable):
    def __init__(self, signals, project, task):
        super().__init__()
        self.signals, self.project, self.task = signals, project, task

    def run(self):
        last = 0

        def progress(stage, n, total):
            nonlocal last
            if not n or time.monotonic() - last >= 0.1:
                self.signals.progress.emit(self.project, stage, n, total)
                last = time.monotonic()
        try:
            value = self.task(progress)
        except Exception as e:
            self.signals.result.emit(self.project, None, str(e))
        else:
            self.signals.result.emit(self.project, value, "")


class Hub(QMainWindow):
    def __init__(self, home, check_hub=False):
        super().__init__()
        self.home = home
        self.setWindowTitle("Native Hub")
        self.setMinimumSize(845, 570)
        screen = QApplication.primaryScreen().availableGeometry()
        self.resize(min(1180, screen.width() - 50), min(835, screen.height() - 68))
        try:
            config = json.loads((home / "config.json").read_bytes())
        except (OSError, ValueError):
            config = {}
        self.base = Path(config.get("folder", home / "projects")).resolve()
        self.auto = config.get("auto", False)
        self.previews = config.get("previews", True)
        self.installed, self.available, self.errors, self.running = {}, {}, {}, {}
        self.stale, self.pending = set(), set()
        self.queue, self.busy, self.view, self.cols = [], None, 0, 3
        self.sync_pool = QThreadPool(self)
        self.sync_pool.setMaxThreadCount(3)
        self.sync_signals, self.signals = Signals(self), Signals(self)
        self.sync_signals.result.connect(self.fetched)
        self.signals.result.connect(self.finished)
        self.signals.progress.connect(self.progress)
        self.check_hub = check_hub
        self.hub_checking = False
        self.hub_ready = False
        self.hub_signals = Signals(self)
        self.hub_signals.result.connect(self.hub_checked)
        self.build()
        self.scan()
        self.refresh(False)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.timer.start(1000)

    def build(self):
        host = QWidget()
        self.setCentralWidget(host)
        frame = QHBoxLayout(host)
        frame.setContentsMargins(0, 0, 0, 0)
        frame.setSpacing(0)
        side = QWidget()
        side.setObjectName("sidebar")
        side.setFixedWidth(207)
        frame.addWidget(side)
        nav = QVBoxLayout(side)
        nav.setContentsMargins(15, 27, 15, 20)
        nav.setSpacing(6)
        brand = QHBoxLayout()
        mark = QLabel()
        mark.setPixmap(self.windowIcon().pixmap(36, 36))
        brand.addSpacing(5)
        brand.addWidget(mark)
        brand.addSpacing(4)
        brand.addWidget(label("Native Hub", "brand"))
        brand.addStretch()
        nav.addLayout(brand)
        nav.addSpacing(37)
        nav.addWidget(label("  BIBLIOTECA", "caption"))
        nav.addSpacing(5)
        self.tabs = []
        self.headings = ["Todos os projetos", "Instalados", "Atualizações"]
        for i, (title, key) in enumerate(zip(["Catálogo", "Instalados", "Atualizações"],
                                              ["catalog", "installed", "refresh"])):
            tab = button("  " + title, lambda index=i: self.switch(index), key, "nav")
            tab.setCheckable(True)
            nav.addWidget(tab)
            self.tabs.append(tab)
        nav.addStretch()
        nav.addWidget(button("  Instalações", self.open_base, "folder", "nav"))
        self.prefs = button("  Ajustes", self.settings, "settings", "nav")
        nav.addWidget(self.prefs)
        nav.addSpacing(9)
        self.version_label = label("  v" + VERSION)
        nav.addWidget(self.version_label)
        main = QVBoxLayout()
        main.setContentsMargins(28, 28, 22, 14)
        frame.addLayout(main, 1)
        head = QHBoxLayout()
        self.title = label("", "title")
        head.addWidget(self.title)
        head.addStretch()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Buscar console")
        self.search.setClearButtonEnabled(True)
        self.search.setMaximumWidth(225)
        self.search.addAction(icon("search"), QLineEdit.LeadingPosition)
        self.search.textChanged.connect(self.render)
        head.addWidget(self.search)
        head.addSpacing(10)
        self.sync = button("", self.refresh, "refresh")
        self.sync.setToolTip("Buscar versões no GitHub")
        self.sync.setAccessibleName(self.sync.toolTip())
        head.addWidget(self.sync)
        main.addLayout(head)
        self.summary = label("")
        main.addWidget(self.summary)
        main.addSpacing(12)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.canvas = QWidget()
        self.grid = QGridLayout(self.canvas)
        self.grid.setAlignment(Qt.AlignTop)
        self.grid.setSpacing(13)
        self.grid.setContentsMargins(0, 0, 8, 0)
        self.empty = label("")
        self.cards = {p: Card(self, p) for p in PROJECTS}
        scroll.setWidget(self.canvas)
        main.addWidget(scroll, 1)
        footer = QFrame()
        footer.setObjectName("foot")
        line = QHBoxLayout(footer)
        line.setContentsMargins(0, 10, 5, 2)
        self.status = label("Consultando versões…")
        line.addWidget(self.status, 1)
        line.addWidget(label(catalog.target().replace("-", " ").title()))
        main.addWidget(footer)

    def open_base(self):
        self.base.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.base)))

    def scan(self):
        self.installed.clear()
        self.errors.clear()
        for p in PROJECTS:
            try:
                install.recover(self.base, p)
                item = install.receipt(self.base, p)
                if item:
                    self.installed[p] = item
            except Exception as e:
                self.errors[p] = str(e)
        self.render()

    def settings(self):
        dlg = Settings(self)
        if not dlg.exec():
            return
        directory = Path(dlg.folder.text()).resolve()
        values = dict(folder=str(directory), auto=dlg.auto.isChecked(), previews=dlg.preview.isChecked())
        try:
            directory.mkdir(parents=True, exist_ok=True)
            catalog.write_json(self.home / "config.json", values)
        except OSError as e:
            QMessageBox.warning(self, "Não foi possível salvar", str(e))
            return
        self.base, self.auto, self.previews = directory, values["auto"], values["previews"]
        self.scan()

    def hub_checked(self, project, version, error):
        self.hub_checking = False
        if version:
            self.hub_ready = True
            self.version_label.setText("  v" + version + " ao reabrir")
            self.version_label.setToolTip("O Native Hub será atualizado na próxima abertura.")
        elif error:
            self.version_label.setToolTip("Atualização do Hub indisponível. " + error)
        else:
            self.version_label.setToolTip("O Hub está atualizado.")

    def refresh(self, force=True):
        if self.check_hub and not self.hub_checking and not self.hub_ready:
            self.hub_checking = True
            self.sync_pool.start(Worker(self.hub_signals, "native-hub",
                                        lambda progress: self_update.check(self.home, progress)))
        self.sync.setEnabled(False)
        self.pending = set(PROJECTS)
        self.stale.clear()
        self.status.setText("Consultando versões…")
        self.startup = not force
        for p in PROJECTS:
            self.sync_pool.start(Worker(self.sync_signals, p,
                lambda _, project=p: catalog.catalog(project, self.home / "cache", force)))

    def fetched(self, p, result, error):
        self.pending.discard(p)
        self.available[p], warning = result if result else (None, error)
        if warning:
            self.stale.add(p)
        self.render()
        if not self.pending:
            self.sync.setEnabled(True)
            if not self.busy:
                self.status.setText("Consulta parcial. Usando dados locais quando disponíveis."
                                    if self.stale else "Versões consultadas no GitHub")
            if self.startup and self.auto and not self.busy:
                self.queue = [k for k in PROJECTS if self.upgrade(k) and k not in self.stale]
                self.next_update()

    def next_update(self):
        while self.queue:
            p = self.queue.pop(0)
            if p not in self.running and self.upgrade(p):
                self.action(p)
                break

    def package(self, p):
        return catalog.latest(self.available.get(p) or [], self.previews)

    def upgrade(self, p):
        item, pkg = self.installed.get(p), self.package(p)
        return bool(item and pkg and catalog.version_key(pkg.version) >
                    catalog.version_key(item["package"]["version"]))

    def switch(self, i):
        self.view = i
        self.render()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        count = 4 if self.width() >= 1430 else 3 if self.width() >= 1140 else 2
        if count != self.cols:
            self.cols = count
            self.render()

    def render(self):
        for i, tab in enumerate(self.tabs):
            tab.setChecked(i == self.view)
        self.title.setText(self.headings[self.view])
        self.summary.setText(f"{len(PROJECTS)} projetos    ·    {len(self.installed)} instalados    ·    "
                             f"{sum(self.upgrade(p) for p in PROJECTS)} para atualizar")
        while self.grid.count():
            self.grid.takeAt(0).widget().hide()
        for col in range(4):
            self.grid.setColumnStretch(col, int(col < self.cols))
        index = 0
        term = self.search.text().strip().casefold()
        for p, card in self.cards.items():
            if (self.view == 1 and p not in self.installed or self.view == 2 and not self.upgrade(p)
                    or term not in (PROJECTS[p] + " " + p).casefold()):
                card.hide()
                continue
            self.grid.addWidget(card, index // self.cols, index % self.cols)
            card.render(self, p)
            if self.busy == p:
                card.progress(*self.current_progress)
            card.show()
            index += 1
        if not index:
            self.empty.setText("Nenhum projeto encontrado." if term else
                               "Instale um projeto pelo Catálogo." if self.view == 1 else
                               "Consultando versões…" if self.pending else
                               "Consulta incompleta. Verifique a conexão." if self.stale else
                               "Nenhuma atualização disponível.")
            self.grid.addWidget(self.empty, 0, 0, 1, self.cols)
            self.empty.show()

    def run(self, p):
        if p in self.running or self.busy == p:
            return
        try:
            self.running[p] = install.launch(self.base, p)
            self.status.setText("Launcher iniciado  ·  " + PROJECTS[p])
            self.render()
        except Exception as e:
            QMessageBox.warning(self, PROJECTS[p], str(e))

    def poll(self):
        for p, process in list(self.running.items()):
            if process.poll() is not None:
                del self.running[p]
                self.status.setText(f"{PROJECTS[p]}  ·  launcher encerrado (código {process.returncode})")
                self.render()

    def more(self, p, anchor):
        menu = QMenu(self)
        remote = f"https://github.com/fabegalo/{p}/releases"
        menu.addAction("Versões no GitHub", lambda: QDesktopServices.openUrl(QUrl(remote)))
        if p in self.errors:
            menu.addAction("Detalhes", lambda: QMessageBox.warning(self, PROJECTS[p], self.errors[p]))
        if p in self.installed:
            menu.addAction("Mostrar pasta", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.base / p))))
            if not self.busy and p not in self.running:
                menu.addAction("Verificar arquivos", lambda: self.start(p, "verify"))
                menu.addSeparator()
                menu.addAction("Desinstalar", lambda: self.remove(p))
        menu.exec(anchor.mapToGlobal(anchor.rect().bottomLeft()))
        menu.deleteLater()

    def remove(self, p):
        reply = QMessageBox.question(self, "Desinstalar",
            f"Remover {PROJECTS[p]}? Arquivos adicionados ou modificados serão mantidos.",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if reply == QMessageBox.Yes:
            self.start(p, "remove")

    def action(self, p):
        if p in self.installed and not self.upgrade(p):
            self.run(p)
        elif self.package(p):
            self.start(p, "install")

    def start(self, p, operation):
        if self.busy or p in self.running:
            return
        pkg = self.package(p) if operation == "install" else None
        if operation == "install" and pkg is None:
            return  # Only an explicit removal may pass None to manage().
        stage = {"remove": "Desinstalando", "verify": "Verificando",
                 "install": "Atualizando" if p in self.installed else "Instalando"}[operation]
        self.busy = p
        self.current_progress = (stage, 0, 0)
        self.prefs.setEnabled(False)
        self.render()
        self.status.setText(PROJECTS[p] + "   ·   " + stage + "…")

        def work(progress):
            if operation == "verify":
                install.verify(self.base, p, progress)
                return "Arquivos verificados"
            install.manage(self.base, p, pkg, progress)
            return "Instalação concluída" if pkg else "Projeto removido"
        QThreadPool.globalInstance().start(Worker(self.signals, p, work))

    def progress(self, p, stage, n, total):
        self.current_progress = (stage, n, total)
        self.cards[p].progress(stage, n, total)
        self.status.setText(PROJECTS[p] + "   ·   " + stage + "…")

    def finished(self, p, value, error):
        self.busy = None
        self.prefs.setEnabled(True)
        self.scan()
        self.status.setText(PROJECTS[p] + "   ·   " + (value or "Falha na operação"))
        if error:
            QMessageBox.warning(self, PROJECTS[p], error)
        self.next_update()

    def closeEvent(self, event):
        if self.busy:
            self.status.setText("Aguarde o fim da operação para fechar.")
            event.ignore()
            return
        self.sync_pool.clear()
        event.accept()


def self_test(expected):
    """Exercise the packaged Qt application offline without touching a user's library."""
    import ssl
    import tempfile
    import certifi
    if VERSION != expected:
        return 2
    ctx = ssl.create_default_context(cafile=certifi.where())
    if not ctx.get_ca_certs():
        return 3
    app = QApplication([sys.argv[0]])
    app.setWindowIcon(QIcon(str(ASSETS / "hub.ico")))
    app.setStyleSheet(STYLE)
    with tempfile.TemporaryDirectory() as folder:
        home = Path(folder)
        for key in PROJECTS:
            catalog.write_json(home / "cache" / (key + ".json"),
                               {"releases": [], "time": time.time()})
        window = Hub(home)
        window.setAttribute(Qt.WA_DontShowOnScreen)
        window.show()
        end = time.monotonic() + 8
        while window.pending and time.monotonic() < end:
            app.processEvents()
            time.sleep(0.01)
        ok = (not window.pending and not window.stale and len(window.cards) == 11
              and not window.grab().isNull() and not app.windowIcon().pixmap(32, 32).isNull()
              and all(not QIcon(str(ASSETS / (key + ".ico"))).pixmap(32, 32).isNull()
                      for key in PROJECTS))
        window.close()
        app.processEvents()
        return 0 if ok else 4


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Native Hub")
    app.setOrganizationName("Native Projects")
    app.setWindowIcon(QIcon(str(ASSETS / "hub.ico")))
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    home = Path(QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation))
    home.mkdir(parents=True, exist_ok=True)
    packaged = getattr(sys, "frozen", False)
    if packaged and "--hub-active" not in sys.argv and self_update.redirect(home):
        return 0
    lock = QLockFile(str(home / "native-hub.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(100):
        QMessageBox.information(None, "Native Hub", "O Native Hub já está aberto.")
        return 1
    window = Hub(home, check_hub=packaged)
    window.show()
    return app.exec()

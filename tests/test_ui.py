import os
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt

from hub.app import Hub
from hub import catalog, install


class Interface(unittest.TestCase):
    def test_catalog_and_open(self):
        app = QApplication.instance() or QApplication([])
        project = "psp-native"
        pkg = catalog.Package(project, "1.2.3", "test.zip", "f" * 64, 42, False)
        existing = {"package": {"version": "1.2.3"}}

        def available(key, *_):
            return ([pkg] if key == project else []), None

        with TemporaryDirectory() as home, patch.object(catalog, "catalog", available), \
                patch.object(install, "receipt", lambda _, p: existing if p == project else None), \
                patch.object(install, "launch") as run:
            window = Hub(Path(home))
            window.show()
            start = time.monotonic()
            while window.pending and time.monotonic() - start < 5:
                app.processEvents()
                QTest.qWait(10)
            self.assertFalse(window.pending)
            self.assertEqual(len(window.cards), 11)
            self.assertFalse(window.cards["xbox-native"].main.isEnabled())
            window.search.setText("psp")
            self.assertFalse(window.cards["ps1-native"].isVisible())
            QTest.mouseClick(window.cards[project].main, Qt.LeftButton)
            run.assert_called_once_with(window.base, project)
            window.close()
            window.deleteLater()
            app.processEvents()

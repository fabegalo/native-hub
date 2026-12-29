import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import zipfile

from hub import catalog, self_update as update


class HubUpdate(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.system = catalog.target()
        self.store = self.home / "hub-updates" / self.system
        self.entry = update.ENTRY[self.system.split("-")[0]]
        self.current = "0.2.1"

    def package(self, version="0.3.0", override=None):
        buf = io.BytesIO()
        stem = f"native-hub-{version}-{self.system}"
        data = dict(project="native-hub", target=self.system, version=version,
                    entry=self.entry, files={self.entry: hashlib.sha256(b"fake").hexdigest()})
        data.update(override or {})
        with zipfile.ZipFile(buf, "w") as archive:
            item = zipfile.ZipInfo(stem + "/" + self.entry)
            item.external_attr = 0o100755 << 16
            archive.writestr(item, b"fake")
            archive.writestr(stem + "/package.json", json.dumps(data))
        raw = buf.getvalue()
        name = stem + ".zip"
        asset = dict(name=name, digest="sha256:" + hashlib.sha256(raw).hexdigest(),
                     state="uploaded", size=len(raw),
                     browser_download_url=f"https://github.com/fabegalo/native-hub/releases/download/v{version}/{name}")
        return dict(tag_name="v" + version, draft=False, prerelease=False, assets=[asset]), raw

    def stage(self, version, error=0, corrupt=False, override=None):
        meta, raw = self.package(version, override)
        with patch.object(catalog, "VERSION", self.current), patch.object(
                catalog, "request", side_effect=[io.BytesIO(json.dumps(meta).encode()),
                                                 io.BytesIO(raw[:-1] if corrupt else raw)]), patch.object(
                update.install, "spawn", return_value=Mock(wait=Mock(return_value=error))) as spawn:
            result = update.check(self.home, lambda *_: None)
            if result:
                self.assertEqual(spawn.call_args.args[1:], ("--self-test", version))
            return result

    def test_only_newer_official_stable_matching_host(self):
        meta, _ = self.package()
        select = lambda: update.candidate(meta, self.current, self.system)
        self.assertEqual(select().version, "0.3.0")
        self.assertIsNone(update.candidate(meta, "0.3.0", self.system))
        self.assertIsNone(update.candidate(meta, "0.4.0", self.system))
        self.assertIsNone(update.candidate(meta, self.current, "other-arch"))
        for field in ("draft", "prerelease"):
            meta[field] = True
            self.assertIsNone(select())
            meta[field] = False
        meta["assets"][0]["browser_download_url"] = "https://example.org/a.zip"
        self.assertIsNone(select())
        self.assertNotIn("native-hub", catalog.PROJECTS)

    def test_failed_install_preserves_last_healthy_version(self):
        self.stage("0.3.0")
        self.current = "0.3.0"
        marker = self.store / "active.json"
        valid = marker.read_bytes()
        for options in (dict(corrupt=True), dict(error=2), dict(override={"entry": "../outside"}),
                        dict(override={"target": "other"}), dict(override={"files": {}})):
            with self.assertRaises(ValueError):
                self.stage("0.3.1", **options)
            self.assertEqual(marker.read_bytes(), valid)
        self.assertFalse(list(self.store.glob(".stage-*")))

    def test_next_open_and_rollback(self):
        self.stage("0.3.0")
        self.current = "0.3.0"
        self.stage("0.3.1")
        records = update.versions(self.store)
        self.assertEqual([r["version"] for r in records], ["0.3.1", "0.3.0"])
        with patch.object(catalog, "VERSION", "0.2.1"), patch.object(update.install, "spawn") as launch:
            launch.return_value.wait.side_effect = [1, 0]
            self.assertTrue(update.redirect(self.home))
            self.assertEqual(launch.call_count, 2)
            self.assertIn(records[1]["manifest"], launch.call_args.args[0].parts)
            for item in records:
                (self.store / item["manifest"] / self.entry).write_bytes(b"tampered")
            self.assertFalse(update.redirect(self.home))
            self.assertEqual(launch.call_count, 2)

    def test_offline_missing_and_corrupt_state(self):
        self.assertFalse(update.redirect(self.home))
        catalog.write_json(self.store / "active.json", [{"version": "9.0.0", "manifest": "../evil"}])
        self.assertFalse(update.redirect(self.home))
        with patch.object(catalog, "request", side_effect=OSError("offline")):
            with self.assertRaises(OSError):
                update.check(self.home, lambda *_: None)
        self.assertFalse(update.redirect(self.home))

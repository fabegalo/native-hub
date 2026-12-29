import hashlib
import io
import json
import os
from pathlib import Path
import stat
import tarfile
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import zipfile

from hub import catalog as c, install as i
from hub.archive import extract, layout

PROJECT = "snes-native"


def noop(*_):
    pass


def build(v, data=b"payload", platform="windows-x64"):
    pkg = c.Package(PROJECT, v, f"{PROJECT}-{v}-{platform}.zip",
                    hashlib.sha256(data).hexdigest(), len(data), "-" in v)
    return pkg, {"tag_name": "v" + v, "prerelease": pkg.preview, "assets": [
        {"name": pkg.name, "size": pkg.size, "digest": "sha256:" + pkg.digest,
         "state": "uploaded", "browser_download_url": pkg.url}]}


class HubTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()

    def test_projects(self):
        self.assertEqual(len(c.PROJECTS), 11)
        for project in c.PROJECTS:
            for system in ("windows-x64", "windows-arm64", "linux-x64", "linux-arm64",
                           "macos-arm64", "macos-x64"):
                name = project + "-1.0.0-" + system + (".tar.gz" if system.startswith("linux") else ".zip")
                pkg = c.Package(project, "1.0.0", name, "f" * 64, 8, False)
                row = {"tag_name": "v1.0.0", "prerelease": False, "assets": [
                    dict(name=name, size=8, digest="sha256:" + pkg.digest, state="uploaded",
                         browser_download_url=pkg.url)]}
                self.assertEqual([pkg], list(c.packages(project, [row], system)))

    def test_channels(self):
        releases = [build(v)[1] for v in ("1.1.0-alpha.2", "1.0.0", "1.1.0-alpha.11")]
        items = list(c.packages(PROJECT, releases, "windows-x64"))
        self.assertEqual(c.latest(items, True).version, "1.1.0-alpha.11")
        self.assertEqual(c.latest(items, False).version, "1.0.0")
        self.assertGreater(c.version_key("1.1.0"), c.version_key("1.1.0-rc.10"))
        self.assertIsNone(c.latest([], True))

    def test_reject_other_sources(self):
        for k, v in (("browser_download_url", "https://example.org/file"), ("digest", None),
                     ("state", "draft"), ("size", -1)):
            _, row = build("1.0.0")
            row["assets"][0][k] = v
            self.assertEqual([], list(c.packages(PROJECT, [row], "windows-x64")))
        self.assertFalse(list(c.packages(PROJECT, [build("1.0.0")[1]], "linux-arm64")))

    def test_cache_offline(self):
        pkg, row = build("1.0.0")
        with patch.object(c, "target", return_value="windows-x64"):
            c.write_json(self.base / (PROJECT + ".json"), {"releases": [row], "time": 0})
            with patch.object(c, "request", side_effect=OSError("offline")):
                self.assertEqual(c.catalog(PROJECT, self.base), ([pkg], "offline"))

    def test_bad_paths(self):
        for name in ("../outside", "C:/bad", "\\server\\share", "a/../file", "NUL.bin",
                     "/abs", "path//name", "com1.x", "aux", "file:stream", "foo./new"):
            with self.assertRaises(ValueError, msg=name):
                i.safe(self.base, name)

    def test_escaping_archive(self):
        path = self.base / "bad.zip"
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("../outside", b"no")
        with self.assertRaises(ValueError):
            extract(path, self.base / "staged", noop)
        self.assertFalse((self.base / "outside").exists())

    def test_tar_layout(self):
        path, stage = self.base / "test.tar.gz", self.base / "stage"
        with tarfile.open(path, "w:gz") as tar:
            item = tarfile.TarInfo(PROJECT)
            item.mode, item.size = 0o755, 3
            tar.addfile(item, io.BytesIO(b"abc"))
        files = extract(path, stage, noop)
        self.assertEqual(layout(stage, PROJECT, files, "linux-x64")[1], PROJECT)

    def test_xbox_launcher(self):
        # The desktop launcher wins over the CLI; the first package had only the CLI.
        for folder in ("", "pkg/"):
            for index, names in enumerate((["xbox-native.exe"], ["xbox-native.exe", "xbox-launcher.exe"])):
                path = self.base / f"xbox{len(folder)}{index}.zip"
                with zipfile.ZipFile(path, "w") as z:
                    for name in names:
                        z.writestr(folder + name, b"app")
                    z.writestr(folder + "README.md", b"text")
                stage = path.with_suffix("")
                files = extract(path, stage, noop)
                self.assertEqual(layout(stage, "xbox-native", files, "windows-x64")[1], names[-1])

    def test_framework_links(self):
        path = self.base / "mac.zip"
        with zipfile.ZipFile(path, "w") as z:
            exe = zipfile.ZipInfo(f"{PROJECT}.app/Contents/MacOS/{PROJECT}")
            exe.external_attr = (stat.S_IFREG | 0o755) << 16
            z.writestr(exe, b"app")
            link = zipfile.ZipInfo("link")
            link.external_attr = (stat.S_IFLNK | 0o777) << 16
            z.writestr(link, exe.filename)
        stage = self.base / "staged"
        if os.name == "nt":
            with self.assertRaisesRegex(ValueError, "Link"):
                extract(path, stage, noop)
            return
        files = extract(path, stage, noop)
        self.assertEqual(layout(stage, PROJECT, files, "macos-arm64")[1], exe.filename)
        (stage / "link").unlink()
        (stage / "link").symlink_to(path)
        with self.assertRaises(ValueError):
            layout(stage, PROJECT, files, "macos-arm64")

    def apply(self, v, corrupt=False):
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w") as z:
            z.writestr("pkg/snes-native.exe", v)
            z.writestr("pkg/files/one.txt", v)
            z.writestr("pkg/data/options.ini", b"default")
        raw = data.getvalue()
        pkg, _ = build(v, raw)
        with patch.object(c, "target", return_value="windows-x64"), \
                patch.object(c, "request", return_value=io.BytesIO(raw[::-1] if corrupt else raw)):
            i.manage(self.base, PROJECT, pkg, noop)

    def test_install_update_remove_reinstall(self):
        self.apply("1.0.0")
        root = self.base / PROJECT
        save = root / "data/slot.sav"
        save.write_bytes(b"original")
        self.apply("1.2.0")
        i.verify(self.base, PROJECT, noop)
        self.assertEqual((root / "snes-native.exe").read_text(), "1.2.0")
        with self.assertRaises(ValueError):
            self.apply("1.0.0")
        i.manage(self.base, PROJECT, None, noop)
        self.assertFalse((root / "snes-native.exe").exists())
        self.assertEqual(save.read_bytes(), b"original")
        self.apply("1.2.0")
        self.assertEqual(save.read_bytes(), b"original")

    def test_unmanaged_folder(self):
        root = self.base / PROJECT
        root.mkdir()
        (root / "save").touch()
        with self.assertRaises(ValueError):
            self.apply("1.0.0")
        self.assertTrue((root / "save").exists())

    def test_modified_data(self):
        self.apply("1.0.0")
        options = self.base / PROJECT / "data/options.ini"
        options.write_bytes(b"user")
        with self.assertRaises(ValueError):
            self.apply("1.1.0")
        i.manage(self.base, PROJECT, None, noop)
        self.assertEqual(options.read_bytes(), b"user")

    def test_invalid_download(self):
        self.apply("1.0.0")
        with self.assertRaises(ValueError):
            self.apply("1.1.0", True)
        self.assertEqual(i.receipt(self.base, PROJECT)["package"]["version"], "1.0.0")
        i.verify(self.base, PROJECT, noop)

    def test_locked_rollback(self):
        self.apply("1.0.0")
        replace = Path.replace

        def locked(source, target):
            if "unpacked" in source.parts and source.name == "snes-native.exe":
                raise PermissionError("locked")
            return replace(source, target)

        with patch.object(Path, "replace", locked), self.assertRaises(PermissionError):
            self.apply("1.1.0")
        self.assertEqual(i.receipt(self.base, PROJECT)["package"]["version"], "1.0.0")
        i.verify(self.base, PROJECT, noop)

    def test_launch(self):
        self.apply("1.0.0")
        with patch.object(c, "target", return_value="windows-x64"), patch.object(i.subprocess, "Popen") as call:
            i.launch(self.base, PROJECT)
            self.assertEqual(call.call_args.kwargs["cwd"], self.base / PROJECT)
            self.assertEqual(call.call_args.args[0], [str(self.base / PROJECT / "snes-native.exe")])
            (self.base / PROJECT / "snes-native.exe").write_bytes(b"changed")
            with self.assertRaises(ValueError):
                i.launch(self.base, PROJECT)

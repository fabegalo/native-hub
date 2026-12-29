"""Install stable Hub updates per user. The original launcher remains the fallback."""
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from . import archive, catalog, install

PROJECT = "native-hub"
API = "https://api.github.com/repos/fabegalo/native-hub/releases/latest"
ENTRY = {"windows": "native-hub.exe", "linux": "native-hub",
         "macos": "Native Hub.app/Contents/MacOS/native-hub"}


def candidate(release, current, system):
    if release.get("draft") or release.get("prerelease"):
        return None
    pkg = catalog.latest(catalog.packages(PROJECT, [release], system), False)
    if pkg and catalog.version_key(pkg.version) > catalog.version_key(current):
        return pkg


def validate(root, version, system, digest=None):
    """Check the fixed entry, the manifest and every installed file before execution."""
    catalog.version_key(version)
    if "-" in version or root.is_symlink() or root.resolve().parent != root.parent.resolve():
        raise ValueError("Instalação inválida do Hub")
    manifest = root / "package.json"
    if manifest.is_symlink() or not manifest.is_file():
        raise ValueError("Manifesto do Hub ausente")
    actual = archive.file_hash(manifest)
    if digest is not None and actual != digest:
        raise ValueError("Manifesto do Hub alterado")
    data = json.loads(manifest.read_bytes())
    name = ENTRY[system.split("-")[0]]
    if (data.get("project"), data.get("version"), data.get("target"), data.get("entry")) != (
            PROJECT, version, system, name):
        raise ValueError("Pacote incompatível com este Hub")
    exe = root / name
    if exe.is_symlink() or not exe.is_file() or not os.access(exe, os.X_OK):
        raise ValueError("Executável inválido")
    files = {}
    base = root.resolve()
    for path in root.rglob("*"):
        if path == manifest:
            continue
        if path.is_symlink():
            if os.name == "nt" or not path.resolve(strict=True).is_relative_to(base):
                raise ValueError("Link inválido no Hub")
        elif path.is_junction():
            raise ValueError("Junção inválida no Hub")
        elif path.is_dir():
            continue
        files[path.relative_to(root).as_posix()] = archive.file_hash(path)
    if files != data["files"]:
        raise ValueError("Arquivos da atualização do Hub alterados")
    return exe, actual


def versions(store):
    try:
        items = json.loads((store / "active.json").read_bytes())
        if isinstance(items, list):
            return [item for item in items[:2] if isinstance(item, dict) and
                    re.fullmatch(r"\d+\.\d+\.\d+", str(item.get("version", ""))) and
                    re.fullmatch(r"[0-9a-f]{64}", str(item.get("manifest", "")))]
    except (OSError, ValueError):
        pass
    return []


def check(home, progress):
    system = catalog.target()
    with catalog.request(API, {"Accept": "application/vnd.github+json"}) as response:
        pkg = candidate(json.loads(response.read(2 * 1024**2)), catalog.VERSION, system)
    if not pkg:
        return None
    store = home / "hub-updates" / system
    store.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".stage-", dir=store) as tmp:
        path = Path(tmp) / pkg.name
        catalog.download(pkg, path, progress)
        stage = Path(tmp) / "unpacked"
        archive.extract(path, stage, progress)
        folder = stage / f"{PROJECT}-{pkg.version}-{system}"
        exe, digest = validate(folder, pkg.version, system)
        progress("Testando", 0, 1)
        test = install.spawn(exe, "--self-test", pkg.version)
        try:
            code = test.wait(timeout=60)
        except subprocess.TimeoutExpired:
            test.kill()
            test.wait()
            raise
        if code:
            raise ValueError("Falha no teste da nova versão do Hub")
        validate(folder, pkg.version, system, digest)
        destination = store / digest
        if destination.exists():
            validate(destination, pkg.version, system, digest)
        else:
            folder.rename(destination)
        old = versions(store)
        active = [{"version": pkg.version, "manifest": digest}]
        active += [r for r in old if r["version"] == catalog.VERSION][:1]
        catalog.write_json(store / "active.json", active)
        # Never remove a directory with user changes or the running installation.
        for item in old:
            if item in active:
                continue
            try:
                obsolete = store / item["manifest"]
                validate(obsolete, item["version"], system, item["manifest"])
                shutil.rmtree(obsolete)
            except (OSError, ValueError, KeyError, TypeError, RuntimeError):
                pass
    return pkg.version


def redirect(home):
    """Try the last healthy release, then its predecessor, then the original app."""
    system = catalog.target()
    store = home / "hub-updates" / system
    for item in versions(store):
        try:
            version, digest = item["version"], item["manifest"]
            if catalog.version_key(version) <= catalog.version_key(catalog.VERSION):
                continue
            exe, _ = validate(store / digest, version, system, digest)
            child = install.spawn(exe, "--hub-active")
            try:
                if child.wait(timeout=3) == 0:
                    return True
            except subprocess.TimeoutExpired:
                return True
        except (OSError, ValueError, KeyError, TypeError, RuntimeError):
            continue
    return False

"""Install only release-owned files. Keep mutable console state in place."""
from dataclasses import asdict
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from . import catalog
from .archive import extract, file_hash, layout, relative
import psutil

RECEIPT = ".native-hub.json"
RETAINED = ".native-hub-data"


def location(base, project):
    if project not in catalog.PROJECTS:
        raise ValueError("Projeto inválido")
    dest = base / project
    if dest.is_symlink() or dest.is_junction():
        raise ValueError("A pasta de instalação é um link")
    return dest


def safe(root, name):
    path = root / relative(name)
    for parent in path.parents:
        if parent == root:
            break
        if parent.is_symlink() or parent.is_junction():
            raise ValueError("Pasta redirecionada dentro do projeto")
    if path.is_junction():
        raise ValueError("Pasta redirecionada")
    return path


def receipt(base, project):
    dest = location(base, project)
    path = dest / RECEIPT
    if path.is_symlink():
        raise ValueError("Recibo inválido")
    if not path.exists():
        return None
    data = json.loads(path.read_bytes())
    if (data["package"]["project"] != project or data["entry"] not in data["files"]
            or RECEIPT in data["files"] or data.get("format") != 1):
        raise ValueError("Recibo inválido")
    catalog.version_key(data["package"]["version"])
    relative(data["entry"])
    return data


def recover(base, project):
    """Roll back an interrupted transaction before allowing another operation."""
    dest = location(base, project)
    tx = base / (".hub-" + project)
    if tx.is_symlink() or tx.is_junction():
        raise ValueError("Transação inválida")
    journal = tx / "journal.json"
    if not tx.exists():
        return
    if not (tx / "owner").is_file() or (tx / "owner").read_text() != "native-hub-v1":
        raise ValueError(f"Pasta de trabalho ocupada: {tx}")
    if journal.exists():
        plan = json.loads(journal.read_bytes())
        for name in reversed(plan["names"]):
            old = safe(tx, "backup/" + name)
            path = safe(dest, name)
            if os.path.lexists(old):
                old.replace(path)
            elif name in plan["new"] and os.path.lexists(path):
                if file_hash(path) != plan["new"][name]:
                    raise ValueError(f"Arquivo alterado durante recuperação: {name}")
                path.unlink()
        journal.unlink()
    shutil.rmtree(tx)


def commit(dest, tx, current, stage=None, new=None):
    before = current["files"] if current else {}
    after = new["files"] if new else {}
    if any(Path(n).parts[0].casefold() in (RECEIPT, RETAINED) for n in after):
        raise ValueError("Nome reservado no pacote")
    if not current and not dest.exists():
        # A fresh package is on the same filesystem. One rename publishes the whole tree.
        catalog.write_json(stage / RECEIPT, new)
        stage.rename(dest)
        return
    retained = dest / RETAINED
    if not current and any(dest.iterdir()):
        if retained.is_symlink() or not retained.is_file() or retained.read_text() != dest.name:
            raise ValueError("Pasta já ocupada. Escolha outra biblioteca em Ajustes.")
    dest.mkdir(exist_ok=True)
    changed = []
    added = {}
    for name in sorted(before.keys() | after.keys()):
        path = safe(dest, name)
        if os.path.lexists(path):
            if name not in before:
                raise ValueError(f"Arquivo local em conflito: {name}")
            if file_hash(path) != before[name]:
                if name in after:
                    raise ValueError(f"Arquivo modificado localmente: {name}")
                continue
            if before[name] == after.get(name):
                continue
        elif name in after:
            added[name] = after[name]
        else:
            continue
        changed.append(name)
    if new:
        catalog.write_json(tx / "receipt", new)
        if not current:
            added[RECEIPT] = file_hash(tx / "receipt")
    changed.append(RECEIPT)
    journal = tx / "journal.json"
    catalog.write_json(journal, {"names": changed, "new": added})
    for name in changed:
        path = safe(dest, name)
        path.parent.mkdir(exist_ok=True, parents=True)
        if os.path.lexists(path):
            backup = tx / "backup" / name
            backup.parent.mkdir(parents=True, exist_ok=True)
            path.replace(backup)
        if name == RECEIPT and new:
            (tx / "receipt").replace(path)
        elif name in after:
            (stage / name).replace(path)
    if not new and not retained.exists():
        with retained.open("x") as marker:
            marker.write(dest.name)
    journal.unlink()


def check_closed(dest):
    # Also protect consoles that were opened outside the Hub.
    for process in psutil.process_iter(["exe"]):
        exe = process.info["exe"]
        if exe and Path(exe).is_relative_to(dest):
            raise ValueError("Feche o launcher e a sessão do console antes de continuar.")


def manage(base, project, package, progress):
    """None uninstalls only unchanged package files."""
    base.mkdir(exist_ok=True, parents=True)
    recover(base, project)
    dest = location(base, project)
    old = receipt(base, project)
    if old:
        check_closed(dest)
    if package is None and not old:
        raise ValueError("Projeto não instalado")
    if package and (package.project != project or
                    (old and catalog.version_key(package.version) <
                     catalog.version_key(old["package"]["version"]))):
        raise ValueError("Pacote incorreto ou versão anterior")
    tx = base / (".hub-" + project)
    tx.mkdir()
    (tx / "owner").write_text("native-hub-v1")
    try:
        if not package:
            commit(dest, tx, old)
            return
        if shutil.disk_usage(base).free < package.size + 32 * 1024**2:
            raise OSError("Espaço insuficiente para o download")
        archive = tx / relative(package.name)
        catalog.download(package, archive, progress)
        folder = tx / "unpacked"
        hashes = extract(archive, folder, progress)
        root, entry, files = layout(folder, project, hashes, catalog.target())
        progress("Instalando", 0, 0)
        if old:
            check_closed(dest)
        new = {"format": 1, "entry": entry, "package": asdict(package),
               "files": files, "system": catalog.target()}
        commit(dest, tx, old, root, new)
    finally:
        recover(base, project)


def verify(base, project, progress):
    dest = location(base, project)
    files = receipt(base, project)["files"]
    for index, (name, digest) in enumerate(files.items()):
        if index % 50 == 0:
            progress("Verificando", index, len(files))
        if file_hash(safe(dest, name)) != digest:
            raise ValueError(f"Arquivo diferente do pacote: {name}")


def launch(base, project):
    data = receipt(base, project)
    exe = safe(location(base, project), data["entry"])
    if data["system"] != catalog.target() or exe.is_symlink() or file_hash(exe) != data["files"][data["entry"]]:
        raise ValueError("Launcher incompatível ou alterado")
    return spawn(exe)


def spawn(exe, *arguments):
    """Start a separate installed app without inheriting PyInstaller's loader paths."""
    env = os.environ.copy()
    for key in ("QT_PLUGIN_PATH", "QML2_IMPORT_PATH", "QT_QPA_PLATFORM_PLUGIN_PATH"):
        env.pop(key, None)
    if getattr(sys, "frozen", False):
        env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
        for key in ("LD_LIBRARY_PATH", "DYLD_LIBRARY_PATH"):
            env.pop(key, None)
            if key + "_ORIG" in env:
                env[key] = env[key + "_ORIG"]
        env["PATH"] = os.pathsep.join(s for s in env.get("PATH", "").split(os.pathsep)
                                     if not s.startswith(sys._MEIPASS))
    reset = sys.platform == "win32" and getattr(sys, "frozen", False)
    if reset:
        import ctypes
        ctypes.windll.kernel32.SetDllDirectoryW(None)
    try:
        return subprocess.Popen([str(exe), *arguments], cwd=exe.parent, env=env)
    finally:
        if reset:
            ctypes.windll.kernel32.SetDllDirectoryW(sys._MEIPASS)

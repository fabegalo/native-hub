"""Extract a single release into a private, empty staging area."""
import hashlib
import ntpath
import os
from pathlib import Path, PureWindowsPath
import shutil
import stat
import tarfile
import zipfile

MAX_UNPACKED = 12 * 1024**3
MAX_ENTRIES = 150_000


def relative(name):
    if not name or "\\" in name or ":" in name or "\0" in name:
        raise ValueError("Caminho inválido")
    for part in name.split("/"):
        if (part in ("", ".", "..") or part.endswith((" ", "."))
                or any(ord(c) < 32 or c in '<>"|?*' for c in part)
                or (ntpath.isreserved(part) if hasattr(ntpath, "isreserved")
                    else PureWindowsPath(part).is_reserved())):
            raise ValueError("Caminho inválido no pacote")
    return Path(name)


def stream(archive):
    if isinstance(archive, zipfile.ZipFile):
        for item in archive.infolist():
            mode = item.external_attr >> 16
            kind = "dir" if item.is_dir() else "link" if stat.S_ISLNK(mode) else "file"
            if item.flag_bits & 1 or stat.S_IFMT(mode) not in (0, stat.S_IFREG, stat.S_IFDIR, stat.S_IFLNK):
                raise ValueError("Entrada ZIP não suportada")
            if kind == "link" and item.file_size > 4096:
                raise ValueError("Link longo demais")
            yield (item.filename, kind, mode, item.file_size, item,
                   archive.read(item).decode() if kind == "link" else "")
    else:
        for item in archive:
            if not (item.isfile() or item.isdir() or item.issym()):
                raise ValueError("Entrada TAR não suportada")
            kind = "dir" if item.isdir() else "link" if item.issym() else "file"
            yield item.name.removeprefix("./"), kind, item.mode, item.size, item, item.linkname


def file_hash(path):
    if path.is_symlink():
        return "link:" + os.readlink(path)
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def extract(archive_path, stage, progress):
    stage.mkdir()
    zipped = archive_path.name.endswith(".zip")
    archive = zipfile.ZipFile(archive_path) if zipped else tarfile.open(archive_path, "r:gz")
    with archive:
        entries = []
        seen = set()
        total = 0
        for name, kind, mode, size, item, link in stream(archive):
            if name in ("", ".") and kind == "dir":
                continue
            path = relative(name.removesuffix("/"))
            if path in seen or size < 0 or len(entries) >= MAX_ENTRIES:
                raise ValueError("Pacote inválido ou grande demais")
            seen.add(path)
            total += size
            if total > MAX_UNPACKED:
                raise ValueError("Limite de extração excedido")
            entries.append((path, kind, mode, item, link))
        if total + 32 * 1024**2 > shutil.disk_usage(stage).free:
            raise OSError("Espaço insuficiente para extrair")
        links, hashes = {}, {}
        for index, (path, kind, mode, item, link) in enumerate(entries):
            out = stage / path
            if index % 50 == 0:
                progress("Extraindo", index, len(entries))
            if kind == "dir":
                out.mkdir(parents=True, exist_ok=True)
                continue
            out.parent.mkdir(parents=True, exist_ok=True)
            if kind == "link":
                if os.name == "nt" or not link or link.startswith("/") or "\\" in link or ":" in link:
                    raise ValueError("Link não suportado")
                links[out] = link
                continue
            h = hashlib.sha256()
            with (archive.open(item) if zipped else archive.extractfile(item)) as src, out.open("xb") as dst:
                while block := src.read(512 * 1024):
                    h.update(block)
                    dst.write(block)
            if os.name != "nt":
                out.chmod(0o755 if mode & 0o111 else 0o644)
            hashes[out] = h.hexdigest()
        # Framework links on macOS must resolve inside the package. No writes follow links.
        for path, link in links.items():
            path.symlink_to(link)
            hashes[path] = "link:" + link
        return hashes


def layout(stage, project, hashes, system):
    launchers = [project]
    if project in ("xone-native", "n64-native"):
        launchers = [project.removesuffix("-native") + "-launcher"]
    elif project == "xbox-native":
        # Packages before the desktop launcher carry only the CLI.
        launchers = ["xbox-launcher", project]
    if system.startswith("windows"):
        launchers = [n + ".exe" for n in launchers]
    if system.startswith("macos"):
        launchers += [f"{n}.app/Contents/MacOS/{n}" for n in launchers]
    children = list(stage.iterdir())
    roots = [stage]
    if len(children) == 1 and not children[0].is_symlink() and children[0].is_dir():
        roots.append(children[0])
    for root in roots:
        for name in launchers:
            entry = root / name
            if entry not in hashes or entry.is_symlink() or not entry.is_file() or not entry.stat().st_size:
                continue
            files = {}
            for path, digest in hashes.items():
                if path.is_symlink() and not path.resolve(strict=True).is_relative_to(root.resolve()):
                    raise ValueError("Link fora do projeto")
                files[path.relative_to(root).as_posix()] = digest
            if not system.startswith("windows") and not os.access(entry, os.X_OK):
                raise ValueError("Launcher sem permissão de execução")
            return root, name, files
    raise ValueError("O pacote não contém o launcher esperado")

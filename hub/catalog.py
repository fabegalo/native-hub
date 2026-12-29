"""Catalog of official, independently released Native Projects packages."""
from dataclasses import dataclass
from pathlib import Path
import hashlib
import json
import os
import platform
import re
import ssl
import sys
import tempfile
import time
import certifi
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler, HTTPSHandler

PROJECTS = {
    "x360-native": "Xbox 360", "ps2-native": "PlayStation 2",
    "ps3-native": "PlayStation 3", "psp-native": "PSP",
    "psvita-native": "PS Vita", "ps1-native": "PlayStation",
    "snes-native": "Super Nintendo", "megadrive-native": "Mega Drive",
    "n64-native": "Nintendo 64", "xbox-native": "Xbox", "xone-native": "Xbox One",
}
VERSION = ((Path(sys._MEIPASS) / "VERSION").read_text().strip()
           if getattr(sys, "frozen", False) else "0.1.1-dev")
MAX_DOWNLOAD = 4 * 1024**3


def target():
    osname = {"win32": "windows", "linux": "linux", "darwin": "macos"}[sys.platform]
    machine = os.environ.get("PROCESSOR_ARCHITEW6432") or platform.machine()
    arch = {"amd64": "x64", "x86_64": "x64", "arm64": "arm64", "aarch64": "arm64"}
    return osname + "-" + arch.get(machine.lower(), "unknown")


def version_key(v):
    m = re.fullmatch(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-([0-9a-zA-Z-]+(?:\.[0-9a-zA-Z-]+)*))?", v)
    if not m:
        raise ValueError("Versão inválida")
    pre = m[4] or ""
    parts = tuple((0, int(p)) if p.isdigit() else (1, p) for p in pre.split("."))
    return (int(m[1]), int(m[2]), int(m[3]), not pre, parts)


@dataclass(frozen=True)
class Package:
    project: str
    version: str
    name: str
    digest: str
    size: int
    preview: bool

    @property
    def url(self):
        return f"https://github.com/fabegalo/{self.project}/releases/download/v{self.version}/{self.name}"


def packages(project, releases, system):
    if project not in PROJECTS and project != "native-hub":
        raise ValueError("Projeto desconhecido")
    for release in releases:
        tag = release["tag_name"]
        if release.get("draft") or not tag.startswith("v"):
            continue
        v = tag[1:]
        try:
            version_key(v)
        except ValueError:
            continue
        for a in release["assets"]:
            name, digest = a["name"], a.get("digest") or ""
            if name not in (f"{project}-{v}-{system}.zip", f"{project}-{v}-{system}.tar.gz"):
                continue
            pkg = Package(project, v, name, digest[7:], a["size"], release["prerelease"] or "-" in v)
            if (a["state"] == "uploaded" and 0 < pkg.size <= MAX_DOWNLOAD
                    and re.fullmatch(r"sha256:[a-f0-9]{64}", digest)
                    and pkg.url == a["browser_download_url"]):
                yield pkg


def latest(items, previews):
    # Prefer stable builds. Opting in to previews also allows newer pre-releases.
    eligible = [p for p in items if previews or not p.preview]
    return max(eligible, key=lambda p: version_key(p.version), default=None)


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        name = Path(tmp.name)
        tmp.write(json.dumps(value, ensure_ascii=False).encode())
        tmp.flush()
        os.fsync(tmp.fileno())
    try:
        name.replace(path)
    finally:
        name.unlink(missing_ok=True)


class GitHubRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        url = urlsplit(newurl)
        if url.scheme != "https" or url.netloc not in {
            "github.com", "api.github.com", "release-assets.githubusercontent.com",
            "objects.githubusercontent.com", "github-releases.githubusercontent.com"
        }:
            raise ValueError("Redirecionamento inesperado")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def request(url, headers=None):
    context = ssl.create_default_context()
    context.load_verify_locations(cafile=certifi.where())
    opener = build_opener(GitHubRedirects(), HTTPSHandler(context=context))
    return opener.open(Request(url, headers={"User-Agent": "native-hub/" + VERSION,
                                             **(headers or {})}), timeout=90 if url.startswith("https://github.com/") else 20)


def catalog(project, cache, force=False):
    if project not in PROJECTS:
        raise ValueError("Projeto desconhecido")
    path = cache / (project + ".json")
    try:
        saved = json.loads(path.read_bytes())
        entries = list(packages(project, saved["releases"], target()))
        if not force and 0 <= time.time() - saved["time"] < 3600:
            return entries, None
    except (OSError, ValueError, KeyError, TypeError):
        saved, entries = {}, []
    headers = {"Accept": "application/vnd.github+json"}
    if saved.get("etag"):
        headers["If-None-Match"] = saved["etag"]
    url = f"https://api.github.com/repos/fabegalo/{project}/releases?per_page=100"
    try:
        with request(url, headers) as r:
            data = json.loads(r.read(8 * 1024**2))
            entries = list(packages(project, data, target()))
            saved = {"releases": data, "etag": r.headers.get("ETag")}
    except HTTPError as e:
        if e.code != 304 or not saved:
            return (entries if saved else None), f"GitHub HTTP {e.code}"
    except (OSError, ValueError, KeyError, TypeError) as e:
        return (entries if saved else None), str(e)
    saved["time"] = time.time()
    write_json(path, saved)
    return entries, None


def download(pkg, path, progress):
    h = hashlib.sha256()
    count = 0
    with request(pkg.url) as r, path.open("xb") as out:
        while chunk := r.read(512 * 1024):
            count += len(chunk)
            if count > pkg.size:
                raise ValueError("Tamanho excedido")
            h.update(chunk)
            out.write(chunk)
            progress("Baixando", count, pkg.size)
    if count != pkg.size or h.hexdigest() != pkg.digest:
        raise ValueError("Download incompleto ou SHA-256 incorreto")

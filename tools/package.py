"""Package and test the actual archive on its target runner."""
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
import zipfile

root = Path(__file__).resolve().parents[1]
project = "native-hub"
target = sys.argv[1]
version = os.environ["HUB_VERSION"]
system, arch = target.split("-")
osname = {"win32": "windows", "linux": "linux", "darwin": "macos"}[sys.platform]
machine = {"arm64": "arm64", "aarch64": "arm64", "amd64": "x64", "x86_64": "x64"}
assert (osname, machine[platform.machine().lower()]) == (system, arch)
distribution = root / ".local/dist"
payload = distribution / project
entry = {"macos": "Native Hub.app/Contents/MacOS/native-hub",
         "linux": "native-hub", "windows": "native-hub.exe"}[system]
suffix = ".tar.gz" if system == "linux" else ".zip"
stem = f"{project}-{version}-{target}"
artifacts = root / ".local/artifacts"
artifacts.mkdir(parents=True, exist_ok=True)
archive = artifacts / (stem + suffix)


def digest(p):
    if p.is_symlink():
        return "link:" + os.readlink(p)
    with p.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def files(folder):
    result = {}
    for p in folder.rglob("*"):
        if p.is_symlink():
            assert p.resolve(strict=True).is_relative_to(folder.resolve())
        elif not p.is_file():
            continue
        key = p.relative_to(folder).as_posix()
        assert not any(x in p.parts for x in (".git", ".venv", "__pycache__"))
        assert p.suffix.lower() not in {".iso", ".xbe", ".pem.key", ".key", ".pfx", ".xex"}
        if key != "package.json":
            result[key] = digest(p)
    return result


def check_executable(path):
    with path.open("rb") as f:
        head = f.read(64)
        if system == "windows":
            assert head[:2] == b"MZ"
            f.seek(struct.unpack_from("<I", head, 60)[0])
            assert f.read(4) == b"PE\0\0"
            assert int.from_bytes(f.read(2), "little") == {"x64": 0x8664, "arm64": 0xaa64}[arch]
        elif system == "linux":
            assert head[:5] == b"\x7fELF\x02"
            assert int.from_bytes(head[18:20], "little") == {"x64": 62, "arm64": 183}[arch]
        else:
            subprocess.run(["lipo", path, "-verify_arch", "arm64" if arch == "arm64" else "x86_64"], check=True)
            subprocess.run(["codesign", "--verify", path], check=True)


def smoke(folder):
    check_executable(folder / entry)
    data = json.loads((folder / "package.json").read_bytes())
    assert data["target"] == target and data["version"] == version
    assert data["files"] == files(folder)
    assert all(name in data["files"] for name in (
        "LICENSE", "THIRD_PARTY.txt", "licenses/Python.txt", "licenses/psutil.txt",
        "licenses/certifi.txt", "licenses/LGPL-3.0-only.txt", "licenses/PyInstaller.txt"))
    env = os.environ.copy()
    for key in list(env):
        if key.startswith(("PYTHON", "QT_", "QML", "VIRTUAL_ENV", "LD_LIBRARY", "DYLD_")):
            del env[key]
    env["PATH"] = os.environ["SystemRoot"] + r"\System32" if os.name == "nt" else "/usr/bin:/bin"
    if system == "linux" and not env.get("DISPLAY"):
        env["QT_QPA_PLATFORM"] = "offscreen"
    if system == "linux":
        plugin = next(folder.rglob("libqxcb.so"))
        deps = subprocess.check_output(["ldd", plugin], text=True,
                                       env={**env, "LD_LIBRARY_PATH": str(folder / "_internal")})
        assert "not found" not in deps, deps
    subprocess.run([folder / entry, "--self-test", version], env=env, cwd=folder.parent,
                   check=True, timeout=55)


with tempfile.TemporaryDirectory() as tmp:
    base = Path(tmp).resolve()
    stage = base / stem
    if system == "macos":
        stage.mkdir()
        for name in ("README.md", "README.pt-BR.md", "licenses", "THIRD_PARTY.txt", "LICENSE"):
            path = payload / name
            (shutil.copytree if path.is_dir() else shutil.copy2)(path, stage / name)
        shutil.copytree(distribution / "native-hub.app", stage / "Native Hub.app", symlinks=True)
    else:
        shutil.copytree(payload, stage, symlinks=True)
    contents = files(stage)
    (stage / "package.json").write_text(json.dumps(dict(
        project=project, version=version, target=target, entry=entry,
        commit=os.environ["GITHUB_SHA"], run=os.environ["GITHUB_RUN_ID"], files=contents),
        sort_keys=True), encoding="utf-8")
    clean = base / "Clean installation"
    clean.mkdir()
    if system == "macos":
        subprocess.run(["ditto", "-c", "-k", "--keepParent", "--norsrc", stage, archive], check=True)
        subprocess.run(["ditto", "-x", "-k", archive, clean], check=True)
    elif system == "windows":
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
            for file in stage.rglob("*"):
                if file.is_file():
                    z.write(file, file.relative_to(base))
        with zipfile.ZipFile(archive) as z:
            z.extractall(clean)
    else:
        with tarfile.open(archive, "w:gz") as tar:
            tar.add(stage, arcname=stem)
        with tarfile.open(archive, "r:gz") as tar:
            tar.extractall(clean, filter="data")
    smoke(clean / stem)
    # Exercise the same extractor and manifest check the previous Hub will use.
    if "-" not in version:
        sys.path.insert(0, str(root))
        from hub import archive as hub_archive, self_update
        unpacked = base / "Update"
        hub_archive.extract(archive, unpacked, lambda *_: None)
        self_update.validate(unpacked / stem, version, target)

(artifacts / (archive.name + ".sha256")).write_text(digest(archive) + "  " + archive.name + "\n")
print(f"{archive.name}: clean startup passed, {len(contents)} package files")

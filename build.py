"""Build a relocatable desktop folder. Never publish from a local build."""
from pathlib import Path
import platform
import os
import importlib.metadata
import re
import shutil
import subprocess
import sys

root = Path(__file__).resolve().parent
out = root / ".local"
out.mkdir(exist_ok=True)
version = os.environ.get("HUB_VERSION", "0.1.1-dev")
if not re.fullmatch(r"\d+\.\d+\.\d+(-[0-9a-z.-]+)?", version):
    raise ValueError("Invalid version")
(out / "VERSION").write_text(version)
args = [
    sys.executable, "-m", "PyInstaller", "--noconfirm", "--onedir", "--windowed",
    "--name", "native-hub", "--distpath", str(out / "dist"),
    "--workpath", str(out / "build"), "--specpath", str(out),
    "--add-data", str(root / "assets") + ":assets",
    "--add-data", str(out / "VERSION") + ":.",
    "--collect-data", "certifi",
    "--hidden-import", "PySide6.QtSvg",
]
if sys.platform == "win32":
    args += ["--icon", str(root / "assets/hub.ico")]
desktop_libs = {}
if sys.platform == "linux" and os.environ.get("GITHUB_ACTIONS"):
    # A minimal graphical desktop may lack XCB's optional Qt dependencies.
    for pkg in ("libxcb-cursor0", "libxcb-icccm4", "libxcb-keysyms1", "libxcb-shape0",
                "libxcb-randr0", "libxcb-render-util0", "libxcb-image0", "libxcb-shm0",
                "libxcb-sync1", "libxcb-xfixes0", "libxcb-xkb1", "libxcb-util1", "libxkbcommon-x11-0"):
        paths = subprocess.check_output(["dpkg-query", "-L", pkg], text=True).splitlines()
        library = next(p for p in paths if re.search(r"/lib[^/]+\.so\.\d+$", p))
        args += ["--add-binary", library + ":."]
        desktop_libs[pkg] = Path(library).name
if sys.platform == "darwin":
    args += ["--osx-bundle-identifier", "io.github.fabegalo.native-hub", "--target-arch", platform.machine()]
subprocess.run([*args, str(root / "main.py")], cwd=root, check=True)
dest = out / "dist/native-hub"
for name in ("LICENSE", "THIRD_PARTY.txt", "README.md", "README.pt-BR.md"):
    shutil.copy2(root / name, dest / name)
shutil.copytree(root / "licenses", dest / "licenses", dirs_exist_ok=True)
for pkg, name in desktop_libs.items():
    assert (dest / "_internal" / name).is_file(), name
    shutil.copy2(Path("/usr/share/doc") / pkg / "copyright", dest / "licenses" / (pkg + ".txt"))
license_path = Path(sys.base_prefix) / "LICENSE.txt"
if not license_path.exists():
    license_path = Path(os.__file__).with_name("LICENSE.txt")
shutil.copy2(license_path, dest / "licenses/Python.txt")
certs = importlib.metadata.distribution("certifi")
license_file = next(f for f in certs.files if f.name == "LICENSE")
shutil.copy2(certs.locate_file(license_file), dest / "licenses/certifi.txt")
print(platform.system(), platform.machine(), dest)

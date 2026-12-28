"""Build a relocatable desktop folder. Never publish from a local build."""
from pathlib import Path
import platform
import shutil
import subprocess
import sys

root = Path(__file__).resolve().parent
out = root / ".local"
args = [
    sys.executable, "-m", "PyInstaller", "--noconfirm", "--onedir", "--windowed",
    "--name", "native-hub", "--distpath", str(out / "dist"),
    "--workpath", str(out / "build"), "--specpath", str(out),
    "--add-data", str(root / "assets") + ":assets",
    "--hidden-import", "PySide6.QtSvg",
]
if sys.platform == "win32":
    args += ["--icon", str(root / "assets/hub.ico")]
if sys.platform == "darwin":
    args += ["--osx-bundle-identifier", "io.github.fabegalo.native-hub"]
subprocess.run([*args, str(root / "main.py")], cwd=root, check=True)
dest = out / "dist/native-hub"
for name in ("LICENSE", "THIRD_PARTY.txt", "README.md"):
    shutil.copy2(root / name, dest / name)
shutil.copytree(root / "licenses", dest / "licenses", dirs_exist_ok=True)
license_path = Path(sys.base_prefix) / "LICENSE.txt"
if license_path.exists():
    shutil.copy2(license_path, dest / "licenses/Python.txt")
print(platform.system(), platform.machine(), dest)

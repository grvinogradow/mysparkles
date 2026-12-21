import hashlib
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"
DIST = ROOT / "dist"
APP = "mySparkles"


def version_resource(version: str) -> Path:
    numbers = (*map(int, version.split(".")), 0)
    path = BUILD / "version.txt"
    path.write_text(f"""VSVersionInfo(
    ffi=FixedFileInfo(filevers={numbers}, prodvers={numbers}, fileType=1),
    kids=[
        StringFileInfo([StringTable('040904b0', [
            StringStruct('CompanyName', 'grvinogradow'),
            StringStruct('FileDescription', 'mySparkles Windows tray launcher'),
            StringStruct('FileVersion', '{version}'),
            StringStruct('OriginalFilename', 'mySparkles.exe'),
            StringStruct('ProductName', 'mySparkles'),
            StringStruct('ProductVersion', '{version}')
        ])]),
        VarFileInfo([VarStruct('Translation', [1033, 1200])])
    ]
)""", encoding="utf-8")
    return path


def build():
    if sys.platform != "win32" or platform.machine().lower() not in ("amd64", "x86_64") or sys.maxsize < 2**32:
        raise SystemExit("Use 64-bit Python on Windows x64.")

    version = (ROOT / "VERSION").read_text(encoding="ascii").strip()
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise SystemExit("VERSION must contain MAJOR.MINOR.PATCH")
    BUILD.mkdir(exist_ok=True)
    DIST.mkdir(exist_ok=True)
    staging = BUILD / "bundle"
    subprocess.run([
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
        "--onedir", "--windowed", "--noupx", "--name", APP,
        "--contents-directory", "data",
        "--log-level", "WARN", "--specpath", str(BUILD), "--distpath", str(staging),
        "--version-file", str(version_resource(version)),
        "--icon", str(ROOT / "assets/icon.png"),
        "--add-data", f"{ROOT / 'assets/icon.png'}:assets",
        "--add-data", f"{ROOT / 'settings/defaults'}:settings/defaults",
        "--add-data", f"{ROOT / 'VERSION'}:.",
        "--hidden-import", "pystray._win32",
        str(ROOT / "main.py"),
    ], cwd=ROOT, check=True)

    package = staging / APP
    for name in ("README.md", "LICENSE"):
        shutil.copyfile(ROOT / name, package / name)
    (package / "assets").mkdir(exist_ok=True)
    shutil.copyfile(ROOT / "assets/icon.svg", package / "assets/icon.svg")

    with tempfile.TemporaryDirectory() as workdir:
        subprocess.run([package / f"{APP}.exe", "--self-test"], cwd=workdir, check=True, timeout=30)

    archive = DIST / f"{APP}-v{version}-windows-x64.zip"
    shutil.make_archive(str(archive.with_suffix("")), "zip", staging, APP)
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    archive.with_suffix(".zip.sha256").write_text(f"{digest}  {archive.name}\n", encoding="ascii")
    print(f"Built {archive.name} ({digest})")
    if os.getenv("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
            print(f"tag=v{version}", file=output)
            print(f"archive={archive.name}", file=output)


if __name__ == "__main__":
    build()

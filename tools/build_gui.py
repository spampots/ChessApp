"""
Packages the desktop game as a single program that runs without Python.

    pip install -e ".[package]"
    python tools/build_gui.py

Build the C++ engine first. The result is dist/Chess.exe on Windows, or
dist/Chess elsewhere; it only runs on the kind of system it was built on.
"""
import os
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
ENGINE = ROOT / "cpp" / "build" / ("chess-engine.exe" if os.name == "nt" else "chess-engine")
# Large modules that would be packaged although the game doesn't use them. On
# Windows it asks for files without the help of Tk.
UNUSED = ["numpy"] + (["tkinter"] if os.name == "nt" else [])


def main():
    if not ENGINE.exists():
        sys.exit(f"{ENGINE} is missing. Build it with:\n  cmake -S cpp -B cpp/build\n  cmake --build cpp/build")
    # Files keep the same relative paths inside the package, so
    # gui.main.resourcePath() finds them the same way in both places.
    subprocess.run([
        sys.executable, "-m", "PyInstaller", str(ROOT / "gui" / "main.py"),
        "--name", "Chess", "--onefile", "--windowed", "--noconfirm",
        "--paths", str(ROOT),
        *(f"--exclude-module={module}" for module in UNUSED),
        "--add-data", f"{ROOT / 'gui' / 'images'}{os.pathsep}gui/images",
        "--add-binary", f"{ENGINE}{os.pathsep}cpp/build",
        "--distpath", str(ROOT / "dist"),
        "--workpath", str(ROOT / "build" / "gui"),
        "--specpath", str(ROOT / "build" / "gui"),
    ], check=True)


if __name__ == "__main__":
    main()

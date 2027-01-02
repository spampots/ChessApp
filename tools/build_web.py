"""
Compiles the C++ engine for browsers and completes the website in web/.

    python tools/build_web.py

Needs CMake and Emscripten (https://emscripten.org), with emcc on the PATH or the
whole compiler in the folder "emscripten" in your home folder. Afterwards, web/ has
everything that the host needs. To try it here, use tools/serve_web.py.
"""
import pathlib
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
BUILD = ROOT / "build" / "web"


def findEmcmake():
    """The program that runs CMake with Emscripten's settings, or None."""
    home = pathlib.Path.home() / "emscripten" / "emscripten"
    return shutil.which("emcmake") or shutil.which("emcmake", path=str(home))


def main():
    emcmake = findEmcmake()
    if not emcmake:
        sys.exit("Emscripten is missing. See https://emscripten.org/docs/getting_started/downloads.html")
    subprocess.run([emcmake, "cmake", "-S", str(ROOT / "cpp"), "-B", str(BUILD), "-DCMAKE_BUILD_TYPE=Release"], check=True)
    subprocess.run(["cmake", "--build", str(BUILD), "--parallel"], check=True)

    # The site uses the same pieces as the desktop game.
    (WEB / "pieces").mkdir(exist_ok=True)
    for image in (ROOT / "gui" / "images").glob("*.svg"):
        shutil.copy(image, WEB / "pieces")


if __name__ == "__main__":
    main()

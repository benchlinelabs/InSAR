"""Genera versión ejecutable portable (.ZIP) de Benchline InSAR & Risk vía PyInstaller."""

from __future__ import annotations

import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist"
BUILD = ROOT / "build"
APP_DIR = DIST / "InSAR"

from insar_risk import __version__


def main() -> int:
    if APP_DIR.exists():
        shutil.rmtree(APP_DIR)
    if BUILD.exists():
        shutil.rmtree(BUILD)

    sep = ";" if sys.platform == "win32" else ":"
    icon = ROOT / "insar_risk" / "static" / "assets" / "insar_app.ico"
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean", "--onedir", "--windowed",
        "--name", "InSAR",
        "--add-data", f"{ROOT / 'insar_risk' / 'static'}{sep}insar_risk/static",
        "--hidden-import", "uvicorn.logging",
        "--hidden-import", "uvicorn.loops.auto",
        "--hidden-import", "uvicorn.protocols.http.auto",
        "--hidden-import", "uvicorn.lifespan.on",
        "--hidden-import", "multipart",
    ]
    if sys.platform == "win32" and icon.exists():
        cmd += ["--icon", str(icon)]
    cmd.append(str(ROOT / "run_insar.py"))

    subprocess.check_call(cmd, cwd=str(ROOT))

    zip_path = DIST / f"InSAR-{__version__}-Windows-Portable.zip"
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for f in sorted(APP_DIR.rglob("*")):
            if f.is_file():
                zf.write(f, f.relative_to(DIST))
    print("Portable ZIP created:", zip_path, f"({zip_path.stat().st_size / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

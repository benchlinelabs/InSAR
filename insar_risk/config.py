"""Configuración de rutas y parámetros runtime para Benchline InSAR & Risk."""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "Benchline InSAR & Risk"
DEFAULT_PORT = 8780


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def package_root() -> Path:
    if is_frozen() and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / "insar_risk"
    return Path(__file__).resolve().parent


def static_dir() -> Path:
    return package_root() / "static"


def data_dir() -> Path:
    override = os.environ.get("INSAR_DATA_DIR", "").strip()
    if override:
        p = Path(override)
        p.mkdir(parents=True, exist_ok=True)
        return p
    if is_frozen():
        base = Path(sys.executable).resolve().parent / "data"
        try:
            base.mkdir(parents=True, exist_ok=True)
            probe = base / ".write_probe"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink(missing_ok=True)
            return base
        except OSError:
            pass
    local_app = os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_DATA_HOME")
    if local_app:
        p = Path(local_app) / "Benchline" / "InSAR"
    else:
        p = Path.home() / ".benchline" / "insar"
    p.mkdir(parents=True, exist_ok=True)
    return p


def db_path() -> Path:
    return data_dir() / "insar_risk.db"

"""Base de datos SQLite y presets Sentinel-1 InSAR + SGC/SIMMA Colombia para Benchline InSAR & Risk."""

from __future__ import annotations

import json
import math
import sqlite3
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from insar_risk.config import db_path as default_db_path
from insar_risk.engine.susceptibility import DEFAULT_AHP_MATRIX


def _gen_ps_stack(
    center_lat: float,
    center_lon: float,
    sectors_spec: list[dict[str, Any]],
    dates: list[str],
) -> list[dict[str, Any]]:
    """Genera dispersores Sentinel-1 PS/DS sintéticos físicamente consistentes con órbitas ASC+DESC,
    velocidad lineal, aceleración y estacionalidad hidroclimática (6 meses)."""
    t_yrs = [i * (30.0 / 365.25) for i in range(len(dates))]
    pts = []
    idx = 1
    for sec in sectors_spec:
        sname = sec["sector"]
        lat0, lon0 = sec["lat"], sec["lon"]
        v_up_true = sec["v_up"]
        v_ew_true = sec["v_ew"]
        acc_true = sec.get("acc", 0.0)
        amp_true = sec.get("seas", 2.5)
        n_pts = sec.get("n_pts", 9)
        ta, aa = math.radians(38.0), math.radians(-12.0)
        td, ad = math.radians(39.0), math.radians(-168.0)

        for k in range(n_pts):
            ang = (2.0 * math.pi * k) / max(n_pts, 1)
            rad = 0.0012 + 0.0022 * ((k % 3) / 2.0)
            plat = lat0 + rad * math.sin(ang)
            plon = lon0 + rad * math.cos(ang)
            # Variación espacial realista dentro del sector
            fac = 0.78 + 0.36 * math.cos(ang * 0.5 + k * 0.4)
            vu = v_up_true * fac
            ve = v_ew_true * fac
            v_asc = vu * math.cos(ta) - ve * math.sin(ta) * math.cos(aa)
            v_desc = vu * math.cos(td) - ve * math.sin(td) * math.cos(ad)
            coh = min(0.97, max(0.58, 0.88 - 0.08 * (k % 4) * 0.35 + (0.04 if abs(v_asc) < 8 else -0.03)))
            d_los = [
                round(
                    v_asc * t + 0.5 * (acc_true * fac) * (t ** 2) + amp_true * math.sin(2.0 * math.pi * t + k * 0.2)
                    + 0.7 * math.sin(3.7 * i + k),
                    2,
                )
                for i, t in enumerate(t_yrs)
            ]
            pts.append({
                "id": f"PS-{idx:03d}",
                "sector": sname,
                "lat": round(plat, 5),
                "lon": round(plon, 5),
                "track": "ASC+DESC",
                "coherence": round(coh, 3),
                "inc_asc_deg": 38.0, "heading_asc_deg": -12.0,
                "inc_desc_deg": 39.0, "heading_desc_deg": -168.0,
                "v_los_desc_mm_yr": round(v_desc, 2),
                "d_los_mm": d_los,
            })
            idx += 1
    _ = center_lat, center_lon
    return pts


def _default_report_config(code: str, location: str, client: str) -> dict[str, Any]:
    return {
        "company_name": "Benchline Teledeteccion",
        "client_name": client,
        "project_code": code,
        "location": location,
        "revision": "Rev. 0",
        "template_style": "informe_insar_riesgo_sgc",
        "engineer_name": "Ing. Geomatica / Geotecnista",
        "reviewer_name": "Dir. Amenazas y Riesgo MP 25202",
        "approver_name": "Gerencia de Proyectos",
        "notes": "Procesamiento interferometrico Sentinel-1 (C-band, lambda=5.55 cm) integrado con metodologia SGC / Decreto 1077 y validacion ROC-AUC sobre inventario SIMMA.",
        "logo_company_b64": "",
        "logo_client_b64": "",
        "sig_operator_b64": "",
        "sig_reviewer_b64": "",
        "sig_approver_b64": "",
    }


def build_presets() -> dict[str, dict[str, Any]]:
    dates = [
        "2024-01-15", "2024-02-14", "2024-03-15", "2024-04-14", "2024-05-14", "2024-06-13",
        "2024-07-13", "2024-08-12", "2024-09-11", "2024-10-11", "2024-11-10", "2024-12-10",
        "2025-01-09", "2025-02-08", "2025-03-10", "2025-04-09", "2025-05-09", "2025-06-08",
        "2025-07-08", "2025-08-07", "2025-09-06", "2025-10-06", "2025-11-05", "2025-12-05",
    ]
    bog_sectors_spec = [
        {"sector": "Altos de la Estancia (C. Bolívar)", "lat": 4.5880, "lon": -74.1650, "v_up": -24.0, "v_ew": 18.5, "acc": -3.2, "seas": 3.5, "n_pts": 10},
        {"sector": "Ladera Sierra Morena", "lat": 4.5815, "lon": -74.1575, "v_up": -15.5, "v_ew": 12.0, "acc": -1.5, "seas": 2.4, "n_pts": 9},
        {"sector": "Subsidencia Tintal / Kennedy", "lat": 4.5945, "lon": -74.1560, "v_up": -19.5, "v_ew": 1.2, "acc": -0.4, "seas": 4.2, "n_pts": 9},
        {"sector": "Terraza Estable Bosa Sur", "lat": 4.5920, "lon": -74.1725, "v_up": -2.1, "v_ew": 0.6, "acc": 0.0, "seas": 1.1, "n_pts": 8},
    ]
    med_sectors_spec = [
        {"sector": "Ladera Villatina / Comuna 8", "lat": 6.2385, "lon": -75.5390, "v_up": -18.0, "v_ew": 21.0, "acc": -2.6, "seas": 3.8, "n_pts": 10},
        {"sector": "Corredor Las Palmas K6", "lat": 6.2245, "lon": -75.5450, "v_up": -12.5, "v_ew": 14.0, "acc": -1.1, "seas": 2.6, "n_pts": 9},
        {"sector": "Fondo de Valle Estable", "lat": 6.2330, "lon": -75.5570, "v_up": -1.8, "v_ew": 0.5, "acc": 0.0, "seas": 0.9, "n_pts": 9},
    ]

    return {
        "bogota_cerros_insar_sgc": {
            "key": "bogota_cerros_insar_sgc",
            "name": "Ciudad Bolívar y Borde Sur Bogotá — Sentinel-1 InSAR & Riesgo SGC",
            "client": "IDIGER / Secretaría de Planeación",
            "location": "Bogotá D.C. — Localidad Ciudad Bolívar",
            "crs": "EPSG:4326",
            "center_lat": 4.5885, "center_lon": -74.1625,
            "min_coherence": 0.65,
            "hotspot_threshold_mm_yr": 12.0,
            "pga_g": 0.20,
            "rain_trigger_mm": 185.0,
            "dates": dates,
            "ahp_matrix": DEFAULT_AHP_MATRIX,
            "scatterers": _gen_ps_stack(4.5885, -74.1625, bog_sectors_spec, dates),
            "simma_events": [
                {"id": "SIMMA-1042", "date": "2023-11-14", "type": "Deslizamiento rotacional", "lat": 4.5882, "lon": -74.1653},
                {"id": "SIMMA-1088", "date": "2024-05-03", "type": "Reptación activa", "lat": 4.5874, "lon": -74.1642},
                {"id": "SIMMA-1115", "date": "2024-10-21", "type": "Deslizamiento traslacional", "lat": 4.5818, "lon": -74.1578},
                {"id": "SIMMA-1149", "date": "2025-04-18", "type": "Agrietamiento corona", "lat": 4.5891, "lon": -74.1648},
                {"id": "SIMMA-1192", "date": "2025-11-02", "type": "Subsidencia diferencial", "lat": 4.5941, "lon": -74.1563},
            ],
            "sectors": [
                {"sector": "Altos de la Estancia (C. Bolívar)", "exposure": "Vivienda densa y red de acueducto", "area_ha": 18.5, "vulnerability": 0.82},
                {"sector": "Ladera Sierra Morena", "exposure": "Vía colectora y equipamiento urbano", "area_ha": 12.0, "vulnerability": 0.68},
                {"sector": "Subsidencia Tintal / Kennedy", "exposure": "Edificaciones bajas sobre arcilla blanda", "area_ha": 24.0, "vulnerability": 0.55},
                {"sector": "Terraza Estable Bosa Sur", "exposure": "Zona residencial consolidada", "area_ha": 15.0, "vulnerability": 0.35},
            ],
            "report_config": _default_report_config("INSAR-2026-BOG", "Bogotá D.C. — Ciudad Bolívar", "IDIGER / Secretaría de Planeación"),
        },
        "medellin_valle_aburra_laderas": {
            "key": "medellin_valle_aburra_laderas",
            "name": "Ladera Oriental Valle de Aburrá — Sentinel-1 SBAS & Decreto 1077",
            "client": "DAGRD / Área Metropolitana",
            "location": "Medellín, Antioquia — Comuna 8 / Las Palmas",
            "crs": "EPSG:4326",
            "center_lat": 6.2320, "center_lon": -75.5465,
            "min_coherence": 0.65,
            "hotspot_threshold_mm_yr": 12.0,
            "pga_g": 0.15,
            "rain_trigger_mm": 225.0,
            "dates": dates,
            "ahp_matrix": DEFAULT_AHP_MATRIX,
            "scatterers": _gen_ps_stack(6.2320, -75.5465, med_sectors_spec, dates),
            "simma_events": [
                {"id": "SIMMA-2011", "date": "2024-04-28", "type": "Deslizamiento en saprolito", "lat": 6.2388, "lon": -75.5394},
                {"id": "SIMMA-2045", "date": "2024-11-12", "type": "Flujo de detritos", "lat": 6.2379, "lon": -75.5385},
                {"id": "SIMMA-2090", "date": "2025-05-19", "type": "Deslizamiento vial", "lat": 6.2248, "lon": -75.5453},
            ],
            "sectors": [
                {"sector": "Ladera Villatina / Comuna 8", "exposure": "Asentamiento en ladera alta", "area_ha": 14.2, "vulnerability": 0.85},
                {"sector": "Corredor Las Palmas K6", "exposure": "Vía arterial aeropuerto JMC", "area_ha": 9.8, "vulnerability": 0.62},
                {"sector": "Fondo de Valle Estable", "exposure": "Infraestructura urbana consolidada", "area_ha": 21.0, "vulnerability": 0.30},
            ],
            "report_config": _default_report_config("INSAR-2026-MED", "Medellín — Ladera Oriental", "DAGRD / Área Metropolitana"),
        },
    }


class InSARDB:
    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path) if path else default_db_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()
        if not self.list_areas():
            for preset in build_presets().values():
                self.create_area(preset)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS areas (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    client TEXT DEFAULT '',
                    location TEXT DEFAULT '',
                    payload TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)
            conn.commit()

    def list_areas(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT id, name, client, location, updated_at FROM areas ORDER BY updated_at DESC").fetchall()
            return [dict(r) for r in rows]

    def get_area(self, area_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT payload, updated_at FROM areas WHERE id = ?", (area_id,)).fetchone()
            if not row:
                return None
            d = json.loads(row["payload"])
            d["id"] = area_id
            d["updated_at"] = row["updated_at"]
            return d

    def create_area(self, payload: dict[str, Any]) -> dict[str, Any]:
        aid = payload.get("id") or f"insar_{uuid.uuid4().hex[:8]}"
        now = datetime.now().isoformat(timespec="seconds")
        clean = dict(payload)
        clean["id"] = aid
        clean.setdefault("name", "Nueva Área de Estudio InSAR")
        clean.setdefault("client", "")
        clean.setdefault("location", "")
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO areas (id, name, client, location, payload, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                (aid, clean["name"], clean["client"], clean["location"], json.dumps(clean, ensure_ascii=False), now),
            )
            conn.commit()
        clean["updated_at"] = now
        return clean

    def update_area(self, area_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        payload = dict(payload)
        payload["id"] = area_id
        return self.create_area(payload)

    def delete_area(self, area_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM areas WHERE id = ?", (area_id,))
            conn.commit()
            return cur.rowcount > 0

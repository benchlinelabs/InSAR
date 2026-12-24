"""Servidor API REST (FastAPI) para Benchline InSAR & Risk:
CRUD de áreas de estudio Sentinel-1, presets Colombia, importación CSV de dispersores PS/DS,
verificación QA normativa (/api/benchmarks/verify) y exportación PDF / Excel / GeoJSON / KML."""

from __future__ import annotations

import csv
import io
import math
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from insar_risk import __version__
from insar_risk.config import static_dir
from insar_risk.db.database import InSARDB, build_presets
from insar_risk.engine.insar import decompose_asc_desc_2d, fit_ps_timeseries, solve_insar_stack
from insar_risk.engine.susceptibility import DEFAULT_AHP_MATRIX, compute_ahp_weights, compute_roc_auc, solve_susceptibility_risk
from insar_risk.exports.reports import build_insar_geojson, build_insar_kml, build_insar_pdf, build_insar_xlsx


def _run_all(area: dict[str, Any]) -> dict[str, Any]:
    insar_r = solve_insar_stack(
        scatterers=area.get("scatterers") or [],
        dates=area.get("dates") or [],
        min_coherence=float(area.get("min_coherence", 0.65)),
        hotspot_threshold_mm_yr=float(area.get("hotspot_threshold_mm_yr", 12.0)),
    )
    susc_r = solve_susceptibility_risk(
        insar_res=insar_r,
        simma_events=area.get("simma_events") or [],
        sectors=area.get("sectors") or [],
        ahp_matrix=area.get("ahp_matrix"),
        pga_g=float(area.get("pga_g", 0.20)),
        rain_trigger_mm=float(area.get("rain_trigger_mm", 180.0)),
    )
    return {"insar": insar_r, "susceptibility": susc_r}


def create_app(db_file: Path | None = None) -> FastAPI:
    app = FastAPI(title="Benchline InSAR & Risk", version=__version__)
    db = InSARDB(db_file)
    sdir = static_dir()
    app.mount("/static", StaticFiles(directory=str(sdir)), name="static")

    @app.get("/")
    def root() -> FileResponse:
        return FileResponse(str(sdir / "index.html"))

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {"status": "ok", "app": "Benchline InSAR & Risk", "version": __version__}

    @app.get("/api/presets")
    def list_presets() -> dict[str, Any]:
        ps = build_presets()
        return {"presets": [{"key": k, "name": v["name"], "location": v["location"]} for k, v in ps.items()]}

    @app.post("/api/presets/{preset_key}")
    def load_preset(preset_key: str) -> dict[str, Any]:
        ps = build_presets()
        if preset_key not in ps:
            raise HTTPException(404, "Preset no encontrado")
        area = db.create_area(ps[preset_key])
        return {"area": area, "analysis": _run_all(area)}

    @app.get("/api/areas")
    def list_areas() -> dict[str, Any]:
        return {"areas": db.list_areas()}

    @app.get("/api/areas/{area_id}")
    def get_area(area_id: str) -> dict[str, Any]:
        area = db.get_area(area_id)
        if not area:
            raise HTTPException(404, "Área no encontrada")
        return {"area": area, "analysis": _run_all(area)}

    @app.post("/api/areas/{area_id}/analyze")
    def analyze_area(area_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        area = db.update_area(area_id, payload)
        return {"area": area, "analysis": _run_all(area)}

    @app.post("/api/areas/{area_id}/import-ps-csv")
    async def import_ps_csv(area_id: str, file: UploadFile = File(...)) -> dict[str, Any]:
        """Importa dispersores PS/DS CSV (id, sector, lat, lon, coherence, v_los_mm_yr, v_los_desc_mm_yr)."""
        area = db.get_area(area_id)
        if not area:
            raise HTTPException(404, "Área no encontrada")
        text = (await file.read()).decode("utf-8-sig", errors="replace")
        reader = csv.DictReader(io.StringIO(text))
        dates = area.get("dates") or ["2024-01-01", "2024-07-01", "2025-01-01", "2025-07-01", "2026-01-01"]
        t_yrs = [i * (2.0 / max(len(dates) - 1, 1)) for i in range(len(dates))]
        added = []
        for idx, row in enumerate(reader, 1):
            norm = {k.strip().lower(): v.strip() for k, v in row.items() if k}
            if "lat" in norm and "lon" in norm:
                v_los = float(norm.get("v_los_mm_yr") or norm.get("vel") or 0.0)
                v_desc = norm.get("v_los_desc_mm_yr")
                added.append({
                    "id": norm.get("id") or f"CSV-{idx:03d}",
                    "sector": norm.get("sector") or "Importado CSV",
                    "lat": float(norm["lat"]),
                    "lon": float(norm["lon"]),
                    "coherence": float(norm.get("coherence") or 0.85),
                    "v_los_desc_mm_yr": float(v_desc) if v_desc else None,
                    "d_los_mm": [round(v_los * t, 2) for t in t_yrs],
                })
        if not added:
            raise HTTPException(400, "CSV sin columnas lat, lon válidas.")
        area.setdefault("scatterers", []).extend(added)
        saved = db.update_area(area_id, area)
        return {"imported_points": len(added), "area": saved, "analysis": _run_all(saved)}

    @app.get("/api/areas/{area_id}/export/pdf")
    def export_pdf(area_id: str, template: str | None = Query(default=None), inline: int = Query(default=0)) -> Response:
        area = db.get_area(area_id)
        if not area:
            raise HTTPException(404, "Área no encontrada")
        pdf_bytes = build_insar_pdf(area, _run_all(area), template=template)
        disp = "inline" if inline else "attachment"
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'{disp}; filename="Benchline_InSAR_{area_id}.pdf"'},
        )

    @app.get("/api/areas/{area_id}/export/xlsx")
    def export_xlsx(area_id: str) -> Response:
        area = db.get_area(area_id)
        if not area:
            raise HTTPException(404, "Área no encontrada")
        return Response(
            content=build_insar_xlsx(area, _run_all(area)),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="Benchline_InSAR_{area_id}.xlsx"'},
        )

    @app.get("/api/areas/{area_id}/export/geojson")
    def export_geojson(area_id: str) -> Response:
        area = db.get_area(area_id)
        if not area:
            raise HTTPException(404, "Área no encontrada")
        return Response(
            content=build_insar_geojson(area, _run_all(area)).encode("utf-8"),
            media_type="application/geo+json",
            headers={"Content-Disposition": f'attachment; filename="Benchline_InSAR_{area_id}.geojson"'},
        )

    @app.get("/api/areas/{area_id}/export/kml")
    def export_kml(area_id: str) -> Response:
        area = db.get_area(area_id)
        if not area:
            raise HTTPException(404, "Área no encontrada")
        return Response(
            content=build_insar_kml(area, _run_all(area)).encode("utf-8"),
            media_type="application/vnd.google-earth.kml+xml",
            headers={"Content-Disposition": f'attachment; filename="Benchline_InSAR_{area_id}.kml"'},
        )

    @app.get("/api/benchmarks/verify")
    def verify_benchmarks() -> dict[str, Any]:
        """4 casos analíticos de verificación (Descomposición 2D ASC/DESC, Serie Temporal Estacional, AHP Saaty CR, ROC-AUC)."""
        # 1. Descomposición 2D exacta: v_Up = -20.0, v_EW = -15.0 -> forward ASC & DESC -> invert -> recupera exactamente -20.0 y -15.0
        ta, aa = math.radians(38.0), math.radians(-12.0)
        td, ad = math.radians(39.0), math.radians(-168.0)
        va = -20.0 * math.cos(ta) - (-15.0) * math.sin(ta) * math.cos(aa)
        vd = -20.0 * math.cos(td) - (-15.0) * math.sin(td) * math.cos(ad)
        dec = decompose_asc_desc_2d(va, vd, 38.0, -12.0, 39.0, -168.0)
        b1_ok = abs(dec["v_up_mm_yr"] + 20.0) < 0.05 and abs(dec["v_ew_mm_yr"] + 15.0) < 0.05

        # 2. Ajuste cinemático d_LOS(t) = -18*t + 4*sin(2*pi*t) sobre 2 años exactos (25 épocas mensuales)
        d_ts = [f"{2024 + (i // 12):04d}-{(i % 12) + 1:02d}-01" for i in range(25)]
        y_ts = [-18.0 * (i / 12.0) + 4.0 * math.sin(2.0 * math.pi * (i / 12.0)) for i in range(25)]
        fit = fit_ps_timeseries(d_ts, y_ts)
        b2_ok = abs(fit["v_los_mm_yr"] + 18.0) < 0.35 and abs(fit["seasonal_amp_mm"] - 4.0) < 0.25 and fit["r2"] > 0.99

        # 3. AHP Saaty: matriz estándar 5x5 -> CR < 0.10 y suma de pesos = 1.000
        ahp = compute_ahp_weights(DEFAULT_AHP_MATRIX)
        w_sum = sum(w["weight"] for w in ahp["weights"])
        b3_ok = ahp["consistent"] is True and ahp["cr"] < 0.05 and abs(w_sum - 1.0) < 0.002

        # 4. ROC-AUC exacto: separación perfecta -> AUC = 1.000
        roc = compute_roc_auc([1, 1, 1, 0, 0, 0], [0.92, 0.85, 0.78, 0.42, 0.25, 0.11])
        b4_ok = abs(roc["auc"] - 1.0) < 1e-4

        benchmarks = [
            {"id": "SAR-2D-DECOMP", "case": "Descomposicion 2D Sentinel-1 ASC+DESC (v_Up=-20, v_EW=-15 mm/a)", "ref": "v_Up=-20.0 · v_EW=-15.0 mm/a", "calc": f"v_Up={dec['v_up_mm_yr']:.2f} · v_EW={dec['v_ew_mm_yr']:.2f} mm/a", "pass": b1_ok},
            {"id": "SBAS-TS-FIT", "case": "Ajuste serie temporal lineal + estacional (-18 mm/a, A=4 mm)", "ref": "v=-18.0 mm/a · A=4.0 mm · R2>0.99", "calc": f"v={fit['v_los_mm_yr']:.2f} mm/a · A={fit['seasonal_amp_mm']:.2f} mm · R2={fit['r2']:.3f}", "pass": b2_ok},
            {"id": "SGC-AHP-SAATY", "case": "Ponderacion AHP Saaty 5x5 (Autovector principal y CR < 0.10)", "ref": "CR < 0.10 · Suma pesos = 1.000", "calc": f"CR={ahp['cr']:.4f} · Suma={w_sum:.3f}", "pass": b3_ok},
            {"id": "SIMMA-ROC-AUC", "case": "Integracion trapezoidal exacta curva ROC-AUC (clasificador perfecto)", "ref": "AUC = 1.0000", "calc": f"AUC = {roc['auc']:.4f}", "pass": b4_ok},
        ]
        return {"all_passed": all(b["pass"] for b in benchmarks), "benchmarks": benchmarks}

    return app

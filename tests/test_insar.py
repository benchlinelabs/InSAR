"""Pruebas automatizadas de Benchline InSAR & Risk (Descomposición 2D, SBAS, AHP, ROC-AUC, PDF, Excel, GeoJSON, KML)."""

from __future__ import annotations

import io
import json
from pathlib import Path

from fastapi.testclient import TestClient
from openpyxl import load_workbook
from pypdf import PdfReader

from insar_risk import __version__
from insar_risk.api.server import create_app


def test_insar_benchmarks_and_health(tmp_path: Path) -> None:
    app = create_app(tmp_path / "insar_test.db")
    client = TestClient(app)

    h = client.get("/api/health")
    assert h.status_code == 200
    assert h.json()["version"] == __version__

    qa = client.get("/api/benchmarks/verify")
    assert qa.status_code == 200
    body = qa.json()
    assert body["all_passed"] is True, body
    assert len(body["benchmarks"]) == 4


def test_insar_exports_and_csv_import(tmp_path: Path) -> None:
    app = create_app(tmp_path / "insar_exp.db")
    client = TestClient(app)

    areas = client.get("/api/areas").json()["areas"]
    aid = areas[0]["id"]

    for tpl, exp_pages in [("informe_insar_riesgo_sgc", 2), ("ficha_velocidades_ps", 1), ("resumen_decreto1077", 1)]:
        rp = client.get(f"/api/areas/{aid}/export/pdf?template={tpl}&inline=1")
        assert rp.status_code == 200 and rp.content.startswith(b"%PDF-")
        reader = PdfReader(io.BytesIO(rp.content))
        assert len(reader.pages) == exp_pages, f"{tpl} expected {exp_pages}, got {len(reader.pages)}"

    rx = client.get(f"/api/areas/{aid}/export/xlsx")
    assert rx.status_code == 200
    wb = load_workbook(io.BytesIO(rx.content), data_only=False)
    assert set(wb.sheetnames) == {"PS_Sentinel1", "Focos_Activos_2D", "Riesgo_Decreto1077", "Inventario_SIMMA"}
    assert "=E4*F4" in str(wb["Riesgo_Decreto1077"]["G4"].value)

    rg = client.get(f"/api/areas/{aid}/export/geojson")
    assert rg.status_code == 200
    gj = json.loads(rg.content.decode("utf-8"))
    assert gj["type"] == "FeatureCollection" and len(gj["features"]) > 10

    rk = client.get(f"/api/areas/{aid}/export/kml")
    assert rk.status_code == 200 and b"<kml" in rk.content

    csv_ps = "id,sector,lat,lon,coherence,v_los_mm_yr,v_los_desc_mm_yr\nPS-901,Prueba,4.588,-74.165,0.91,-22.5,-11.2\n"
    imp = client.post(f"/api/areas/{aid}/import-ps-csv", files={"file": ("ps.csv", csv_ps.encode("utf-8"), "text/csv")})
    assert imp.status_code == 200 and imp.json()["imported_points"] == 1

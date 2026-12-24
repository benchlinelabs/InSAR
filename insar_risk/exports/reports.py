"""Exportación corporativa de Benchline InSAR & Risk:
- 3 plantillas PDF (Informe Integral InSAR + Riesgo SGC 2 págs, Ficha Velocidades Sentinel-1, Resumen Decreto 1077)
- Libro Excel (.xlsx) formulado de 4 hojas (Dispersores PS/DS con descomposición 2D, Hotspots, AHP/Riesgo Decreto 1077, SIMMA)
- Exportación geoespacial GeoJSON (QGIS / ArcGIS) y KML (Google Earth)."""

from __future__ import annotations

import base64
import io
import json
from datetime import datetime
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from fpdf import FPDF, XPos, YPos
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from insar_risk import __version__


def _s(text: Any) -> str:
    txt = str(text or "")
    for a, b in [
        ("—", "-"), ("–", "-"), ("·", "|"), ("≥", ">="), ("≤", "<="), ("°", " deg"),
        ("γ", "gamma"), ("θ", "theta"), ("α", "alpha"), ("²", "2"), ("×", "x"), ("±", "+/-"), ("→", "->"),
    ]:
        txt = txt.replace(a, b)
    return txt.encode("latin-1", errors="replace").decode("latin-1")


def _b64_to_bytes(data_uri: str | None) -> bytes | None:
    if not data_uri:
        return None
    raw = data_uri.split(",", 1)[1] if "," in data_uri else data_uri
    try:
        return base64.b64decode(raw)
    except Exception:
        return None


def _fig_insar_map_and_ts(insar_r: dict[str, Any], simma: list[dict[str, Any]]) -> bytes:
    """Mapa de velocidades v_LOS Sentinel-1 + serie temporal del dispersor más activo (con ajuste estacional)."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.6, 3.05), dpi=220, gridspec_kw={"width_ratios": [1.15, 1.15]})
    pts = [p for p in (insar_r.get("points") or []) if p.get("accepted")]
    if pts:
        lons = [p["lon"] for p in pts]
        lats = [p["lat"] for p in pts]
        vs = [p["v_los_mm_yr"] for p in pts]
        sc = ax1.scatter(lons, lats, c=vs, cmap="RdYlBu", vmin=-30, vmax=15, s=34, edgecolors="#1e293b", linewidths=0.45)
        cbar = fig.colorbar(sc, ax=ax1, pad=0.02, aspect=18)
        cbar.set_label("v_LOS (mm/ano)", fontsize=7)
        cbar.ax.tick_params(labelsize=6.5)
        if simma:
            ax1.scatter([e["lon"] for e in simma], [e["lat"] for e in simma], marker="^", s=46,
                        color="#111827", edgecolors="#ffffff", linewidths=0.7, label="SIMMA")
            ax1.legend(fontsize=6.5, loc="lower left")
        ax1.set_xlabel("Longitud (deg)", fontsize=7.3)
        ax1.set_ylabel("Latitud (deg)", fontsize=7.3)
        ax1.set_title("Mapa Velocidades Sentinel-1 (PS/DS)", fontsize=8.3, fontweight="bold")
        ax1.grid(True, linestyle=":", alpha=0.45)
        ax1.tick_params(labelsize=6.4)
        ax1.ticklabel_format(useOffset=False)

        worst = max(pts, key=lambda x: abs(x["v_los_mm_yr"]))
        ds = worst.get("dates") or []
        xs = list(range(len(ds)))
        ax2.plot(xs, worst.get("d_los_mm") or [], "o", color="#1e3a5f", markersize=3.4, label=f"{worst['id']} obs.")
        ax2.plot(xs, worst.get("fitted_mm") or [], "-", color="#be123c", linewidth=1.9,
                 label=f"Modelo (v={worst['v_los_mm_yr']:.1f} mm/a, R2={worst['r2']:.2f})")
        step = max(1, len(ds) // 5)
        ax2.set_xticks(xs[::step])
        ax2.set_xticklabels([ds[k][:7] for k in xs[::step]], fontsize=6.4)
        ax2.set_ylabel("Desplazamiento d_LOS (mm)", fontsize=7.5)
        ax2.set_title(f"Serie Multitemporal Foco Critico ({worst['id']})", fontsize=8.3, fontweight="bold")
        ax2.grid(True, linestyle=":", alpha=0.45)
        ax2.legend(fontsize=6.5, loc="lower left")
        ax2.tick_params(labelsize=6.8)

    fig.tight_layout(pad=0.9)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=220)
    plt.close(fig)
    return buf.getvalue()


def _fig_susceptibility_and_roc(susc_r: dict[str, Any]) -> bytes:
    """Mapa de susceptibilidad AHP + Mora-Vahrson (izq) y curva de validación ROC-AUC SIMMA (der)."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.6, 2.95), dpi=220, gridspec_kw={"width_ratios": [1.2, 1.0]})
    meta = susc_r.get("grid_meta") or {}
    cells = susc_r.get("grid") or []
    if cells and meta:
        ny, nx = int(meta["ny"]), int(meta["nx"])
        mat = np.array([c["score"] for c in cells], dtype=float).reshape((ny, nx))
        im = ax1.imshow(
            mat, origin="lower", cmap="YlOrRd", vmin=0.15, vmax=0.88, aspect="auto",
            extent=[meta["lon_min"], meta["lon_max"], meta["lat_min"], meta["lat_max"]],
        )
        cbar = fig.colorbar(im, ax=ax1, pad=0.02, aspect=18)
        cbar.set_label("Indice Susceptibilidad", fontsize=7)
        cbar.ax.tick_params(labelsize=6.5)
        ax1.set_xlabel("Longitud (deg)", fontsize=7.3)
        ax1.set_ylabel("Latitud (deg)", fontsize=7.3)
        ax1.set_title("Susceptibilidad SGC (AHP + Mora-Vahrson)", fontsize=8.3, fontweight="bold")
        ax1.tick_params(labelsize=6.3)
        ax1.ticklabel_format(useOffset=False)

    roc = susc_r.get("roc") or {}
    curve = roc.get("curve") or []
    if curve:
        fprs = [p["fpr"] for p in curve]
        tprs = [p["tpr"] for p in curve]
        ax2.plot(fprs, tprs, color="#be123c", linewidth=2.1, label=f"Modelo SGC+InSAR (AUC = {roc.get('auc',0):.3f})")
        ax2.fill_between(fprs, tprs, alpha=0.15, color="#be123c")
        ax2.plot([0, 1], [0, 1], "--", color="#64748b", linewidth=1.0, label="Azar (AUC = 0.50)")
        ax2.set_xlabel("Tasa Falsos Positivos (FPR)", fontsize=7.5)
        ax2.set_ylabel("Tasa Verdaderos Positivos (TPR)", fontsize=7.5)
        ax2.set_title("Validacion ROC-AUC vs. Inventario SIMMA", fontsize=8.3, fontweight="bold")
        ax2.grid(True, linestyle=":", alpha=0.45)
        ax2.legend(fontsize=6.8, loc="lower right")
        ax2.tick_params(labelsize=6.8)

    fig.tight_layout(pad=0.9)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=220)
    plt.close(fig)
    return buf.getvalue()


def _draw_header(pdf: FPDF, title: str, area: dict[str, Any], cfg: dict[str, Any], accent: tuple[int, int, int]) -> None:
    y0 = 10.0
    w = pdf.w - 24.0
    pdf.set_draw_color(30, 41, 59)
    pdf.set_line_width(0.35)
    pdf.rect(12.0, y0, w, 20.0)
    pdf.line(44.0, y0, 44.0, y0 + 20.0)
    pdf.line(12.0 + w - 34.0, y0, 12.0 + w - 34.0, y0 + 20.0)

    logo_c = _b64_to_bytes(cfg.get("logo_company_b64"))
    if logo_c:
        pdf.image(io.BytesIO(logo_c), x=14.0, y=y0 + 2.0, w=28.0, h=16.0)
    else:
        pdf.set_xy(13.0, y0 + 5.5)
        pdf.set_font("Helvetica", "B", 6.8)
        pdf.set_text_color(*accent)
        pdf.multi_cell(30.0, 3.4, _s(cfg.get("company_name", "BENCHLINE TELEDETECCION")[:36]), align="C")

    pdf.set_fill_color(*accent)
    pdf.rect(44.0, y0, w - 66.0, 6.2, "F")
    pdf.set_xy(45.0, y0 + 1.1)
    pdf.set_font("Helvetica", "B", 8.2)
    pdf.set_text_color(255, 255, 255)
    pdf.cell(w - 68.0, 4.2, _s(title), align="C")

    pdf.set_text_color(15, 23, 42)
    pdf.set_xy(45.5, y0 + 7.2)
    pdf.set_font("Helvetica", "B", 7.4)
    pdf.cell(w - 69.0, 4.0, _s(f"Area: {area.get('name', '')}"[:74]), new_x=XPos.LEFT, new_y=YPos.NEXT)
    pdf.set_font("Helvetica", "", 7.0)
    pdf.cell(w - 69.0, 3.8, _s(f"Cliente: {cfg.get('client_name') or area.get('client','')} | Ubicacion: {cfg.get('location') or area.get('location','')}"[:86]), new_x=XPos.LEFT, new_y=YPos.NEXT)
    pdf.cell(w - 69.0, 3.8, _s(f"Codigo: {cfg.get('project_code','')} | Sensor: Sentinel-1 (C-band) | Decreto 1077 / SGC | {datetime.now().strftime('%Y-%m-%d')}"[:92]))

    logo_cl = _b64_to_bytes(cfg.get("logo_client_b64"))
    if logo_cl:
        pdf.image(io.BytesIO(logo_cl), x=12.0 + w - 32.0, y=y0 + 2.0, w=30.0, h=16.0)
    else:
        pdf.set_xy(12.0 + w - 33.0, y0 + 4.8)
        pdf.set_font("Helvetica", "B", 7.8)
        pdf.set_text_color(*accent)
        pdf.cell(32.0, 4.2, _s(cfg.get("revision", "Rev. 0")), align="C", new_x=XPos.LEFT, new_y=YPos.NEXT)
        pdf.set_font("Helvetica", "", 6.7)
        pdf.set_text_color(71, 85, 105)
        pdf.cell(32.0, 3.7, _s(f"InSAR v{__version__}"), align="C", new_x=XPos.LEFT, new_y=YPos.NEXT)
        pdf.cell(32.0, 3.7, f"Pag. {pdf.page_no()}", align="C")

    pdf.set_text_color(15, 23, 42)
    pdf.set_y(y0 + 22.8)


def _draw_signatures(pdf: FPDF, cfg: dict[str, Any], y_pos: float | None = None) -> None:
    y = y_pos if y_pos is not None else pdf.h - 25.5
    w = pdf.w - 24.0
    col_w = w / 3.0
    roles = [
        ("ELABORO / GEOMATICA", cfg.get("engineer_name") or "-", cfg.get("sig_operator_b64")),
        ("REVISO", cfg.get("reviewer_name") or "-", cfg.get("sig_reviewer_b64")),
        ("APROBO", cfg.get("approver_name") or "-", cfg.get("sig_approver_b64")),
    ]
    pdf.set_draw_color(148, 163, 184)
    pdf.set_line_width(0.25)
    for i, (role, name, sig_b64) in enumerate(roles):
        x = 12.0 + i * col_w
        pdf.rect(x, y, col_w, 17.5)
        sig_bytes = _b64_to_bytes(sig_b64)
        if sig_bytes:
            pdf.image(io.BytesIO(sig_bytes), x=x + 8.0, y=y + 1.5, w=col_w - 16.0, h=8.5)
        pdf.set_xy(x + 1.5, y + 10.4)
        pdf.set_font("Helvetica", "B", 6.4)
        pdf.set_text_color(71, 85, 105)
        pdf.cell(col_w - 3.0, 3.1, _s(role), align="C", new_x=XPos.LEFT, new_y=YPos.NEXT)
        pdf.set_font("Helvetica", "", 7.0)
        pdf.set_text_color(15, 23, 42)
        pdf.cell(col_w - 3.0, 3.3, _s(name[:36]), align="C")


def _table(pdf: FPDF, headers: list[str], rows: list[list[str]], widths: list[float], accent: tuple[int, int, int]) -> None:
    pdf.set_fill_color(*accent)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 6.8)
    for h, w in zip(headers, widths):
        pdf.cell(w, 5.0, _s(h), border=1, fill=True, align="C")
    pdf.ln()
    pdf.set_text_color(15, 23, 42)
    pdf.set_font("Helvetica", "", 6.7)
    for idx, row in enumerate(rows):
        pdf.set_fill_color(248, 250, 252) if idx % 2 == 1 else pdf.set_fill_color(255, 255, 255)
        for val, w in zip(row, widths):
            pdf.cell(w, 4.6, _s(val), border=1, fill=True, align="C")
        pdf.ln()


def build_insar_pdf(area: dict[str, Any], analysis: dict[str, Any], template: str | None = None) -> bytes:
    cfg = area.get("report_config") or {}
    tpl = (template or cfg.get("template_style") or "informe_insar_riesgo_sgc").strip().lower()
    accent = (190, 18, 60) if tpl == "informe_insar_riesgo_sgc" else ((30, 58, 95) if tpl == "ficha_velocidades_ps" else (180, 83, 9))

    pdf = FPDF(orientation="P", unit="mm", format="Letter")
    pdf.set_auto_page_break(auto=False)
    pdf.set_margins(12.0, 10.0, 12.0)

    insar_r = analysis.get("insar") or {}
    susc_r = analysis.get("susceptibility") or {}
    ahp = susc_r.get("ahp") or {}
    roc = susc_r.get("roc") or {}

    if tpl in ("informe_insar_riesgo_sgc", "ficha_velocidades_ps"):
        pdf.add_page()
        head1 = "INFORME INTEGRAL INSAR SENTINEL-1 Y RIESGO SGC (DECRETO 1077)" if tpl == "informe_insar_riesgo_sgc" else "FICHA TECNICA DE VELOCIDADES SENTINEL-1 SBAS/PSI Y DESCOMPOSICION 2D"
        _draw_header(pdf, head1, area, cfg, accent)

        kpis = [
            ("DISPERSORES VALIDOS", f"{insar_r.get('n_accepted',0)} / {insar_r.get('n_total',0)} (coh>={insar_r.get('min_coherence',0.65):.2f})"),
            ("VELOCIDAD MAX |v_LOS|", f"{insar_r.get('v_abs_max_mm_yr',0):.1f} mm/ano"),
            ("FOCOS ACTIVOS", f"{insar_r.get('n_hotspots',0)} sectores criticos"),
            ("VALIDACION ROC / AHP", f"AUC={roc.get('auc',0):.3f} | CR={ahp.get('cr',0):.3f}"),
        ]
        kw = (pdf.w - 24.0) / 4.0
        yk = pdf.get_y()
        for i, (lbl, val) in enumerate(kpis):
            xk = 12.0 + i * kw
            pdf.set_fill_color(252, 246, 247)
            pdf.set_draw_color(*accent)
            pdf.rect(xk, yk, kw - 1.4, 12.5, "DF")
            pdf.set_xy(xk + 1.8, yk + 1.5)
            pdf.set_font("Helvetica", "B", 6.1)
            pdf.set_text_color(71, 85, 105)
            pdf.cell(kw - 5.0, 3.2, _s(lbl), new_x=XPos.LEFT, new_y=YPos.NEXT)
            pdf.set_font("Helvetica", "B", 8.5)
            pdf.set_text_color(*accent)
            pdf.cell(kw - 5.0, 5.8, _s(val))
        pdf.set_text_color(15, 23, 42)
        pdf.set_y(yk + 15.0)

        pdf.set_font("Helvetica", "B", 8.1)
        pdf.set_text_color(*accent)
        pdf.cell(0, 4.8, "1. MAPA DE VELOCIDADES SENTINEL-1 (PS/DS) Y SERIE MULTITEMPORAL DEL FOCO CRITICO", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.image(io.BytesIO(_fig_insar_map_and_ts(insar_r, area.get("simma_events") or [])), x=12.0, y=pdf.get_y(), w=pdf.w - 24.0)
        pdf.set_y(pdf.get_y() + 76.5)

        pdf.set_font("Helvetica", "B", 8.0)
        pdf.set_text_color(*accent)
        pdf.cell(0, 4.8, "2. DESCOMPOSICION 2D (ASC + DESC -> v_Up VERTICAL Y v_EW ESTE-OESTE) POR FOCO ACTIVO", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        hs_rows = [
            [
                h["sector"][:34], str(h["n_points"]),
                f"{h['peak_v_los_mm_yr']:+.1f}", f"{h['mean_v_up_mm_yr']:+.1f}",
                f"{h['mean_v_ew_mm_yr']:+.1f}", f"{h['mean_acc_mm_yr2']:+.2f}",
                h["severity"][:22],
            ]
            for h in (insar_r.get("hotspots") or [])
        ] or [["Sin focos activos sobre umbral", "0", "-", "-", "-", "-", "Estable"]]
        _table(
            pdf,
            ["Sector / Foco Activo", "Pts", "v_LOS pico", "v_Up (mm/a)", "v_EW (mm/a)", "Acel. (mm/a2)", "Severidad"],
            hs_rows, [60, 12, 23, 24, 24, 24, 24.6], accent,
        )

        if tpl == "ficha_velocidades_ps":
            pdf.ln(3.0)
            pdf.set_font("Helvetica", "", 7.2)
            pdf.multi_cell(pdf.w - 24.0, 3.8, _s(cfg.get("notes", "")))
            _draw_signatures(pdf, cfg, y_pos=pdf.h - 25.0)
            return bytes(pdf.output())

    # Página 2 (o única para resumen_decreto1077): Susceptibilidad SGC + ROC-AUC + Matriz de Riesgo Decreto 1077
    pdf.add_page()
    head2 = "SUSCEPTIBILIDAD SGC, VALIDACION ROC-AUC Y RIESGO DECRETO 1077"
    _draw_header(pdf, head2, area, cfg, accent)

    pdf.set_font("Helvetica", "B", 8.1)
    pdf.set_text_color(*accent)
    trig = susc_r.get("mora_vahrson_triggers") or {}
    pdf.cell(0, 4.8, _s(f"3. MODELO AHP (CR={ahp.get('cr',0):.4f} < 0.10) + MORA-VAHRSON (PGA={trig.get('pga_g',0.2):.2f}g, Lluvia={trig.get('rain_mm',180):.0f} mm) Y ROC-AUC"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.image(io.BytesIO(_fig_susceptibility_and_roc(susc_r)), x=12.0, y=pdf.get_y(), w=pdf.w - 24.0)
    pdf.set_y(pdf.get_y() + 75.5)

    pdf.set_font("Helvetica", "B", 8.0)
    pdf.set_text_color(*accent)
    pdf.cell(0, 4.8, "4. PONDERACION AHP SAATY Y MATRIZ DE RIESGO DECRETO 1077 / UNGRD POR SECTOR", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    w_txt = " | ".join(f"{w['factor']}: {w['pct']:.1f}%" for w in (ahp.get("weights") or []))
    pdf.set_font("Helvetica", "", 7.1)
    pdf.set_text_color(15, 23, 42)
    pdf.multi_cell(pdf.w - 24.0, 3.8, _s(f"Pesos AHP (lambda_max={ahp.get('lambda_max',5):.3f}, CR={ahp.get('cr',0):.4f}): {w_txt}"))
    pdf.ln(1.8)

    rm_rows = [
        [
            r["sector"][:28], f"{r['area_ha']:.1f} ha", f"{r['peak_v_los_mm_yr']:.1f}",
            r["hazard_class"], f"{r['vulnerability']:.2f}", f"{r['risk_index']:.2f}",
            r["risk_level"], r["recommendation"][:48],
        ]
        for r in (susc_r.get("risk_matrix") or [])
    ]
    _table(
        pdf,
        ["Sector", "Area", "|v_LOS|", "Amenaza", "Vuln.", "Indice", "Nivel Riesgo", "Medida Recomendada"],
        rm_rows, [38, 13, 14, 15, 12, 13, 26, 60.6], accent,
    )

    pdf.ln(3.0)
    pdf.set_font("Helvetica", "", 7.1)
    pdf.multi_cell(pdf.w - 24.0, 3.7, _s(cfg.get("notes", "")))
    _draw_signatures(pdf, cfg, y_pos=pdf.h - 25.0)
    return bytes(pdf.output())


def build_insar_xlsx(area: dict[str, Any], analysis: dict[str, Any]) -> bytes:
    """Libro Excel formulado de 4 hojas (PS_Sentinel1, Focos_Activos_2D, Riesgo_Decreto1077, Inventario_SIMMA)."""
    wb = Workbook()
    crimson = PatternFill("solid", fgColor="BE123C")
    navy = PatternFill("solid", fgColor="1E3A5F")
    zebra = PatternFill("solid", fgColor="F8FAFC")
    f_title = Font(name="Calibri", size=12, bold=True, color="FFFFFF")
    f_hdr = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    f_body = Font(name="Calibri", size=10, color="0F172A")
    f_bold = Font(name="Calibri", size=10, bold=True, color="0F172A")
    thin = Side(style="thin", color="CBD5E1")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    c_al = Alignment(horizontal="center", vertical="center", wrap_text=True)

    def banner(ws, mc: int, title: str, fill) -> None:
        ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=mc)
        c = ws.cell(1, 1, title); c.font = f_title; c.fill = fill; ws.row_dimensions[1].height = 24

    ws1 = wb.active
    ws1.title = "PS_Sentinel1"
    banner(ws1, 11, f"DISPERSORES SENTINEL-1 SBAS/PSI — {area.get('name','')} (Benchline InSAR v{__version__})", crimson)
    h1 = ["ID", "Sector", "Lat", "Lon", "Coherencia", "v_LOS (mm/a)", "v_Up (mm/a)", "v_EW (mm/a)", "Acel. (mm/a2)", "Estacional (mm)", "R2"]
    for j, h in enumerate(h1, 1):
        c = ws1.cell(3, j, h); c.font = f_hdr; c.fill = navy; c.alignment = c_al; c.border = border
    for idx, p in enumerate((analysis.get("insar") or {}).get("points") or [], start=4):
        vals = [p["id"], p["sector"], p["lat"], p["lon"], p["coherence"], p["v_los_mm_yr"], p["v_up_mm_yr"], p["v_ew_mm_yr"], p["acc_mm_yr2"], p["seasonal_amp_mm"], p["r2"]]
        for j, v in enumerate(vals, 1):
            c = ws1.cell(idx, j, v); c.font = f_body; c.alignment = c_al; c.border = border
            if idx % 2 == 0: c.fill = zebra
    for j, w in enumerate([10, 28, 11, 11, 12, 14, 13, 13, 14, 15, 9], 1):
        ws1.column_dimensions[get_column_letter(j)].width = w

    ws2 = wb.create_sheet("Focos_Activos_2D")
    banner(ws2, 7, "FOCOS ACTIVOS (HOTSPOTS) Y DESCOMPOSICION 2D ASCENDENTE/DESCENDENTE", navy)
    for j, h in enumerate(["Sector", "Puntos", "v_LOS pico", "v_Up medio", "v_EW medio", "Magnitud 2D", "Severidad"], 1):
        c = ws2.cell(3, j, h); c.font = f_hdr; c.fill = crimson; c.alignment = c_al; c.border = border
    for idx, h in enumerate((analysis.get("insar") or {}).get("hotspots") or [], start=4):
        vals = [h["sector"], h["n_points"], h["peak_v_los_mm_yr"], h["mean_v_up_mm_yr"], h["mean_v_ew_mm_yr"], f"=SQRT(D{idx}^2+E{idx}^2)", h["severity"]]
        for j, v in enumerate(vals, 1):
            c = ws2.cell(idx, j, v); c.font = f_bold if j in (1, 6) else f_body; c.alignment = c_al; c.border = border
    for j, w in enumerate([32, 10, 14, 14, 14, 15, 22], 1):
        ws2.column_dimensions[get_column_letter(j)].width = w

    ws3 = wb.create_sheet("Riesgo_Decreto1077")
    banner(ws3, 8, "MATRIZ DE RIESGO SGC / DECRETO 1077 (AMENAZA x VULNERABILIDAD) — FORMULAS VIVAS", crimson)
    for j, h in enumerate(["Sector", "Exposicion", "Area (ha)", "|v_LOS| pico", "Amenaza (0-1)", "Vulnerabilidad", "Indice Riesgo", "Nivel Riesgo"], 1):
        c = ws3.cell(3, j, h); c.font = f_hdr; c.fill = navy; c.alignment = c_al; c.border = border
    for idx, r in enumerate((analysis.get("susceptibility") or {}).get("risk_matrix") or [], start=4):
        vals = [r["sector"], r["exposure"], r["area_ha"], r["peak_v_los_mm_yr"], r["hazard_score"], r["vulnerability"], f"=E{idx}*F{idx}", r["risk_level"]]
        for j, v in enumerate(vals, 1):
            c = ws3.cell(idx, j, v); c.font = f_bold if j in (1, 7, 8) else f_body; c.alignment = c_al; c.border = border
    for j, w in enumerate([30, 32, 12, 14, 14, 15, 14, 22], 1):
        ws3.column_dimensions[get_column_letter(j)].width = w

    ws4 = wb.create_sheet("Inventario_SIMMA")
    banner(ws4, 5, "INVENTARIO HISTORICO DE MOVIMIENTOS EN MASA (SIMMA) — VALIDACION ROC-AUC", navy)
    for j, h in enumerate(["ID SIMMA", "Fecha", "Tipo de Movimiento", "Latitud", "Longitud"], 1):
        c = ws4.cell(3, j, h); c.font = f_hdr; c.fill = crimson; c.alignment = c_al; c.border = border
    for idx, ev in enumerate(area.get("simma_events") or [], start=4):
        for j, v in enumerate([ev["id"], ev["date"], ev["type"], ev["lat"], ev["lon"]], 1):
            c = ws4.cell(idx, j, v); c.font = f_body; c.alignment = c_al; c.border = border
    for j, w in enumerate([14, 14, 30, 13, 13], 1):
        ws4.column_dimensions[get_column_letter(j)].width = w

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def build_insar_geojson(area: dict[str, Any], analysis: dict[str, Any]) -> str:
    """Exporta dispersores PS/DS y eventos SIMMA en GeoJSON estándar RFC 7946 para QGIS / ArcGIS."""
    feats = []
    for p in (analysis.get("insar") or {}).get("points") or []:
        feats.append({
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [p["lon"], p["lat"]]},
            "properties": {
                "kind": "PS_InSAR", "id": p["id"], "sector": p["sector"], "coherence": p["coherence"],
                "v_los_mm_yr": p["v_los_mm_yr"], "v_up_mm_yr": p["v_up_mm_yr"], "v_ew_mm_yr": p["v_ew_mm_yr"],
                "activity": p["activity_class"],
            },
        })
    for ev in area.get("simma_events") or []:
        feats.append({
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [ev["lon"], ev["lat"]]},
            "properties": {"kind": "SIMMA", "id": ev["id"], "date": ev["date"], "movement_type": ev["type"]},
        })
    return json.dumps({"type": "FeatureCollection", "name": area.get("name", "InSAR"), "features": feats}, indent=2, ensure_ascii=False)


def build_insar_kml(area: dict[str, Any], analysis: dict[str, Any]) -> str:
    """Exporta puntos Sentinel-1 InSAR a Google Earth (.kml)."""
    placemarks = []
    for p in (analysis.get("insar") or {}).get("points") or []:
        placemarks.append(
            f"  <Placemark><name>{p['id']} ({p['v_los_mm_yr']:+.1f} mm/a)</name>"
            f"<description>Sector: {p['sector']} | v_Up={p['v_up_mm_yr']:+.1f} | v_EW={p['v_ew_mm_yr']:+.1f} | Coh={p['coherence']}</description>"
            f"<Point><coordinates>{p['lon']},{p['lat']},0</coordinates></Point></Placemark>"
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<kml xmlns="http://www.opengis.net/kml/2.2"><Document>\n'
        f"  <name>{area.get('name', 'Benchline InSAR')}</name>\n"
        + "\n".join(placemarks) + "\n</Document></kml>\n"
    )

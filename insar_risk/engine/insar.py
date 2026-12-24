"""Motor Sentinel-1 InSAR Multitemporal (SBAS / PSI):
- Ajuste multitemporal OLS por dispersor PS/DS: velocidad lineal v_LOS (mm/año), aceleración (mm/año²),
  componente estacional sinusoidal (A cos 2πt + B sin 2πt), R² y RMSE (mm)
- Filtrado por coherencia temporal (γ ≥ γ_min)
- Descomposición geométrica 2D Ascendente + Descendente exacta en velocidad Vertical (v_Up) y Este-Oeste (v_EW)
- Detección automática de focos activos (hotspots) y clasificación de actividad deformacional."""

from __future__ import annotations

import math
from datetime import datetime
from typing import Any

import numpy as np


def _years_from_start(dates: list[str]) -> np.ndarray:
    parsed = []
    for d in dates:
        try:
            parsed.append(datetime.strptime(str(d)[:10], "%Y-%m-%d"))
        except ValueError:
            parsed.append(datetime(2024, 1, 1))
    t0 = parsed[0]
    return np.array([(dt - t0).days / 365.25 for dt in parsed], dtype=float)


def fit_ps_timeseries(dates: list[str], d_los_mm: list[float]) -> dict[str, Any]:
    """Ajusta modelo cinemático completo d_LOS(t) = c0 + v*t + 0.5*a*t^2 + A*cos(2πt) + B*sin(2πt)."""
    t = _years_from_start(dates)
    y = np.asarray(d_los_mm, dtype=float)
    n = len(t)
    if n < 3 or np.ptp(t) < 1e-4:
        return {
            "v_los_mm_yr": 0.0, "acc_mm_yr2": 0.0, "seasonal_amp_mm": 0.0,
            "r2": 0.0, "rmse_mm": 0.0, "fitted_mm": [round(float(v), 2) for v in y],
        }

    # Velocidad lineal pura para referencia directa
    v_lin, c_lin = np.polyfit(t, y, 1)
    if n >= 7 and np.ptp(t) >= 0.8:
        X = np.column_stack([
            np.ones(n), t, 0.5 * (t ** 2),
            np.cos(2.0 * math.pi * t), np.sin(2.0 * math.pi * t),
        ])
        coef, *_ = np.linalg.lstsq(X, y, rcond=None)
        y_hat = X @ coef
        # Velocidad media desestacionalizada sobre el periodo observado: v_0 + 0.5 * a * T
        v_est = float(coef[1] + 0.5 * coef[2] * float(t[-1] - t[0]))
        acc_est = float(coef[2])
        seas_amp = float(math.hypot(coef[3], coef[4]))
    else:
        y_hat = c_lin + v_lin * t
        v_est = float(v_lin)
        acc_est = 0.0
        seas_amp = 0.0

    resid = y - y_hat
    rmse = float(np.sqrt(np.mean(resid ** 2)))
    ss_tot = float(np.sum((y - np.mean(y)) ** 2))
    r2 = (1.0 - float(np.sum(resid ** 2)) / ss_tot) if ss_tot > 1e-6 else 1.0

    return {
        "v_los_mm_yr": round(v_est, 2),
        "acc_mm_yr2": round(acc_est, 2),
        "seasonal_amp_mm": round(seas_amp, 2),
        "r2": round(max(0.0, min(1.0, r2)), 3),
        "rmse_mm": round(rmse, 2),
        "fitted_mm": [round(float(v), 2) for v in y_hat],
    }


def decompose_asc_desc_2d(
    v_los_asc: float,
    v_los_desc: float,
    inc_asc_deg: float = 38.0,
    heading_asc_deg: float = -12.0,
    inc_desc_deg: float = 39.0,
    heading_desc_deg: float = -168.0,
) -> dict[str, float]:
    """Descomposición geométrica exacta 2D (Vertical v_Up y Este-Oeste v_EW) desde órbitas Ascendente y Descendente Sentinel-1.
    Convención SAR: d_LOS = d_Up * cos(theta) - d_EW * sin(theta) * cos(alpha_heading)."""
    ta, aa = math.radians(inc_asc_deg), math.radians(heading_asc_deg)
    td, ad = math.radians(inc_desc_deg), math.radians(heading_desc_deg)
    M = np.array([
        [math.cos(ta), -math.sin(ta) * math.cos(aa)],
        [math.cos(td), -math.sin(td) * math.cos(ad)],
    ], dtype=float)
    b = np.array([float(v_los_asc), float(v_los_desc)], dtype=float)
    sol = np.linalg.solve(M, b)
    v_up, v_ew = float(sol[0]), float(sol[1])
    return {
        "v_up_mm_yr": round(v_up, 2),
        "v_ew_mm_yr": round(v_ew, 2),
        "v_total_2d_mm_yr": round(math.hypot(v_up, v_ew), 2),
    }


def _classify_velocity(v_abs: float) -> str:
    if v_abs >= 25.0:
        return "Crítico (≥ 25 mm/año)"
    if v_abs >= 12.0:
        return "Activo (12-25 mm/año)"
    if v_abs >= 5.0:
        return "Moderado (5-12 mm/año)"
    return "Estable (< 5 mm/año)"


def solve_insar_stack(
    scatterers: list[dict[str, Any]],
    dates: list[str],
    min_coherence: float = 0.65,
    hotspot_threshold_mm_yr: float = 12.0,
) -> dict[str, Any]:
    """Procesa la nube completa de dispersores PS/DS, descompone pares ASC/DESC y detecta focos activos."""
    processed: list[dict[str, Any]] = []
    for pt in scatterers:
        coh = float(pt.get("coherence", 0.8))
        d_los = [float(x) for x in (pt.get("d_los_mm") or [])]
        pt_dates = pt.get("dates") or dates[:len(d_los)]
        fit = fit_ps_timeseries(pt_dates, d_los)
        v_los = fit["v_los_mm_yr"]
        v_desc = pt.get("v_los_desc_mm_yr")
        # Descomposición 2D si tiene par descendente o velocidad descendente co-localizada
        if v_desc is not None:
            dec = decompose_asc_desc_2d(
                v_los_asc=v_los,
                v_los_desc=float(v_desc),
                inc_asc_deg=float(pt.get("inc_asc_deg", 38.0)),
                heading_asc_deg=float(pt.get("heading_asc_deg", -12.0)),
                inc_desc_deg=float(pt.get("inc_desc_deg", 39.0)),
                heading_desc_deg=float(pt.get("heading_desc_deg", -168.0)),
            )
        else:
            dec = {"v_up_mm_yr": round(v_los / math.cos(math.radians(38.5)), 2), "v_ew_mm_yr": 0.0, "v_total_2d_mm_yr": round(abs(v_los), 2)}

        passed = coh >= float(min_coherence)
        processed.append({
            "id": pt.get("id", "PS-001"),
            "sector": pt.get("sector", "Sector General"),
            "lat": float(pt.get("lat", 4.65)),
            "lon": float(pt.get("lon", -74.08)),
            "track": pt.get("track", "ASC+DESC" if v_desc is not None else "ASC"),
            "coherence": round(coh, 3),
            "accepted": passed,
            "v_los_mm_yr": v_los,
            "v_los_desc_mm_yr": round(float(v_desc), 2) if v_desc is not None else None,
            "v_up_mm_yr": dec["v_up_mm_yr"],
            "v_ew_mm_yr": dec["v_ew_mm_yr"],
            "acc_mm_yr2": fit["acc_mm_yr2"],
            "seasonal_amp_mm": fit["seasonal_amp_mm"],
            "r2": fit["r2"],
            "rmse_mm": fit["rmse_mm"],
            "cumulative_mm": round(d_los[-1] - d_los[0], 1) if len(d_los) >= 2 else 0.0,
            "activity_class": _classify_velocity(abs(v_los)),
            "dates": pt_dates,
            "d_los_mm": [round(x, 2) for x in d_los],
            "fitted_mm": fit["fitted_mm"],
        })

    accepted = [p for p in processed if p["accepted"]]
    vels = [p["v_los_mm_yr"] for p in accepted]
    v_min = round(min(vels), 2) if vels else 0.0
    v_max = round(max(vels), 2) if vels else 0.0
    v_abs_max = max((abs(v) for v in vels), default=0.0)

    # Agrupar hotspots por sector donde |v_LOS| >= threshold
    by_sector: dict[str, list[dict[str, Any]]] = {}
    for p in accepted:
        if abs(p["v_los_mm_yr"]) >= float(hotspot_threshold_mm_yr):
            by_sector.setdefault(p["sector"], []).append(p)

    hotspots = []
    for sec, pts in by_sector.items():
        worst = max(pts, key=lambda x: abs(x["v_los_mm_yr"]))
        hotspots.append({
            "sector": sec,
            "n_points": len(pts),
            "lat": round(float(np.mean([x["lat"] for x in pts])), 5),
            "lon": round(float(np.mean([x["lon"] for x in pts])), 5),
            "peak_v_los_mm_yr": worst["v_los_mm_yr"],
            "mean_v_up_mm_yr": round(float(np.mean([x["v_up_mm_yr"] for x in pts])), 2),
            "mean_v_ew_mm_yr": round(float(np.mean([x["v_ew_mm_yr"] for x in pts])), 2),
            "mean_acc_mm_yr2": round(float(np.mean([x["acc_mm_yr2"] for x in pts])), 2),
            "severity": _classify_velocity(abs(worst["v_los_mm_yr"])),
        })
    hotspots.sort(key=lambda h: abs(h["peak_v_los_mm_yr"]), reverse=True)

    return {
        "n_total": len(processed),
        "n_accepted": len(accepted),
        "min_coherence": min_coherence,
        "v_min_mm_yr": v_min,
        "v_max_mm_yr": v_max,
        "v_abs_max_mm_yr": round(v_abs_max, 2),
        "n_hotspots": len(hotspots),
        "hotspots": hotspots,
        "points": processed,
    }

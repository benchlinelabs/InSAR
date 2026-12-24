# Benchline InSAR & Risk v1.0.0

Software técnico de escritorio de código abierto (MIT) para **análisis multitemporal de interferometría radar Sentinel-1 (SBAS/PSI)**, **descomposición geométrica 2D Ascendente/Descendente** y **zonificación de susceptibilidad, amenaza y riesgo por movimientos en masa (SGC / Decreto 1077 / SIMMA)**.

## Capacidades principales

- **Series Sentinel-1 SBAS / PSI:** ajuste cinemático lineal + aceleración + componente estacional hidroclimática, filtrado por coherencia `γ` y detección de focos activos (*hotspots*).
- **Descomposición 2D Exacta (`v_Up` / `v_EW`):** inversión geométrica de órbitas Ascendente y Descendente para separar subsidencia vertical y deslizamiento horizontal de ladera.
- **Zonificación SGC & Decreto 1077:** ponderación **AHP (Saaty 1980)** con verificación automática de Razón de Consistencia `CR < 0.10`, modelo físico **Mora-Vahrson**, validación **ROC-AUC** sobre inventario **SIMMA** y matriz de riesgo `Amenaza × Vulnerabilidad × Exposición`.
- **Entregables:** 3 plantillas PDF corporativas (220 DPI, logos y firmas), libro Excel formulado de 4 hojas, **GeoJSON** (QGIS / ArcGIS) y **KML** (Google Earth).

## Instalación

```bash
pip install insar-risk-studio
insar-risk-studio
```

/* Controlador principal — Benchline InSAR & Risk v1.0.0 */

let state = { areas: [], current: null, analysis: null, selectedPsId: null };
const charts = {};
let mapObj = null;
let mapLayer = null;

function $(id) { return document.getElementById(id); }
function setStatus(msg) { $("statusMsg").textContent = msg; }

function initMenus() {
  document.querySelectorAll(".menu-btn").forEach(btn => {
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      const item = btn.closest(".menu-item");
      const open = item.classList.contains("open");
      closeMenus();
      if (!open) item.classList.add("open");
    });
  });
  document.addEventListener("click", closeMenus);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") { closeMenus(); closeHelp(); }
    else if (e.key === "F1") { e.preventDefault(); openHelp("guide"); }
    else if (e.key === "F5" || (e.ctrlKey && e.key.toLowerCase() === "s")) { e.preventDefault(); saveAndAnalyze(); }
    else if (e.ctrlKey && e.key.toLowerCase() === "d") { e.preventDefault(); toggleTheme(); }
    else if (e.ctrlKey && e.key.toLowerCase() === "p") { e.preventDefault(); switchTab("report"); refreshPreview(); }
    else if (e.altKey && ["1","2","3","4","5","6"].includes(e.key)) {
      e.preventDefault();
      switchTab(["map","decomp","susc","roc","matrix","report"][parseInt(e.key, 10) - 1]);
    }
  });
}
function closeMenus() { document.querySelectorAll(".menu-item.open").forEach(x => x.classList.remove("open")); }

function toggleTheme() {
  const next = (document.documentElement.getAttribute("data-theme") || "light") === "light" ? "dark" : "light";
  document.documentElement.setAttribute("data-theme", next);
  localStorage.setItem("insar_theme", next);
  if (state.analysis) renderAll();
}

function switchTab(name) {
  closeMenus();
  document.querySelectorAll(".tab-btn").forEach(b => b.classList.toggle("active", b.dataset.tab === name));
  document.querySelectorAll(".tab-panel").forEach(p => p.classList.toggle("active", p.id === `tab-${name}`));
  setTimeout(() => {
    Object.values(charts).forEach(ch => ch && ch.resize());
    if (name === "map" && mapObj) mapObj.invalidateSize();
    if (name === "report") refreshPreview();
  }, 60);
}

async function boot() {
  const th = localStorage.getItem("insar_theme");
  if (th) document.documentElement.setAttribute("data-theme", th);
  initMenus();
  await reloadAreas();
  if (state.areas.length) await selectArea(state.areas[0].id);
}

async function reloadAreas() {
  const d = await (await fetch("/api/areas")).json();
  state.areas = d.areas || [];
  $("areaSelect").innerHTML = state.areas.map(a => `<option value="${a.id}">${a.name}</option>`).join("");
  if (state.current) $("areaSelect").value = state.current.id;
}

async function selectArea(id) {
  const d = await (await fetch(`/api/areas/${id}`)).json();
  state.current = d.area;
  state.analysis = d.analysis;
  state.selectedPsId = null;
  $("areaSelect").value = id;
  populateControls();
  renderAll();
  setStatus(`Área activa: ${state.current.name}`);
}

async function loadPreset(key) {
  closeMenus();
  const d = await (await fetch(`/api/presets/${key}`, { method: "POST" })).json();
  state.current = d.area;
  state.analysis = d.analysis;
  state.selectedPsId = null;
  await reloadAreas();
  populateControls();
  renderAll();
  setStatus(`Preset cargado: ${d.area.name}`);
}

function populateControls() {
  const a = state.current;
  $("inCoh").value = a.min_coherence ?? 0.65;
  $("inHotTh").value = a.hotspot_threshold_mm_yr ?? 12.0;
  $("inPga").value = a.pga_g ?? 0.20;
  $("inRain").value = a.rain_trigger_mm ?? 185.0;

  const rc = a.report_config || {};
  $("repTpl").value = rc.template_style || "informe_insar_riesgo_sgc";
  $("repCompany").value = rc.company_name || "Benchline Teledeteccion";
  $("aName").value = a.name || "";
  $("aClient").value = a.client || "";
  $("aLoc").value = a.location || "";
  $("repCode").value = rc.project_code || "";
  $("repEng").value = rc.engineer_name || "";
  $("repRevBy").value = rc.reviewer_name || "";
  $("repAppBy").value = rc.approver_name || "";
  $("repNotes").value = rc.notes || "";
}

function collectPayload() {
  const a = state.current;
  a.name = $("aName").value.trim() || a.name;
  a.client = $("aClient").value.trim();
  a.location = $("aLoc").value.trim();
  a.min_coherence = parseFloat($("inCoh").value || "0.65");
  a.hotspot_threshold_mm_yr = parseFloat($("inHotTh").value || "12.0");
  a.pga_g = parseFloat($("inPga").value || "0.20");
  a.rain_trigger_mm = parseFloat($("inRain").value || "185");
  a.report_config = {
    ...(a.report_config || {}),
    template_style: $("repTpl").value,
    company_name: $("repCompany").value.trim(),
    client_name: a.client,
    location: a.location,
    project_code: $("repCode").value.trim(),
    engineer_name: $("repEng").value.trim(),
    reviewer_name: $("repRevBy").value.trim(),
    approver_name: $("repAppBy").value.trim(),
    notes: $("repNotes").value.trim(),
  };
  return a;
}

async function saveAndAnalyze() {
  closeMenus();
  const payload = collectPayload();
  const d = await (await fetch(`/api/areas/${payload.id}/analyze`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload),
  })).json();
  state.current = d.area;
  state.analysis = d.analysis;
  await reloadAreas();
  renderAll();
  setStatus(`Stack InSAR y riesgo SGC recalculados · ${state.analysis.insar.n_accepted} PS válidos`);
}

function setCoherence(v) { $("inCoh").value = v; saveAndAnalyze(); }
function triggerCsvImport() { closeMenus(); $("csvInput").click(); }

async function handleCsvFile(input) {
  if (!input.files || !input.files[0]) return;
  const fd = new FormData();
  fd.append("file", input.files[0]);
  const r = await fetch(`/api/areas/${state.current.id}/import-ps-csv`, { method: "POST", body: fd });
  const d = await r.json();
  input.value = "";
  if (!r.ok) { alert(d.detail || "Error importando CSV"); return; }
  state.current = d.area;
  state.analysis = d.analysis;
  renderAll();
  setStatus(`Importados ${d.imported_points} dispersores PS/DS.`);
}

function loadB64(input, field) {
  if (!input.files || !input.files[0]) return;
  const rd = new FileReader();
  rd.onload = () => {
    state.current.report_config = state.current.report_config || {};
    state.current.report_config[field] = rd.result;
    setStatus(`Imagen cargada (${field}).`);
  };
  rd.readAsDataURL(input.files[0]);
}

function getChart(id) {
  if (!charts[id]) charts[id] = echarts.init($(id));
  return charts[id];
}

function velColor(v) {
  if (v <= -20) return "#991b1b";
  if (v <= -12) return "#dc2626";
  if (v <= -5) return "#f59e0b";
  if (v < 5) return "#10b981";
  return "#2563eb";
}

function renderAll() {
  const insar = state.analysis.insar || {};
  const susc = state.analysis.susceptibility || {};
  const ahp = susc.ahp || {};
  const roc = susc.roc || {};
  const pts = (insar.points || []).filter(p => p.accepted);

  $("kpiPts").textContent = `${insar.n_accepted} / ${insar.n_total}`;
  $("kpiPtsSub").textContent = `Coherencia γ ≥ ${insar.min_coherence}`;
  $("kpiVel").textContent = `${insar.v_abs_max_mm_yr} mm/a`;
  $("kpiVelSub").textContent = `Rango [${insar.v_min_mm_yr}, ${insar.v_max_mm_yr}] mm/año`;
  $("kpiHot").textContent = `${insar.n_hotspots} focos`;
  $("kpiHotSub").textContent = `Umbral |v_LOS| ≥ ${state.current.hotspot_threshold_mm_yr} mm/a`;
  $("kpiAhp").textContent = `CR = ${ahp.cr}`;
  $("kpiAhpSub").textContent = ahp.consistent ? "Matriz consistente (< 0.10)" : "Revisar matriz";
  $("kpiAuc").textContent = `AUC = ${roc.auc}`;
  $("kpiAucSub").textContent = `${(state.current.simma_events || []).length} eventos SIMMA`;

  // Seleccionar el punto más activo por defecto
  if (!state.selectedPsId && pts.length) {
    const worst = pts.reduce((a, b) => (Math.abs(b.v_los_mm_yr) > Math.abs(a.v_los_mm_yr) ? b : a), pts[0]);
    state.selectedPsId = worst.id;
  }

  renderMap(pts);
  renderSelectedPsChart(pts);
  renderDecompAndHotspots(insar);
  renderSusceptibility(susc);
  renderRocAndSimma(susc);
  renderRiskMatrix(susc);
}

function renderMap(pts) {
  const lat0 = state.current.center_lat || 4.59;
  const lon0 = state.current.center_lon || -74.16;
  if (!mapObj) {
    mapObj = L.map("insarMap", { zoomControl: true }).setView([lat0, lon0], 14);
    L.GridLayer.OfflineGrid = L.GridLayer.extend({
      createTile: function () {
        const c = document.createElement("canvas");
        c.width = 256; c.height = 256;
        const ctx = c.getContext("2d");
        ctx.fillStyle = "#eef2f6"; ctx.fillRect(0, 0, 256, 256);
        ctx.strokeStyle = "#d5dee8"; ctx.lineWidth = 1;
        for (let i = 0; i <= 256; i += 64) {
          ctx.beginPath(); ctx.moveTo(i, 0); ctx.lineTo(i, 256); ctx.stroke();
          ctx.beginPath(); ctx.moveTo(0, i); ctx.lineTo(256, i); ctx.stroke();
        }
        return c;
      }
    });
    new L.GridLayer.OfflineGrid().addTo(mapObj);
    mapLayer = L.layerGroup().addTo(mapObj);
  }
  mapLayer.clearLayers();
  const bounds = [];
  pts.forEach(p => {
    bounds.push([p.lat, p.lon]);
    const isSel = p.id === state.selectedPsId;
    const mk = L.circleMarker([p.lat, p.lon], {
      radius: isSel ? 9 : 6.5, color: isSel ? "#0f172a" : "#fff", weight: isSel ? 2.5 : 1.2,
      fillColor: velColor(p.v_los_mm_yr), fillOpacity: 0.9,
    }).bindTooltip(`${p.id}: ${p.v_los_mm_yr} mm/a (${p.sector})`);
    mk.on("click", () => { state.selectedPsId = p.id; renderMap(pts); renderSelectedPsChart(pts); });
    mk.addTo(mapLayer);
  });
  (state.current.simma_events || []).forEach(ev => {
    bounds.push([ev.lat, ev.lon]);
    L.circleMarker([ev.lat, ev.lon], { radius: 7, color: "#111827", weight: 2, fillColor: "#ffffff", fillOpacity: 0.95 })
      .bindTooltip(`SIMMA ${ev.id}: ${ev.type} (${ev.date})`).addTo(mapLayer);
  });
  if (bounds.length >= 2) mapObj.fitBounds(bounds, { padding: [26, 26], maxZoom: 15 });
}

function renderSelectedPsChart(pts) {
  const isDark = document.documentElement.getAttribute("data-theme") === "dark";
  const fg = isDark ? "#cbd5e1" : "#334155";
  const gridC = isDark ? "#2a3446" : "#e2e8f0";
  const pt = pts.find(p => p.id === state.selectedPsId) || pts[0];
  if (!pt) return;

  $("tsTitle").textContent = `Serie Multitemporal ${pt.id} — ${pt.sector}`;
  $("psMetaBox").innerHTML = `
    <div class="sum-item"><span>v_LOS / Coherencia</span><strong>${pt.v_los_mm_yr} mm/a · γ=${pt.coherence}</strong></div>
    <div class="sum-item"><span>2D v_Up / v_EW</span><strong>${pt.v_up_mm_yr} / ${pt.v_ew_mm_yr} mm/a</strong></div>
    <div class="sum-item"><span>Estacional / R²</span><strong>±${pt.seasonal_amp_mm} mm · R²=${pt.r2}</strong></div>
  `;
  getChart("chPsTime").setOption({
    backgroundColor: "transparent", tooltip: { trigger: "axis" },
    legend: { top: 2, textStyle: { color: fg } },
    grid: { left: 48, right: 16, top: 32, bottom: 34 },
    xAxis: { type: "category", data: pt.dates, axisLabel: { color: fg, fontSize: 10 } },
    yAxis: { type: "value", name: "d_LOS (mm)", axisLabel: { color: fg }, splitLine: { lineStyle: { color: gridC } } },
    series: [
      { name: "Observado Sentinel-1", type: "scatter", symbolSize: 7, itemStyle: { color: "#1e3a5f" }, data: pt.d_los_mm },
      { name: "Ajuste Lineal + Estacional", type: "line", showSymbol: false, smooth: true, lineStyle: { width: 2.5, color: "#be123c" }, data: pt.fitted_mm },
    ],
  }, true);
}

function renderDecompAndHotspots(insar) {
  const isDark = document.documentElement.getAttribute("data-theme") === "dark";
  const fg = isDark ? "#cbd5e1" : "#334155";
  const gridC = isDark ? "#2a3446" : "#e2e8f0";
  const pts = (insar.points || []).filter(p => p.accepted);

  getChart("chDecomp2D").setOption({
    backgroundColor: "transparent",
    tooltip: { formatter: (p) => `<strong>${p.data[2]}</strong> (${p.data[3]})<br/>v_EW: ${p.data[0]} mm/a<br/>v_Up: ${p.data[1]} mm/a` },
    grid: { left: 52, right: 20, top: 24, bottom: 42 },
    xAxis: { type: "value", name: "v_EW Este-Oeste (mm/año)", nameLocation: "middle", nameGap: 25, axisLabel: { color: fg }, splitLine: { lineStyle: { color: gridC } } },
    yAxis: { type: "value", name: "v_Up Vertical (mm/año)", axisLabel: { color: fg }, splitLine: { lineStyle: { color: gridC } } },
    series: [{
      type: "scatter", symbolSize: 10,
      data: pts.map(p => ({ value: [p.v_ew_mm_yr, p.v_up_mm_yr, p.id, p.sector], itemStyle: { color: velColor(p.v_los_mm_yr) } })),
    }],
  }, true);

  document.querySelector("#hotspotsTable tbody").innerHTML = (insar.hotspots || []).map(h => `
    <tr>
      <td style="text-align:left"><strong>${h.sector}</strong></td><td>${h.n_points}</td>
      <td><strong>${h.peak_v_los_mm_yr}</strong></td><td>${h.mean_v_up_mm_yr}</td><td>${h.mean_v_ew_mm_yr}</td>
      <td>${h.mean_acc_mm_yr2}</td>
      <td><span class="${Math.abs(h.peak_v_los_mm_yr)>=25?'badge-crit':'badge-warn'}">${h.severity}</span></td>
    </tr>
  `).join("") || "<tr><td colspan='7'>Sin focos activos sobre el umbral configurado.</td></tr>";
}

function renderSusceptibility(susc) {
  const isDark = document.documentElement.getAttribute("data-theme") === "dark";
  const fg = isDark ? "#cbd5e1" : "#334155";
  const gridC = isDark ? "#2a3446" : "#e2e8f0";
  const ws = (susc.ahp || {}).weights || [];

  getChart("ahpChart").setOption({
    backgroundColor: "transparent", tooltip: { trigger: "axis" },
    grid: { left: 130, right: 24, top: 18, bottom: 32 },
    xAxis: { type: "value", name: "Peso AHP (%)", axisLabel: { color: fg }, splitLine: { lineStyle: { color: gridC } } },
    yAxis: { type: "category", data: ws.map(w => w.factor), axisLabel: { color: fg, fontSize: 11 } },
    series: [{ type: "bar", barMaxWidth: 22, itemStyle: { color: "#be123c" }, label: { show: true, position: "right", formatter: "{c}%", color: fg }, data: ws.map(w => w.pct) }],
  }, true);

  const meta = susc.grid_meta || { nx: 16, ny: 14 };
  const cells = susc.grid || [];
  const hmData = [];
  cells.forEach((c, idx) => { hmData.push([idx % meta.nx, Math.floor(idx / meta.nx), c.score]); });
  getChart("chSuscGrid").setOption({
    backgroundColor: "transparent", tooltip: { formatter: (p) => `Susceptibilidad: <strong>${p.data[2]}</strong>` },
    grid: { left: 36, right: 56, top: 16, bottom: 32 },
    xAxis: { type: "category", data: Array.from({ length: meta.nx }, (_, i) => i + 1), axisLabel: { color: fg } },
    yAxis: { type: "category", data: Array.from({ length: meta.ny }, (_, i) => i + 1), axisLabel: { color: fg } },
    visualMap: { min: 0.15, max: 0.85, calculable: true, orient: "vertical", right: 2, top: "center", inRange: { color: ["#fef3c7", "#f59e0b", "#ea580c", "#991b1b"] }, textStyle: { color: fg } },
    series: [{ type: "heatmap", data: hmData }],
  }, true);
}

function renderRocAndSimma(susc) {
  const isDark = document.documentElement.getAttribute("data-theme") === "dark";
  const fg = isDark ? "#cbd5e1" : "#334155";
  const gridC = isDark ? "#2a3446" : "#e2e8f0";
  const roc = susc.roc || { auc: 0.5, curve: [] };

  getChart("chRoc").setOption({
    backgroundColor: "transparent", tooltip: { trigger: "axis" },
    legend: { top: 4, textStyle: { color: fg } },
    grid: { left: 52, right: 20, top: 36, bottom: 42 },
    xAxis: { type: "value", min: 0, max: 1, name: "Falsos Positivos (FPR)", nameLocation: "middle", nameGap: 25, axisLabel: { color: fg }, splitLine: { lineStyle: { color: gridC } } },
    yAxis: { type: "value", min: 0, max: 1, name: "Verdaderos Positivos (TPR)", axisLabel: { color: fg }, splitLine: { lineStyle: { color: gridC } } },
    series: [
      { name: `Modelo SGC + InSAR (AUC = ${roc.auc})`, type: "line", smooth: false, areaStyle: { opacity: 0.14 }, lineStyle: { width: 2.6, color: "#be123c" }, data: (roc.curve || []).map(p => [p.fpr, p.tpr]) },
      { name: "Referencia Azar (0.50)", type: "line", showSymbol: false, lineStyle: { type: "dashed", color: "#94a3b8" }, data: [[0, 0], [1, 1]] },
    ],
  }, true);

  document.querySelector("#simmaTable tbody").innerHTML = (state.current.simma_events || []).map(ev => `
    <tr><td><strong>${ev.id}</strong></td><td>${ev.date}</td><td style="text-align:left">${ev.type}</td><td>${ev.lat}</td><td>${ev.lon}</td></tr>
  `).join("");
}

function renderRiskMatrix(susc) {
  document.querySelector("#riskTable tbody").innerHTML = (susc.risk_matrix || []).map(r => {
    const cls = r.risk_level.includes("Alto") ? "badge-crit" : (r.risk_level === "Medio" ? "badge-warn" : "badge-ok");
    return `
      <tr>
        <td style="text-align:left"><strong>${r.sector}</strong></td>
        <td style="text-align:left">${r.exposure}</td><td>${r.area_ha}</td><td>${r.peak_v_los_mm_yr}</td>
        <td>${r.hazard_class} (${r.hazard_score})</td><td>${r.vulnerability}</td>
        <td><strong>${r.risk_index}</strong></td><td><span class="${cls}">${r.risk_level}</span></td>
        <td style="text-align:left">${r.recommendation}</td>
      </tr>
    `;
  }).join("");
}

function exportFile(fmt, tplOverride) {
  closeMenus();
  if (!state.current) return;
  const tpl = tplOverride || $("repTpl").value;
  const qs = fmt === "pdf" ? `?template=${encodeURIComponent(tpl)}` : "";
  window.location.href = `/api/areas/${state.current.id}/export/${fmt}${qs}`;
}
function refreshPreview() {
  if (!state.current) return;
  const tpl = $("repTpl").value;
  $("pdfFrame").src = `/api/areas/${state.current.id}/export/pdf?template=${encodeURIComponent(tpl)}&inline=1&t=${Date.now()}`;
}
async function saveAndPreview() { await saveAndAnalyze(); refreshPreview(); }

window.addEventListener("resize", () => Object.values(charts).forEach(ch => ch && ch.resize()));
window.addEventListener("DOMContentLoaded", boot);

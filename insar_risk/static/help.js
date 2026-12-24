/* Centro de Ayuda y QA — Benchline InSAR & Risk */

function openHelp(tab = "guide") {
  document.getElementById("helpModal").classList.add("open");
  showHelpTab(tab);
}
function closeHelp() {
  document.getElementById("helpModal").classList.remove("open");
}

async function showHelpTab(tab) {
  document.querySelectorAll(".m-tab").forEach((b, i) => {
    b.classList.toggle("active", (i === 0 && tab === "guide") || (i === 1 && tab === "qa") || (i === 2 && tab === "shortcuts"));
  });
  const body = document.getElementById("helpBody");
  if (tab === "guide") {
    body.innerHTML = `
      <h4>1. Interferometría Sentinel-1 (SBAS / PSI) y Descomposición 2D</h4>
      <ul>
        <li><strong>Ajuste Cinemático Multitemporal:</strong> d<sub>LOS</sub>(t) = c<sub>0</sub> + v·t + ½a·t² + A·cos(2πt) + B·sin(2πt), separando velocidad lineal, aceleración y deformación estacional hidroclimática.</li>
        <li><strong>Descomposición 2D Ascendente + Descendente:</strong> Invierte el sistema 2×2 con ángulos de incidencia (θ) y rumbo orbital (α) para aislar la componente vertical (v<sub>Up</sub>, subsidencia) y horizontal Este-Oeste (v<sub>EW</sub>, deslizamiento de ladera).</li>
      </ul>
      <h4>2. Zonificación de Susceptibilidad y Riesgo SGC / Decreto 1077</h4>
      <ul>
        <li><strong>AHP (Saaty 1980):</strong> Ponderación multicriterio por autovector principal verificando Razón de Consistencia CR &lt; 0.10.</li>
        <li><strong>Mora-Vahrson + Validación SIMMA:</strong> Integración de factores intrínsecos y disparos sísmicos/lluvia validada mediante curva ROC-AUC contra eventos históricos SIMMA.</li>
        <li><strong>Interoperabilidad SIG:</strong> Exportación directa a GeoJSON (QGIS/ArcGIS), KML (Google Earth), Excel formulado y PDF corporativo.</li>
      </ul>
    `;
  } else if (tab === "qa") {
    body.innerHTML = "<p>Ejecutando verificación analítica SAR 2D / SBAS / AHP / ROC-AUC...</p>";
    const r = await fetch("/api/benchmarks/verify");
    const d = await r.json();
    const rows = d.benchmarks.map(b => `
      <tr>
        <td><strong>${b.id}</strong></td><td>${b.case}</td><td><code>${b.ref}</code></td><td><code>${b.calc}</code></td>
        <td><span class="${b.pass ? 'badge-ok' : 'badge-crit'}">${b.pass ? 'APROBADO' : 'FALLO'}</span></td>
      </tr>`).join("");
    body.innerHTML = `
      <p><strong>Estado Global QA:</strong> <span class="${d.all_passed ? 'badge-ok' : 'badge-crit'}">${d.all_passed ? '4 / 4 CASOS APROBADOS' : 'REVISAR'}</span></p>
      <table class="data-table"><thead><tr><th>Código</th><th>Caso Analítico</th><th>Referencia</th><th>Calculado</th><th>Estado</th></tr></thead><tbody>${rows}</tbody></table>
    `;
  } else {
    body.innerHTML = `
      <table class="data-table"><thead><tr><th>Atajo</th><th>Acción</th></tr></thead><tbody>
        <tr><td><code>Ctrl + S</code> / <code>F5</code></td><td>Reprocesar stack Sentinel-1 y modelo SGC</td></tr>
        <tr><td><code>Ctrl + P</code></td><td>Actualizar vista previa del Informe PDF</td></tr>
        <tr><td><code>Ctrl + D</code></td><td>Alternar tema Claro / Oscuro</td></tr>
        <tr><td><code>Alt + 1 .. Alt + 6</code></td><td>Navegar entre Mapa PS, 2D, Susceptibilidad, ROC-AUC, Riesgo 1077 e Informe</td></tr>
        <tr><td><code>F1</code> / <code>Esc</code></td><td>Abrir / cerrar Ayuda y menús</td></tr>
      </tbody></table>
    `;
  }
}

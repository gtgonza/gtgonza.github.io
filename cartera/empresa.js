const fmt = (v, d=0) => v==null || Number.isNaN(v) ? "—" : Number(v).toLocaleString("es-CL", {maximumFractionDigits:d, minimumFractionDigits:d});
const money = v => v==null ? "—" : "$" + fmt(v, Math.abs(v)>=100 ? 0 : 2);
const pct = v => v==null ? "—" : fmt(v*100, 1) + "%";
const num = v => v==null ? "sin dato" : fmt(v, 2);

function clock(){
  const el = document.getElementById("clock");
  const tick = () => {
    const t = new Intl.DateTimeFormat("es-CL",{timeZone:"America/Santiago",hour:"2-digit",minute:"2-digit",second:"2-digit",hour12:false}).format(new Date());
    el.textContent = "Santiago · " + t;
  };
  tick(); setInterval(tick, 1000);
}

function drawChart(canvas, dates, close){
  if(!canvas || !dates || !dates.length) return;
  const ctx = canvas.getContext("2d");
  const w = canvas.width = canvas.clientWidth * 2;
  const h = canvas.height = 440;
  ctx.clearRect(0,0,w,h);
  const min = Math.min(...close), max = Math.max(...close);
  ctx.strokeStyle = "#17150F";
  ctx.lineWidth = 2;
  ctx.beginPath();
  close.forEach((v,i) => {
    const x = (i/(close.length-1||1))*(w-20)+10;
    const y = h-20 - ((v-min)/(max-min||1))*(h-40);
    if(i===0) ctx.moveTo(x,y); else ctx.lineTo(x,y);
  });
  ctx.stroke();
}

function metric(title, value, meaning, good){
  return `<div class="metric"><b>${title}: ${value}</b><p>${meaning}</p><p class="muted">${good}</p></div>`;
}

async function main(){
  clock();
  const ticker = new URLSearchParams(location.search).get("t");
  if(!ticker){
    document.getElementById("content").innerHTML = "<p>Falta el nemotécnico.</p>";
    return;
  }
  const res = await fetch("data/stocks/" + encodeURIComponent(ticker) + ".json", {cache:"no-store"});
  if(!res.ok){
    document.getElementById("content").innerHTML = "<p>No hay ficha para " + ticker + ".</p>";
    return;
  }
  const s = await res.json();
  const m = s.metrics || {};
  const v = s.screen || {};
  const buy = v.verdict === "COMPRAR";
  const quality = v.passes_quality ?? v.passes_filters;
  let html = `<p class="label">${s.ticker} · ${s.sector || ""}</p>`;
  html += `<div class="badge ${buy?"buy":""}">${v.verdict || "Sin veredicto"}</div>`;
  if(v.casi) html += `<span class="badge mini">Casi</span>`;
  html += `<h1>${s.name}</h1>`;
  html += `<div class="prices">
    <div><span>Precio actual</span><strong>${money(m.price)}</strong></div>
    ${quality ? `<div><span>Precio máximo de compra</span><strong>${money(v.max_entry_price)}</strong></div>
    <div><span>Actual vs máximo</span><strong>${v.price_vs_max==null?"—":pct(v.price_vs_max)}</strong></div>` : ""}
  </div>`;
  html += `<p class="lead">${v.sentence || ""}</p>`;
  if(quality){
    html += `<p class="help">El precio máximo sale de exigir 7% de renta sobre el dividendo normalizado (${money(m.dps_norm)}) y restar 15% de margen. Si el precio actual supera ese máximo, se espera.</p>`;
  }
  if(v.casi){
    html += `<p class="help"><b>Casi.</b> ${(v.reasons_casi||[])[0] || "Un filtro de calidad quedó a menos de 10% del umbral."} Se muestra aparte para no confundirlo con un pase limpio.</p>`;
  }
  html += `<p class="meta">Último precio: ${s.last_price_date || (s.prices||{}).last_date || "sin fecha"} · Último EEFF usado: ${s.last_eeff_date || (s.metrics||{}).last_eeff_date || "sin dato"}</p>`;
  html += `<p class="disclaimer">Herramienta de análisis, no es consejo de inversión. Última actualización de esta ficha: ${s.updated_at || "sin fecha"}.</p>`;

  html += `<section class="section"><h2>Calidad y precio</h2>`;
  html += `<p class="help">Calidad decide si la empresa puede quedarse 30 años. Precio decide si hoy es entrada. Un filtro eximido no se salta: se reemplaza por un sustituto del sector.</p>`;
  (v.checks||[]).forEach(c => {
    const label = c.status === "casi" ? "Casi" : c.status === "pass" ? "Pasa" : "No pasa";
    html += `<div class="check"><b>${c.group === "price" ? "Precio" : "Calidad"} · ${c.name}: ${label}</b><p>${c.detail}</p>`;
    if(c.exempted) html += `<p class="muted">Eximido: ${c.exempted}. Sustituto: ${c.substitute || ""}</p>`;
    html += `</div>`;
  });
  html += `</section>`;

  html += `<section class="section analysis"><h2>Análisis del negocio</h2><div id="analisis"><p class="muted">Cargando análisis…</p></div></section>`;

  html += `<section class="section"><h2>Precio</h2><p class="help">El gráfico muestra el precio de cierre. Sirve para ver ciclos, no para anticipar el próximo movimiento.</p><canvas class="chart" id="chart"></canvas></section>`;

  html += `<section class="section"><details open><summary>Las cifras que importan</summary>`;
  html += metric("Dividendo normalizado", money(m.dps_norm), "Es el menor entre el último año y la mediana de tres años, sin pagos eventuales. Un tenedor de 30 años vive de este flujo, no de un año excepcional.", "Conviene que sea estable y creciente.");
  html += metric("Rentabilidad normalizada", pct(m.yield_norm), "Dividendo normalizado dividido por el precio de hoy. Dice cuánta renta compra cada peso invertido.", "El filtro pide cerca de 6% o más.");
  html += metric("Crecimiento real del dividendo", pct((m.dividend_cagr||{}).real), "Mide si el dividendo le ganó a la UF. En 30 años, un dividendo que no crece en UF pierde poder de compra.", "Cero o positivo es lo mínimo razonable.");
  html += metric("ROE", pct(m.roe), "Utilidad sobre patrimonio. Indica si el negocio rinde sobre el capital de los accionistas.", "Sobre 15% es la vara por defecto.");
  html += metric("P/U", m.pe==null?"sin dato":fmt(m.pe,1)+"x", "Precio dividido por utilidad por acción. Un P/U alto exige mucho crecimiento futuro.", "Idealmente bajo 12x.");
  html += metric("P/B", m.pb==null?"sin dato":fmt(m.pb,2)+"x", "Precio dividido por valor libro por acción. Compara lo que se paga con el patrimonio contable.", "Más bajo no siempre es mejor: un banco caro puede ser de alta calidad.");
  html += metric("EV/EBITDA", m.ev_ebitda==null?"no aplica o sin dato":fmt(m.ev_ebitda,1)+"x", "Valor empresa sobre EBITDA. En bancos, AFP y holdings no se usa.", "Sirve para comparar precio contra la caja operativa, no como única vara.");
  html += metric("Deuda neta / EBITDA", m.net_debt_ebitda==null?"no aplica o sin dato":fmt(m.net_debt_ebitda,2)+"x", "Años de EBITDA necesarios para pagar la deuda neta. En bancos, AFP y holdings no se usa.", "2x o menos; bajo cero es caja neta; sobre 4x se descarta.");
  html += metric("Cobertura del dividendo", m.fcf_cover==null?"sin dato":fmt(m.fcf_cover,2)+"x", "Flujo libre dividido por dividendos pagados. Si es menor que 1, el reparto no sale de la caja del año.", "Al menos 1,2x.");
  html += metric("Payout", pct(m.payout), "Parte de la utilidad que se reparte. Muy bajo puede significar que el dividendo no es prioridad; muy alto, que no queda colchón.", "Entre 40% y 80%.");
  html += metric("Liquidez", m.liquidity && m.liquidity.median_volume_20d!=null ? fmt(m.liquidity.median_volume_20d,0)+" acciones" : "sin dato", "Volumen mediano de las últimas 20 ruedas. Solo informa: una acción ilíquida puede ser buena, pero cuesta más entrar o salir.", "No es un filtro.");
  html += `</details></section>`;

  html += `<section class="section"><details><summary>Dividendos por año</summary>`;
  (s.dividends && s.dividends.annual || []).slice().reverse().forEach(row => {
    html += `<p>${row.year}: ordinario ${money(row.dps_ordinary)}` + (row.dps_eventual ? ` · eventual o sospechoso ${money(row.dps_eventual)}` : "") + `</p>`;
  });
  html += `</details></section>`;

  html += `<section class="section"><details><summary>Estados financieros resumidos</summary><p class="help">Fuente: ${(s.financials||{}).source || "sin fuente"}. Si falta un año, se muestra como faltante; no se inventa.</p>`;
  (s.history||[]).slice().reverse().forEach(row => {
    html += `<p>${row.year}: ingresos ${num(row.revenue)} · EBITDA ${num(row.ebitda)} · utilidad ${num(row.net_income)} · FCF ${num(row.fcf)} · deuda neta ${num(row.net_debt)} · patrimonio ${num(row.equity)} · P/U ${row.pe==null?"sin dato":fmt(row.pe,1)}</p>`;
  });
  html += `</details></section>`;

  if(s.yield_on_cost){
    html += `<section class="section"><details><summary>Ilustración de renta sobre costo a 30 años</summary><p class="help">${s.yield_on_cost.note}</p><p>Si el dividendo creciera ${pct(s.yield_on_cost.assumed_nominal_cagr)} nominal al año, en 30 años la renta sobre el precio de hoy sería ${pct(s.yield_on_cost.yield_on_cost_30y)}.</p></details></section>`;
  }

  html += `<section class="section"><details><summary>Límites de cartera</summary><p class="help">Como referencia: máximo 10% en una empresa, 5% si es muy ilíquida, 20% por sector, y evitar duplicar matriz y filial (por ejemplo AGUAS-A con IAM, o ILC con Habitat).</p></details></section>`;

  document.getElementById("content").innerHTML = html;
  drawChart(document.getElementById("chart"), (s.prices||{}).dates, (s.prices||{}).close);
  renderAnalisis(ticker);
}

function escapeHtml(text){
  return String(text).replace(/[&<>"]/g, ch => ({"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;"}[ch]));
}

function renderMarkdown(md){
  const body = md.replace(/^---[\s\S]*?---\s*/, "");
  return body.split(/\n/).map(line => {
    if(line.startsWith("## ")) return `<h3>${escapeHtml(line.slice(3))}</h3>`;
    if(line.startsWith("# ")) return "";
    if(!line.trim()) return "";
    return `<p>${escapeHtml(line)}</p>`;
  }).join("");
}

async function renderAnalisis(ticker){
  const box = document.getElementById("analisis");
  if(!box) return;
  const res = await fetch("analisis/" + encodeURIComponent(ticker) + ".md", {cache:"no-store"});
  if(!res.ok){
    box.innerHTML = `<p class="help"><b>Análisis pendiente.</b> Todavía no hay un archivo en cartera/analisis/${escapeHtml(ticker)}.md. Cuando exista, aquí aparecerán el modelo de negocio, el foso, la regulación, el controlador, los dividendos, los riesgos a 30 años y qué monitorear.</p>`;
    return;
  }
  const md = await res.text();
  const seed = /estado:\s*semilla/.test(md);
  box.innerHTML = (seed ? `<p class="help"><b>Análisis parcial.</b> Hay una nota inicial. El análisis completo, con las nueve secciones, todavía no está cerrado.</p>` : "") + renderMarkdown(md);
}
main().catch(err => {
  document.getElementById("content").innerHTML = "<p>No se pudo cargar la ficha.</p>";
  console.error(err);
});

const fmt = (v, d=0) => v==null || Number.isNaN(v) ? "—" : Number(v).toLocaleString("es-CL", {maximumFractionDigits:d, minimumFractionDigits:d});
const money = v => v==null ? "—" : "$" + fmt(v, v>=100 ? 0 : 2);
const pct = v => v==null ? "—" : fmt(v*100, 1) + "%";

function clock(){
  const el = document.getElementById("clock");
  const tick = () => {
    const t = new Intl.DateTimeFormat("es-CL",{timeZone:"America/Santiago",hour:"2-digit",minute:"2-digit",second:"2-digit",hour12:false}).format(new Date());
    el.textContent = "Santiago · " + t;
  };
  tick(); setInterval(tick, 1000);
}

function analysisBadge(s, index){
  const row = (index || {})[s.ticker];
  if (row && row.completo) return `<span class="badge mini">Análisis listo</span>`;
  return "";
}

function oppCard(s, index){
  return `<article class="opp">
    <div class="badge buy">COMPRAR</div>${s.casi ? `<span class="badge mini">Casi</span>` : ""}${analysisBadge(s, index)}
    <h3>${s.name} · ${s.ticker}</h3>
    <div class="prices">
      <div><span>Precio máximo de compra</span><strong>${money(s.max_entry_price)}</strong></div>
      <div><span>Precio actual</span><strong>${money(s.price)}</strong></div>
      <div><span>Diferencia vs máximo</span><strong>${s.price_vs_max==null?"—":pct(s.price_vs_max)}</strong></div>
    </div>
    <p class="why">${s.sentence}</p>
    <a class="more" href="empresa.html?t=${encodeURIComponent(s.ticker)}">Ver por qué</a>
  </article>`;
}

function row(s, index){
  const gap = s.price_vs_max==null ? "" : ` · ${s.price_vs_max>0?"sobre":"bajo"} el máximo ${pct(Math.abs(s.price_vs_max))}`;
  const extra = s.passes_quality
    ? `Precio máximo de compra: ${money(s.max_entry_price)} · Precio actual: ${money(s.price)}${gap}${s.casi ? " · Casi en un filtro de calidad" : ""}`
    : (s.sentence || "");
  return `<a class="row" href="empresa.html?t=${encodeURIComponent(s.ticker)}">
    <div>
      <small>${s.verdict}${s.casi ? " · casi" : ""} · ${s.sector || ""}${analysisBadge(s, index) ? " · análisis listo" : ""}</small>
      <h3>${s.name}</h3>
      <p>${extra}</p>
    </div>
    <div>
      <small>${s.ticker}</small>
      <p>Dividendo normalizado ${money(s.dps_norm)} · renta ${pct(s.yield_norm)}</p>
    </div>
  </a>`;
}

async function main(){
  clock();
  const res = await fetch("data/snapshot.json", {cache:"no-store"});
  if(!res.ok){
    document.getElementById("content").innerHTML = "<p>Todavía no hay datos. El trabajo diario de actualización aún no ha corrido.</p>";
    return;
  }
  const data = await res.json();
  let analysisIndex = {};
  try { analysisIndex = await fetch("analisis/index.json", {cache:"no-store"}).then(r => r.ok ? r.json() : {}); } catch (_) {}
  const meta = data.meta || {};
  document.getElementById("updated").textContent = "Última actualización: " + (meta.updated_at_santiago || meta.updated_at || "sin fecha");
  const stocks = data.stocks || [];
  const buy = stocks.filter(s => s.verdict === "COMPRAR");
  const watch = stocks.filter(s => s.verdict === "En seguimiento");
  const no = stocks.filter(s => s.verdict === "No calza");
  let html = "";
  html += `<section class="section"><h2>${buy.length ? "Hay oportunidad" : "Hoy no hay precio de compra"}</h2>`;
  html += `<p class="help">COMPRAR significa que la empresa pasa los filtros de calidad y de precio, y que el precio actual es menor o igual al máximo. Ese máximo exige 7% de renta sobre el dividendo normalizado y deja 15% de margen adicional. Un solo “casi”, a menos de 10% del umbral, se muestra y no tumba la calidad.</p>`;
  html += buy.length ? buy.map(s => oppCard(s, analysisIndex)).join("") : `<p class="muted">Ninguna empresa que pasa la calidad está hoy bajo su precio máximo.</p>`;
  html += `</section>`;
  html += `<section class="section"><h2>En seguimiento</h2><p class="help">Pasan la calidad, pero el precio, la renta o el P/U de hoy no alcanzan la entrada. Se muestra el máximo de compra y cuánto falta. Se espera; no se vende.</p><div class="list">${watch.map(s => row(s, analysisIndex)).join("") || "<p class='muted'>Nadie en seguimiento.</p>"}</div></section>`;
  html += `<section class="section"><details><summary>Ver las que no calzan (${no.length})</summary><p class="help">No cumplen los filtros de calidad, o fueron dejadas fuera a propósito, como una concesión por vencer o una situación especial.</p><div class="list">${no.map(s => row(s, analysisIndex)).join("")}</div></details></section>`;
  html += `<section class="section"><details><summary>Metodología</summary>
    <p>Cada día hábil, después del cierre, el proceso baja precios. Luego revisa si la CMF publicó estados financieros nuevos o si hubo dividendos nuevos. Solo esas empresas vuelven a extraer fundamentos y recalculan ROE, deuda neta / EBITDA, flujo libre, cobertura, payout, dividendo normalizado, precio máximo y si pasan el filtro. El resto queda en caché.</p>
    <p>Para todas las empresas se recalcula lo que depende del precio de hoy: rentabilidad, P/U, P/B, EV/EBITDA, precio versus máximo de compra y el veredicto COMPRAR, En seguimiento o No calza. El repositorio solo se actualiza si algo cambió.</p>
    <p>El dividendo normalizado es el menor entre el último año y la mediana de tres años, después de apartar pagos eventuales o datos sospechosos. El precio máximo exige 7% de renta sobre ese dividendo y deja 15% de margen adicional.</p>
    <p>La calidad mira deuda, flujo libre, cobertura, ROE, payout y crecimiento real del dividendo. El precio mira renta mínima de 6%, P/U bajo 12 y precio versus máximo de compra. No calza es fallar calidad. En seguimiento es pasar calidad y no alcanzar el precio de entrada.</p>
    <p>En empresas operativas la deuda se mide como deuda neta / EBITDA de 2 veces o menos. Un banco usa patrimonio / activos de al menos 7%, utilidad positiva en 4 de 5 años y dividendo cubierto por la utilidad. Una AFP usa deuda / patrimonio de 10% o menos, utilidad sin encaje y dividendo cubierto por comisiones. Un holding usa deuda neta / patrimonio de 0,5 veces o menos. La ficha dice qué filtro se eximió y qué sustituto se usó.</p>
    <p>Un solo filtro de calidad puede quedar en “casi” si está a menos de 10% del umbral. Dos casi, o un casi junto a un fallo, dejan la empresa en No calza. La liquidez se muestra, pero no elimina a nadie. COMPRAR no es una orden: es una herramienta de análisis, no consejo de inversión.</p>
  </details></section>`;
  document.getElementById("content").innerHTML = html;
}
main().catch(err => {
  document.getElementById("content").innerHTML = "<p>No se pudieron leer los datos de la cartera.</p>";
  console.error(err);
});

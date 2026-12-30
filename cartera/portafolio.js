const fmt = (v, d=0) => v==null || Number.isNaN(v) ? "—" : Number(v).toLocaleString("es-CL", {maximumFractionDigits:d, minimumFractionDigits:d});
const money = v => v==null ? "—" : "$" + fmt(v, Math.abs(v)>=100 ? 0 : 2);
const pct = v => v==null ? "—" : fmt(v*100, 1) + "%";

function clock(){
  const el = document.getElementById("clock");
  const tick = () => {
    const t = new Intl.DateTimeFormat("es-CL",{timeZone:"America/Santiago",hour:"2-digit",minute:"2-digit",second:"2-digit",hour12:false}).format(new Date());
    el.textContent = "Santiago · " + t;
  };
  tick(); setInterval(tick, 1000);
}

function xirr(flows){
  if (flows.length < 2) return null;
  let r = 0.1;
  for (let n=0; n<50; n++){
    let f=0, df=0;
    const t0 = flows[0].t;
    for (const cf of flows){
      const y = (cf.t - t0) / 365.25;
      const den = Math.pow(1+r, y);
      f += cf.v / den;
      df += -y * cf.v / (den * (1+r));
    }
    if (Math.abs(df) < 1e-12) break;
    const next = r - f/df;
    if (!Number.isFinite(next)) return null;
    if (Math.abs(next-r) < 1e-7) return next;
    r = next;
  }
  return Number.isFinite(r) ? r : null;
}

function sharesOn(txs, ticker, date){
  let q = 0;
  for (const tx of txs.filter(t => t.ticker===ticker && t.date<=date).sort((a,b)=>a.date.localeCompare(b.date))){
    q += tx.side === "sell" ? -Number(tx.qty) : Number(tx.qty);
  }
  return q;
}

function buildHoldings(txs, divs, prices, limits){
  const by = {};
  const ordered = [...txs].sort((a,b)=>a.date.localeCompare(b.date) || (a.side==="buy"?-1:1));
  for (const tx of ordered){
    const h = by[tx.ticker] || {ticker:tx.ticker, qty:0, cost:0, invested:0, proceeds:0};
    const qty = Number(tx.qty), px = Number(tx.price), fee = Number(tx.commission||0);
    if (tx.side === "sell"){
      const avg = h.qty ? h.cost / h.qty : 0;
      h.qty -= qty;
      h.cost -= avg * qty;
      h.proceeds += qty * px - fee;
    } else {
      h.qty += qty;
      h.cost += qty * px + fee;
      h.invested += qty * px + fee;
    }
    by[tx.ticker] = h;
  }
  const holdings = Object.values(by).filter(h => h.qty > 1e-8);
  let total = 0;
  for (const h of holdings){
    const meta = prices[h.ticker] || {};
    h.name = meta.name || h.ticker;
    h.sector = meta.sector || "Sin sector";
    h.illiquid = !!meta.illiquid;
    h.price = meta.price;
    h.avg = h.qty ? h.cost / h.qty : null;
    h.value = h.price!=null ? h.qty * h.price : null;
    h.divs = divs.filter(d => d.ticker===h.ticker).reduce((s,d)=>s+Number(d.amount||0),0);
    h.upl = h.value!=null && h.cost ? (h.value - h.cost) / h.cost : null;
    h.totalRet = h.cost ? ((h.value||0) + h.divs + h.proceeds - h.invested) / h.invested : null;
    h.yoc = h.avg && meta.dps_norm ? meta.dps_norm / h.avg : null;
    total += h.value || 0;
  }
  for (const h of holdings) h.weight = total ? (h.value||0)/total : null;
  const sectors = {};
  for (const h of holdings) sectors[h.sector] = (sectors[h.sector]||0) + (h.value||0);
  const alerts = [];
  for (const h of holdings){
    const cap = h.illiquid ? limits.max_weight_illiquid : limits.max_weight_company;
    if (h.weight!=null && h.weight > cap) alerts.push(`${h.ticker} pesa ${pct(h.weight)}, sobre el límite de ${pct(cap)}.`);
  }
  for (const [sec, val] of Object.entries(sectors)){
    const w = total ? val/total : 0;
    if (w > limits.max_weight_sector) alerts.push(`${sec} pesa ${pct(w)}, sobre el límite de ${pct(limits.max_weight_sector)}.`);
  }
  return {holdings, total, sectors, alerts};
}

async function loadMarket(){
  const snap = await fetch("data/snapshot.json", {cache:"no-store"}).then(r=>r.json());
  const map = {};
  for (const s of snap.stocks || []) map[s.ticker] = s;
  return {snap, map};
}

async function loadBook(){
  const { db, fsMod } = window.carteraFirebase;
  const uid = window.__carteraUser.uid;
  const txSnap = await fsMod.getDocs(fsMod.collection(db, "users", uid, "cartera_tx"));
  const divSnap = await fsMod.getDocs(fsMod.collection(db, "users", uid, "cartera_div"));
  return {
    txs: txSnap.docs.map(d => ({id:d.id, ...d.data()})),
    divs: divSnap.docs.map(d => ({id:d.id, ...d.data()})),
  };
}

async function saveTx(tx){
  const { db, fsMod } = window.carteraFirebase;
  const uid = window.__carteraUser.uid;
  await fsMod.addDoc(fsMod.collection(db, "users", uid, "cartera_tx"), tx);
}

async function saveDiv(row){
  const { db, fsMod } = window.carteraFirebase;
  const uid = window.__carteraUser.uid;
  await fsMod.addDoc(fsMod.collection(db, "users", uid, "cartera_div"), row);
}

async function suggestDividends(txs, existing){
  const tickers = [...new Set(txs.map(t => t.ticker))];
  const suggestions = [];
  for (const ticker of tickers){
    try{
      const stock = await fetch("data/stocks/" + encodeURIComponent(ticker) + ".json").then(r=>r.json());
      for (const year of stock.dividends?.annual || []){
        for (const pay of year.payments || []){
          const qty = sharesOn(txs, ticker, pay.date);
          if (qty <= 0) continue;
          const already = existing.some(d => d.ticker===ticker && d.date===pay.date);
          if (already) continue;
          suggestions.push({
            ticker, date: pay.date, qty, dps: pay.amount,
            amount: Math.round(qty * pay.amount),
            eventual: !!pay.eventual,
          });
        }
      }
    }catch(_){}
  }
  return suggestions.sort((a,b)=>b.date.localeCompare(a.date)).slice(0, 12);
}

function portfolioSeries(txs, divs, priceMaps){
  const dates = new Set();
  for (const m of Object.values(priceMaps)) (m.dates||[]).forEach(d => dates.add(d));
  const ordered = [...dates].sort();
  const points = [];
  for (const day of ordered){
    let value = 0;
    const tickers = [...new Set(txs.map(t=>t.ticker))];
    for (const ticker of tickers){
      const qty = sharesOn(txs, ticker, day);
      const pm = priceMaps[ticker];
      if (!pm || qty<=0) continue;
      let px = null;
      for (let i=0;i<pm.dates.length;i++) if (pm.dates[i] <= day) px = pm.close[i];
      if (px!=null) value += qty * px;
    }
    if (value>0) points.push({date:day, value});
  }
  return points.slice(-800);
}

function drawLine(canvas, points){
  if (!canvas || !points.length) return;
  const ctx = canvas.getContext("2d");
  const w = canvas.width = canvas.clientWidth * 2;
  const h = canvas.height = 440;
  const ys = points.map(p=>p.value);
  const min = Math.min(...ys), max = Math.max(...ys);
  ctx.clearRect(0,0,w,h);
  ctx.strokeStyle = "#17150F";
  ctx.lineWidth = 2;
  ctx.beginPath();
  points.forEach((p,i) => {
    const x = (i/(points.length-1||1))*(w-20)+10;
    const y = h-20 - ((p.value-min)/(max-min||1))*(h-40);
    if(i===0) ctx.moveTo(x,y); else ctx.lineTo(x,y);
  });
  ctx.stroke();
}

async function render(){
  const salir = document.getElementById("salir");
  if (salir) salir.onclick = () => window.carteraSignOut();
  const { snap, map } = await loadMarket();
  const book = await loadBook();
  const limits = snap.meta?.portfolio_limits || {max_weight_company:0.10, max_weight_illiquid:0.05, max_weight_sector:0.20};
  const built = buildHoldings(book.txs, book.divs, map, limits);
  const suggestions = await suggestDividends(book.txs, book.divs);

  const priceMaps = {};
  for (const h of built.holdings){
    try { priceMaps[h.ticker] = await fetch("data/stocks/"+encodeURIComponent(h.ticker)+".json").then(r=>r.json()).then(s=>s.prices); }
    catch(_){}
  }
  const series = portfolioSeries(book.txs, book.divs, priceMaps);
  const flows = [];
  for (const tx of book.txs){
    const v = Number(tx.qty)*Number(tx.price) + (tx.side==="buy"? Number(tx.commission||0) : -Number(tx.commission||0));
    flows.push({t: Date.parse(tx.date), v: tx.side==="sell" ? v : -v});
  }
  for (const d of book.divs) flows.push({t: Date.parse(d.date), v: Number(d.amount||0)});
  if (built.total) flows.push({t: Date.now(), v: built.total});
  flows.sort((a,b)=>a.t-b.t);
  const irr = xirr(flows);
  const divByYear = {};
  for (const d of book.divs){
    const y = String(d.date||"").slice(0,4);
    divByYear[y] = (divByYear[y]||0) + Number(d.amount||0);
  }

  const tickers = Object.keys(map).sort();
  let html = `<section class="section"><h2>Registrar una operación</h2>
    <p class="help">Una compra aumenta la cantidad y el costo. Una venta, poco frecuente en esta cartera, reduce la cantidad al costo promedio.</p>
    <form class="form" id="txForm">
      <label>Nemotécnico<select name="ticker">${tickers.map(t=>`<option>${t}</option>`).join("")}</select></label>
      <label>Tipo<select name="side"><option value="buy">Compra</option><option value="sell">Venta</option></select></label>
      <label>Fecha<input name="date" type="date" required></label>
      <label>Cantidad<input name="qty" type="number" min="0" step="any" required></label>
      <label>Precio<input name="price" type="number" min="0" step="any" required></label>
      <label>Comisión<input name="commission" type="number" min="0" step="any" value="0"></label>
      <label>Nota<input name="note" type="text"></label>
      <label>&nbsp;<button class="btn" type="submit">Guardar</button></label>
    </form></section>`;

  html += `<section class="section"><h2>Dividendos por confirmar</h2>
    <p class="help">Se sugieren con las acciones que tenía en la fecha de cada pago. Puede corregir el monto antes de guardar.</p>`;
  if (!suggestions.length) html += `<p class="muted">No hay pagos nuevos por confirmar.</p>`;
  suggestions.forEach((s,i) => {
    html += `<form class="form divForm" data-i="${i}">
      <label>Empresa<input value="${s.ticker}" disabled></label>
      <label>Fecha<input value="${s.date}" disabled></label>
      <label>Acciones<input value="${s.qty}" disabled></label>
      <label>Monto<input name="amount" type="number" step="any" value="${s.amount}"></label>
      <label>&nbsp;<button class="btn" type="submit">Confirmar</button></label>
    </form>`;
  });
  html += `</section>`;

  html += `<section class="section"><h2>Posiciones</h2>
    <div class="prices">
      <div><span>Valor de mercado</span><strong>${money(built.total)}</strong></div>
      <div><span>Retorno ponderado por plata</span><strong>${irr==null?"—":pct(irr)}</strong></div>
    </div>
    <p class="help">El retorno ponderado por plata (XIRR) responde: si toda la plata que entró y salió hubiera rentado a una sola tasa anual, ¿cuál sería? No es lo mismo que el alza del precio.</p>`;
  if (!built.holdings.length) html += `<p class="muted">Todavía no hay posiciones.</p>`;
  for (const h of built.holdings){
    html += `<a class="hold" href="holding.html?t=${encodeURIComponent(h.ticker)}">
      <div><small>${h.ticker} · ${h.sector}</small><h3>${h.name}</h3>
      <p>${fmt(h.qty,0)} acciones · costo promedio ${money(h.avg)} · peso ${pct(h.weight)}</p></div>
      <div><p>Valor ${money(h.value)} · P/L ${pct(h.upl)} · dividendos ${money(h.divs)} · retorno total ${pct(h.totalRet)} · renta sobre costo ${pct(h.yoc)}</p></div>
    </a>`;
  }
  html += `</section>`;

  html += `<section class="section"><h2>Límites</h2>
    <p class="help">Referencia: máximo 10% por empresa, 5% si es muy ilíquida y 20% por sector.</p>
    ${built.alerts.length ? built.alerts.map(a=>`<p class="warn">${a}</p>`).join("") : "<p>Ningún límite de peso está sobrepasado.</p>"}
    <p>${Object.entries(built.sectors).map(([s,v])=>`${s} ${pct(built.total? v/built.total : 0)}`).join(" · ") || "Sin sectores todavía."}</p>
  </section>`;

  html += `<section class="section"><h2>Valor en el tiempo</h2><p class="help">Usa las cantidades que tenía en cada fecha y el precio de cierre de ese día.</p><canvas class="chart" id="portChart"></canvas></section>`;
  html += `<section class="section"><h2>Dividendos cobrados por año</h2>`;
  const years = Object.keys(divByYear).sort();
  html += years.length ? years.map(y=>`<p>${y}: ${money(divByYear[y])}</p>`).join("") : `<p class="muted">Aún no hay dividendos confirmados.</p>`;
  html += `</section>`;
  html += `<p class="disclaimer">Herramienta de análisis, no es consejo de inversión.</p>`;

  document.getElementById("content").innerHTML = html;
  drawLine(document.getElementById("portChart"), series);

  document.getElementById("txForm").onsubmit = async (ev) => {
    ev.preventDefault();
    const fd = new FormData(ev.target);
    await saveTx({
      ticker: fd.get("ticker"),
      side: fd.get("side"),
      date: fd.get("date"),
      qty: Number(fd.get("qty")),
      price: Number(fd.get("price")),
      commission: Number(fd.get("commission")||0),
      note: fd.get("note") || "",
      created: new Date().toISOString(),
    });
    await render();
  };
  document.querySelectorAll(".divForm").forEach((form) => {
    form.onsubmit = async (ev) => {
      ev.preventDefault();
      const s = suggestions[Number(form.dataset.i)];
      const amount = Number(new FormData(form).get("amount"));
      await saveDiv({ticker:s.ticker, date:s.date, qty:s.qty, dps:s.dps, amount, eventual:s.eventual, confirmed:true});
      await render();
    };
  });
}

clock();
render().catch((err) => {
  document.getElementById("content").innerHTML = "<p>No se pudo leer el portafolio. Revise las reglas de Firestore y el dominio autorizado.</p>";
  console.error(err);
});

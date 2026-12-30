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

function drawChart(canvas, dates, close, buys){
  if(!canvas || !dates || !dates.length) return;
  const ctx = canvas.getContext("2d");
  const w = canvas.width = canvas.clientWidth * 2;
  const h = canvas.height = 440;
  const min = Math.min(...close), max = Math.max(...close);
  ctx.clearRect(0,0,w,h);
  ctx.strokeStyle = "#17150F";
  ctx.lineWidth = 2;
  ctx.beginPath();
  close.forEach((v,i) => {
    const x = (i/(close.length-1||1))*(w-20)+10;
    const y = h-20 - ((v-min)/(max-min||1))*(h-40);
    if(i===0) ctx.moveTo(x,y); else ctx.lineTo(x,y);
  });
  ctx.stroke();
  ctx.fillStyle = "#17150F";
  for (const b of buys){
    const i = dates.findIndex(d => d >= b.date);
    if (i < 0) continue;
    const x = (i/(close.length-1||1))*(w-20)+10;
    const y = h-20 - ((close[i]-min)/(max-min||1))*(h-40);
    ctx.beginPath(); ctx.arc(x,y,6,0,Math.PI*2); ctx.fill();
  }
}

async function main(){
  clock();
  const ticker = new URLSearchParams(location.search).get("t");
  const { db, fsMod } = window.carteraFirebase;
  const uid = window.__carteraUser.uid;
  const txSnap = await fsMod.getDocs(fsMod.collection(db, "users", uid, "cartera_tx"));
  const divSnap = await fsMod.getDocs(fsMod.collection(db, "users", uid, "cartera_div"));
  const txs = txSnap.docs.map(d => ({id:d.id, ...d.data()})).filter(t => t.ticker===ticker).sort((a,b)=>a.date.localeCompare(b.date));
  const divs = divSnap.docs.map(d => ({id:d.id, ...d.data()})).filter(t => t.ticker===ticker).sort((a,b)=>a.date.localeCompare(b.date));
  const stock = await fetch("data/stocks/" + encodeURIComponent(ticker) + ".json").then(r=>r.json());

  let qty=0, cost=0;
  const rows = [];
  for (const tx of txs){
    const q = Number(tx.qty), px = Number(tx.price), fee = Number(tx.commission||0);
    if (tx.side === "sell"){
      const avg = qty ? cost/qty : 0;
      qty -= q; cost -= avg * q;
    } else {
      qty += q; cost += q*px + fee;
    }
    rows.push({...tx, runQty: qty, runAvg: qty ? cost/qty : null});
  }
  const price = stock.metrics?.price;
  const value = price!=null ? qty * price : null;
  const divTotal = divs.reduce((s,d)=>s+Number(d.amount||0),0);
  const invested = txs.filter(t=>t.side!=="sell").reduce((s,t)=>s+Number(t.qty)*Number(t.price)+Number(t.commission||0),0);
  const proceeds = txs.filter(t=>t.side==="sell").reduce((s,t)=>s+Number(t.qty)*Number(t.price)-Number(t.commission||0),0);
  const totalRet = invested ? ((value||0) + divTotal + proceeds - invested) / invested : null;

  let html = `<p class="label">${ticker}</p><h1>${stock.name || ticker}</h1>`;
  html += `<div class="prices">
    <div><span>Cantidad</span><strong>${fmt(qty,0)}</strong></div>
    <div><span>Costo promedio</span><strong>${money(qty? cost/qty : null)}</strong></div>
    <div><span>Precio actual</span><strong>${money(price)}</strong></div>
    <div><span>Retorno total</span><strong>${pct(totalRet)}</strong></div>
  </div>`;
  html += `<p class="help">El retorno total suma el valor de hoy, los dividendos cobrados y las ventas, y lo compara con lo invertido.</p>`;
  html += `<section class="section"><h2>Precio y compras</h2><p class="help">Los puntos marcan sus compras.</p><canvas class="chart" id="chart"></canvas></section>`;
  html += `<section class="section"><h2>Historial</h2>`;
  rows.forEach(r => {
    html += `<p>${r.date} · ${r.side==="sell"?"Venta":"Compra"} ${fmt(r.qty,0)} a ${money(r.price)} · costo promedio después ${money(r.runAvg)}${r.note? " · "+r.note:""}</p>`;
  });
  html += `</section>`;
  html += `<section class="section"><h2>Dividendos cobrados</h2>`;
  html += divs.length ? divs.map(d=>`<p>${d.date}: ${money(d.amount)}</p>`).join("") : `<p class="muted">Sin dividendos confirmados.</p>`;
  html += `<p>Acumulado: ${money(divTotal)}</p></section>`;
  document.getElementById("content").innerHTML = html;
  drawChart(document.getElementById("chart"), stock.prices?.dates, stock.prices?.close, txs.filter(t=>t.side!=="sell"));
}

main().catch(err => {
  document.getElementById("content").innerHTML = "<p>No se pudo cargar la posición.</p>";
  console.error(err);
});

// JavaScript mínimo: llama al servidor Python (Flask) y dibuja los resultados.
const $ = id => document.getElementById(id);
const PUNTOS = [["P1 Ixtapaluca", 19.31861, -98.88222], ["P2 (intermedio)", 19.24477, -98.85497],
  ["P3 (intermedio)", 19.17093, -98.82779], ["P4 (intermedio)", 19.09709, -98.80057], ["P5 Atlautla", 19.02325, -98.77336]];
let modo = "manual", datos = [], charts = {};

PUNTOS.forEach((p, i) => $("punto").add(new Option(`${p[0]} (${p[1].toFixed(4)}, ${p[2].toFixed(4)})`, i)));
$("punto").add(new Option("Otra ubicación (escribir coordenadas)", -1));
function setPunto() { const i = +$("punto").value; if (i >= 0) { $("lat").value = PUNTOS[i][1]; $("lon").value = PUNTOS[i][2]; } }
$("punto").onchange = () => { setPunto(); calcular(); };
["lat", "lon"].forEach(i => $(i).oninput = () => { $("punto").value = -1; });
setPunto();

document.querySelectorAll("#tabs button").forEach(b => b.onclick = () => {
  modo = b.dataset.m;
  document.querySelectorAll("#tabs button").forEach(x => x.classList.toggle("act", x === b));
  ["manual", "nasa", "csv"].forEach(m => $("m-" + m).classList.toggle("oculto", m !== modo));
  actualizarUso();
});
function actualizarUso() {
  const hay = modo !== "manual" && datos.length > 0;
  $("uso").classList.toggle("oculto", !hay);
  if (hay) $("datos-info").textContent = `${datos.length} horas cargadas (${datos[0].date} a ${datos[datos.length - 1].date}). En "una hora" se usa la fecha y hora de arriba.`;
}
function rumbo(g) {
  const a = Math.abs(g); const l = g < 0 ? "este" : "oeste";
  return a <= 22.5 ? "sur" : a <= 67.5 ? "sur" + l : a <= 112.5 ? l : a <= 157.5 ? "nor" + l : "norte";
}
function etiquetas() {
  $("bv").textContent = $("beta").value; $("gv").textContent = $("gamma").value; $("pv").textContent = $("phi").value;
  $("rumbo").textContent = "(" + rumbo(+$("gamma").value) + ")";
}
["beta", "gamma", "phi"].forEach(i => $(i).addEventListener("input", () => { etiquetas(); calcular(); }));
["rho", "modelo", "fecha", "hora", "ghi", "dni", "dif"].forEach(i => $(i).addEventListener("input", calcular));
document.querySelectorAll("input[name=modo]").forEach(r => r.onchange = calcular);
$("btn-calc").onclick = calcular; etiquetas();

$("btn-nasa").onclick = async () => {
  $("nasa-msg").textContent = "Consultando NASA POWER…";
  const r = await fetch("/api/nasa", { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ lat: $("lat").value, lon: $("lon").value, start: $("n-ini").value, end: $("n-fin").value }) });
  const j = await r.json();
  if (j.error) { $("nasa-msg").textContent = j.error; return; }
  datos = j.registros; $("nasa-msg").textContent = `Listo: ${j.n} horas válidas recibidas.`;
  $("fecha").value = datos[Math.floor(datos.length / 2)].date; actualizarUso(); calcular();
};
$("btn-csv").onclick = () => {
  const out = [];
  $("csv").value.split(/\r?\n/).forEach(l => {
    const c = l.split(/[,;\t]/).map(s => s.trim());
    if (c.length >= 5 && /^\d{4}-\d{2}-\d{2}$/.test(c[0])) out.push({ date: c[0], hour: +c[1], ghi: +c[2], dni: +c[3], dif: +c[4] });
  });
  if (!out.length) { $("csv-msg").textContent = "No se reconoció ninguna fila. Formato: AAAA-MM-DD,hora,GHI,DNI,DIF"; return; }
  datos = out; $("csv-msg").textContent = `${out.length} filas cargadas.`; actualizarUso(); calcular();
};

function registros() {
  const periodo = modo !== "manual" && datos.length && document.querySelector("input[name=modo]:checked").value === "periodo";
  if (periodo) return { modo: "periodo", registros: datos };
  const t = +$("hora").value;
  if (modo !== "manual" && datos.length) {                     // instante tomado de los datos cargados
    const h = Math.floor(t), r = datos.find(d => d.date === $("fecha").value && d.hour === h);
    if (r) { $("ghi").value = r.ghi; $("dni").value = r.dni; $("dif").value = r.dif; }
  }
  return { modo: "instante", registros: [{ date: $("fecha").value, t, ghi: +$("ghi").value, dni: +$("dni").value, dif: +$("dif").value }] };
}
let temporizador;
function calcular() { clearTimeout(temporizador); temporizador = setTimeout(enviar, 250); }
async function enviar() {
  $("err").textContent = "";
  const cuerpo = { lat: $("lat").value, lon: $("lon").value, beta: $("beta").value, gamma: $("gamma").value, phi: $("phi").value,
    albedo: $("rho").value, modelo: $("modelo").value, ...registros() };
  const r = await fetch("/api/simular", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(cuerpo) });
  const j = await r.json();
  if (j.error) { $("err").textContent = j.error; return; }
  mostrar(j, +$("beta").value, +$("gamma").value);
}

const f = (v, d = 2) => Number(v).toFixed(d);
function mostrar(j, bu, gu) {
  $("salidas").classList.remove("oculto");
  const u = j.unidad, o = j.optimo, m = j.minimo;
  $("tarjetas").innerHTML = [
    ["Inclinación óptima β*", f(o.beta, 1) + "°"], ["Orientación óptima γ*", f(o.gamma, 1) + "° (" + rumbo(o.gamma) + ")"],
    [j.periodo ? "Energía estimada (óptimo)" : "Radiación estimada (óptimo)", f(o.R) + " " + u],
    [j.periodo ? "Energía en tu panel" : "Radiación en tu panel", f(j.usuario.R) + " " + u],
    ["Mínimo encontrado", f(m.R) + " " + u + " en β=" + f(m.beta, 0) + "°, γ=" + f(m.gamma, 0) + "°"]
  ].map(t => `<div class="t"><small>${t[0]}</small><b>${t[1]}</b></div>`).join("");
  $("rec").innerHTML = "<b>Recomendación:</b> " + j.recomendacion;

  const ejes = (t, x) => ({ responsive: true, plugins: { title: { display: true, text: t } }, elements: { point: { radius: 0 } },
    scales: { x: { title: { display: true, text: x } }, y: { title: { display: true, text: j.etiqueta + " [" + u + "]" } } } });
  const dib = (id, labels, a, b, na, nb, t, x) => {
    if (charts[id]) charts[id].destroy();
    charts[id] = new Chart($(id), { type: "line", data: { labels, datasets: [
      { label: na, data: a, borderColor: "#2e7d32", borderWidth: 2 }, { label: nb, data: b, borderColor: "#f9a825", borderWidth: 2, borderDash: [5, 4] }] }, options: ejes(t, x) });
  };
  dib("g-beta", j.curvas.betas, j.curvas.beta_opt, j.curvas.beta_usr, `con γ óptimo (${f(o.gamma, 0)}°)`, `con tu γ (${gu}°)`, "Radiación según la inclinación β", "β (°)");
  dib("g-gamma", j.curvas.gams, j.curvas.gam_opt, j.curvas.gam_usr, `con β óptimo (${f(o.beta, 0)}°)`, `con tu β (${bu}°)`, "Radiación según la orientación γ", "γ (°)");
  mapa(j, bu, gu);

  const fila = p => `<tr><td>${p.tipo}</td><td>${f(p.beta)}°</td><td>${f(p.gamma)}°</td><td>${f(p.R)} ${u}</td></tr>`;
  const us = j.usuario;
  $("mm").innerHTML = `<table><tr><th>Tipo de punto</th><th>β</th><th>γ</th><th>${j.etiqueta}</th></tr>${j.maximos.map(fila).join("")}${fila(m)}</table>
    <p class="nota"><b>Criterio:</b> D = Rββ·Rγγ − (Rβγ)². D&gt;0 y Rββ&lt;0 → máximo; D&gt;0 y Rββ&gt;0 → mínimo; D&lt;0 → punto silla; D=0 → no concluyente.</p>
    <p>En el máximo: Rββ = ${f(o.Rbb, 5)}, Rγγ = ${f(o.Rgg, 5)}, Rβγ = ${f(o.Rbg, 5)} (por grado²), D = ${Number(o.D * Math.pow(Math.PI / 180, 4)).toExponential(3)} &gt; 0 y Rββ &lt; 0, por lo tanto es un <b>máximo local</b>.
    En tu posición actual: ${us.tipo}. El mínimo se busca en una malla porque R no es derivable donde cos θ = 0.</p>`;
  $("der").innerHTML = `<table><tr><th>Cantidad</th><th>Valor (${u} por grado)</th></tr>
    <tr><td>∂R/∂β en tu panel</td><td>${f(us.Rb, 4)}</td></tr><tr><td>∂R/∂γ en tu panel</td><td>${f(us.Rg, 4)}</td></tr>
    <tr><td>|∇R| (máxima razón de cambio)</td><td>${f(us.grad, 4)}</td></tr>
    <tr><td>D<sub>u</sub>R en φ = ${$("phi").value}°</td><td>${f(us.Du, 4)}</td></tr>
    <tr><td>Mejor dirección φ* = atan2(∂R/∂γ, ∂R/∂β)</td><td>${f(us.phi_best, 1)}°</td></tr></table>
    <p>${us.grad < 1e-6 ? "El gradiente es casi cero: ya estás en un punto crítico." :
      `Para aumentar la radiación conviene ${us.Rb > 0 ? "<b>aumentar</b>" : "<b>disminuir</b>"} la inclinación y ${us.Rg > 0 ? "<b>aumentar γ</b> (girar hacia el oeste)" : "<b>disminuir γ</b> (girar hacia el este)"}. La derivada direccional es ${us.Du > 0 ? "positiva: ese cambio" : "negativa: ese cambio"} ${us.Du > 0 ? "sube" : "baja"} la radiación en la dirección φ elegida.`}</p>`;
  $("comp").innerHTML = `<table><tr><th>Posición</th><th>β</th><th>γ</th><th>${j.etiqueta}</th><th>% del óptimo</th><th></th></tr>` +
    j.comparacion.map(c => `<tr><td>${c.nombre}</td><td>${f(c.beta, 1)}°</td><td>${f(c.gamma, 0)}°</td><td>${f(c.R)} ${u}</td><td>${f(c.pct, 1)} %</td>
    <td><div class="barra"><i style="width:${Math.max(0, Math.min(100, c.pct))}%"></i></div></td></tr>`).join("") + "</table>";
  $("formulas").innerHTML = `δ = 23.45°·sen[360°(284+n)/365] &nbsp; ω = 15°(t−12) &nbsp; sen α = sen φ sen δ + cos φ cos δ cos ω<br>
    cos θ = sen α cos β + cos α sen β cos(γs − γ)<br>
    R = DNI·máx(0, cos θ) + DIF·(1+cos β)/2 + ρ·GHI·(1−cos β)/2 &nbsp; (modelo simplificado: Rp = G·máx(0, cos θ))<br>
    ∂R/∂β = DNI(−sen α sen β + cos α cos β cos(γs−γ)) − (sen β/2)(DIF − ρ·GHI)<br>
    ∂R/∂γ = DNI·cos α sen β sen(γs − γ)<br>
    D = Rββ·Rγγ − (Rβγ)² &nbsp;&nbsp; D<sub>u</sub>R = ∇R·u = (∂R/∂β)cos φ + (∂R/∂γ)sen φ<br>
    γ* = γs, &nbsp; β* = arctan[cos α / (sen α + K)], &nbsp; K = (DIF − ρ·GHI)/(2·DNI) &nbsp; (instante)`;
  $("pasos").innerHTML = j.pasos.map(p => `<li>${p.replace(/^\d+\)\s*/, "")}</li>`).join("");
}
function mapa(j, bu, gu) {
  const cv = $("mapa"), c = cv.getContext("2d"), W = cv.width, H = cv.height, L = 40, B = 24, w = W - L - 8, h = H - B - 8;
  c.clearRect(0, 0, W, H);
  const z = j.malla.z, nb = z.length, ng = z[0].length; let mx = 0, mn = 1e18;
  z.forEach(r => r.forEach(v => { mx = Math.max(mx, v); mn = Math.min(mn, v); }));
  const cw = w / ng, ch = h / nb;
  z.forEach((r, i) => r.forEach((v, k) => { const t = (v - mn) / (mx - mn || 1);
    c.fillStyle = `rgb(${Math.round(25 + 230 * t)},${Math.round(70 + 150 * Math.sin(t * Math.PI * .9))},${Math.round(130 * (1 - t) + 30)})`;
    c.fillRect(L + k * cw, 8 + i * ch, cw + 1, ch + 1); }));
  const px = g => L + (g + 180) / 360 * w, py = b => 8 + b / 90 * h;
  c.fillStyle = "#222"; c.font = "11px sans-serif"; c.textAlign = "center";
  [-180, -90, 0, 90, 180].forEach(g => c.fillText(g + "°", px(g), H - 8));
  c.textAlign = "right"; [0, 30, 60, 90].forEach(b => c.fillText(b + "°", L - 4, py(b) + 4));
  c.save(); c.translate(10, H / 2); c.rotate(-Math.PI / 2); c.textAlign = "center"; c.fillText("β", 0, 0); c.restore();
  c.textAlign = "center"; c.fillText("γ", L + w / 2, H - 0);
  c.strokeStyle = "#fff"; c.lineWidth = 2; c.beginPath(); c.arc(px(gu), py(bu), 6, 0, 7); c.stroke();
  c.fillStyle = "#fff"; c.font = "18px sans-serif"; c.fillText("★", px(j.optimo.gamma), py(j.optimo.beta) + 6);
  c.fillText("✕", px(j.minimo.gamma), py(j.minimo.beta) + 6);
  const u = j.usuario, n = Math.hypot(u.Rg, u.Rb);                      // flecha del gradiente (dirección de mayor aumento)
  if (n > 1e-9) { const len = 40, dx = u.Rg / n * len, dy = u.Rb / n * len * (h / w) * 2.2;
    c.strokeStyle = "#ffeb3b"; c.lineWidth = 2.5; c.beginPath(); c.moveTo(px(gu), py(bu)); c.lineTo(px(gu) + dx, py(bu) + dy); c.stroke();
    const a = Math.atan2(dy, dx); c.beginPath(); c.moveTo(px(gu) + dx, py(bu) + dy);
    c.lineTo(px(gu) + dx - 9 * Math.cos(a - .4), py(bu) + dy - 9 * Math.sin(a - .4)); c.lineTo(px(gu) + dx - 9 * Math.cos(a + .4), py(bu) + dy - 9 * Math.sin(a + .4)); c.closePath(); c.fillStyle = "#ffeb3b"; c.fill(); }
}
calcular();

// Skywatch simulations explainer: interactive charts from the raw simulation data in ../sim-circuit/.
const $ = (id) => document.getElementById(id);
const css = (n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const PAL = ["#f2a541", "#58a6ff", "#3fb950", "#db61a2", "#a371f7", "#f85149", "#39c5cf", "#d29922", "#8b95a3"];

async function getJSON(u) { try { const r = await fetch(u); return r.ok ? await r.json() : null; } catch { return null; } }
async function getCSV(u) {
  try {
    const r = await fetch(u); if (!r.ok) return null;
    const [h, ...rows] = (await r.text()).trim().split(/\r?\n/);
    const keys = h.split(","); const out = Object.fromEntries(keys.map((k) => [k, []]));
    for (const row of rows) { const c = row.split(","); keys.forEach((k, i) => out[k].push(isNaN(+c[i]) ? c[i] : +c[i])); }
    return out;
  } catch { return null; }
}

// ------------------------------------------------------------------ line plot
class Plot {
  constructor(canvas, legend, opt) {
    this.c = canvas; this.c.classList.add("plot"); this.legend = legend; this.o = opt; this.series = []; this.hover = null;
    canvas.addEventListener("mousemove", (e) => { const r = canvas.getBoundingClientRect(); this.hover = e.clientX - r.left; this.draw(); });
    canvas.addEventListener("mouseleave", () => { this.hover = null; this.draw(); });
    new ResizeObserver(() => this.draw()).observe(canvas);
    matchMedia("(prefers-color-scheme: light)").addEventListener("change", () => this.draw());
  }
  add(name, x, y, o = {}) { this.series.push({ name, x, y, color: o.color || PAL[this.series.length % PAL.length], on: o.on !== false, dash: o.dash, axis: o.axis || "l", w: o.w || 1.6 }); return this; }
  done() {
    if (this.legend) {
      this.legend.innerHTML = "";
      this.series.forEach((s) => {
        const el = document.createElement("span"); el.className = s.on ? "" : "off";
        el.innerHTML = `<i style="background:${s.color}"></i>${s.name}`;
        el.onclick = () => { s.on = !s.on; el.className = s.on ? "" : "off"; this.draw(); };
        this.legend.appendChild(el);
      });
    }
    this.draw(); return this;
  }
  draw() {
    const c = this.c, o = this.o, dpr = devicePixelRatio || 1, W = c.clientWidth, H = c.clientHeight;
    if (!W) return;
    c.width = W * dpr; c.height = H * dpr; const g = c.getContext("2d"); g.setTransform(dpr, 0, 0, dpr, 0, 0);
    const txt = css("--text"), mut = css("--muted"), line = css("--line");
    const hasR = this.series.some((s) => s.axis === "r");
    const L = 52, R = hasR ? 48 : 14, T = 10, B = 34, pw = W - L - R, ph = H - T - B;
    const [x0, x1] = o.x, fx = o.xlog ? (v) => L + (Math.log10(v) - Math.log10(x0)) / (Math.log10(x1) - Math.log10(x0)) * pw : (v) => L + (v - x0) / (x1 - x0) * pw;
    const ax = { l: o.y, r: o.yr || o.y };
    const fy = (v, a) => T + (1 - (v - ax[a][0]) / (ax[a][1] - ax[a][0])) * ph;
    g.font = "11px ui-sans-serif, system-ui, sans-serif"; g.lineWidth = 1;
    // grid + ticks
    g.strokeStyle = line; g.fillStyle = mut; g.textAlign = "center";
    const xt = o.xlog ? [1, 2, 5].flatMap((m) => [1, 10, 100, 1e3, 1e4, 1e5].map((d) => m * d)).filter((v) => v >= x0 && v <= x1).sort((a, b) => a - b) : ticks(x0, x1, 6);
    for (const v of xt) { const X = fx(v); g.beginPath(); g.moveTo(X, T); g.lineTo(X, T + ph); g.stroke(); g.fillText(fmt(v), X, T + ph + 14); }
    g.textAlign = "right";
    for (const v of ticks(ax.l[0], ax.l[1], 6)) { const Y = fy(v, "l"); g.beginPath(); g.moveTo(L, Y); g.lineTo(L + pw, Y); g.stroke(); g.fillText(fmt(v), L - 5, Y + 4); }
    if (hasR) { g.textAlign = "left"; for (const v of ticks(ax.r[0], ax.r[1], 6)) g.fillText(fmt(v), L + pw + 5, fy(v, "r") + 4); }
    g.textAlign = "center"; g.fillText(o.xl || "", L + pw / 2, H - 4);
    g.save(); g.translate(12, T + ph / 2); g.rotate(-Math.PI / 2); g.fillText(o.yl || "", 0, 0); g.restore();
    if (hasR) { g.save(); g.translate(W - 8, T + ph / 2); g.rotate(Math.PI / 2); g.fillText(o.yrl || "", 0, 0); g.restore(); }
    // bands
    for (const b of o.bands || []) {
      g.fillStyle = b.color || "rgba(63,185,80,.10)"; const a = fx(Math.max(b.x0, x0)), z = fx(Math.min(b.x1, x1)); g.fillRect(a, T, z - a, ph);
      g.fillStyle = mut; g.textAlign = "left"; g.fillText(b.label || "", a + 4, T + 12);
    }
    if (o.underlay) o.underlay(g, { fx, fy, L, T, pw, ph });
    // series
    g.save(); g.beginPath(); g.rect(L, T, pw, ph); g.clip();
    for (const s of this.series) {
      if (!s.on) continue; g.strokeStyle = s.color; g.lineWidth = s.w; g.setLineDash(s.dash || []); g.beginPath(); let pen = false;
      for (let i = 0; i < s.x.length; i++) {
        const xv = s.x[i], yv = s.y[i];
        if (xv < x0 || xv > x1 || !isFinite(yv) || (o.xlog && xv <= 0)) { pen = false; continue; }
        const X = fx(xv), Y = fy(Math.max(Math.min(yv, ax[s.axis][1] + 50), ax[s.axis][0] - 50), s.axis);
        pen ? g.lineTo(X, Y) : g.moveTo(X, Y); pen = true;
      }
      g.stroke();
    }
    g.restore(); g.setLineDash([]);
    // hover readout
    if (this.hover != null && this.hover > L && this.hover < L + pw) {
      const xv = o.xlog ? 10 ** (Math.log10(x0) + (this.hover - L) / pw * (Math.log10(x1) - Math.log10(x0))) : x0 + (this.hover - L) / pw * (x1 - x0);
      g.strokeStyle = mut; g.beginPath(); g.moveTo(this.hover, T); g.lineTo(this.hover, T + ph); g.stroke();
      const rows = this.series.filter((s) => s.on).map((s) => { let bi = 0, bd = Infinity; for (let i = 0; i < s.x.length; i++) { const d = Math.abs(s.x[i] - xv); if (d < bd) { bd = d; bi = i; } } return [s, s.y[bi]]; });
      const lines = [`${o.xl ? o.xl.split(" (")[0] : "x"}: ${fmt(xv)}`, ...rows.map(([s, v]) => `${s.name.slice(0, 34)}: ${isFinite(v) ? v.toFixed(2) : "–"}`)];
      g.font = "11px ui-sans-serif, system-ui, sans-serif"; const bw = Math.max(...lines.map((l) => g.measureText(l).width)) + 14, bh = lines.length * 15 + 8;
      let bx = this.hover + 10; if (bx + bw > W) bx = this.hover - bw - 10;
      g.fillStyle = css("--panel"); g.strokeStyle = line; g.fillRect(bx, T + 4, bw, bh); g.strokeRect(bx, T + 4, bw, bh);
      g.textAlign = "left"; lines.forEach((l, i) => { g.fillStyle = i ? rows[i - 1][0].color : txt; g.fillText(l, bx + 7, T + 19 + i * 15); });
    }
  }
}
function ticks(a, b, n) { const s = 10 ** Math.floor(Math.log10((b - a) / n)); const step = [1, 2, 2.5, 5, 10].map((m) => m * s).find((v) => (b - a) / v <= n) || s * 10; const out = []; for (let v = Math.ceil(a / step) * step; v <= b + 1e-9; v += step) out.push(+v.toFixed(10)); return out; }
function fmt(v) { const a = Math.abs(v); return a >= 1e4 ? `${v / 1e3}k` : a >= 1000 ? `${+(v / 1e3).toFixed(1)}k` : a >= 10 || a === 0 ? `${+v.toFixed(0)}` : `${+v.toFixed(2)}`; }

// ------------------------------------------------------------------ static content
const SCORE = [
  { k: "Supply ripple in the audio (worst spur)", from: "6.4", to: "−62", u: "dB SPL", n: "A $0.12 LDO in front of the RAK3172, whose ADC reference is its own supply", cls: "good" },
  { k: "Hub 1090 MHz noise figure", from: "2.59", to: "0.51", u: "dB", n: "LNA moved ahead of the SAW filter; no BOM change", cls: "good" },
  { k: "Hub ADS-B range (link budget)", from: "212", to: "306", u: "km", n: "×1.44; relative change is the robust number", cls: "good" },
  { k: "GNSS front-end noise figure (L1)", from: "1.14", to: "0.97", u: "dB", n: "Wire-wound 7.5 nH inductor, +$0.04; C/N0 +0.3 dB", cls: "good" },
  { k: "GPS switch-on inrush", from: "0.92", to: "0.23", u: "A", n: "C46 47 nF → 470 nF, $0", cls: "good" },
  { k: "Mic supply, worst case", from: "3.045", to: "2.89", u: "V", n: "Was above the mic's 3.0 V absolute maximum; 2.85 V LDO, $0", cls: "good" },
  { k: "Mic output load", from: "2.2k", to: "27k", u: "Ω", n: "Datasheet minimum is 25 kΩ; saves ~$0.07", cls: "good" },
  { k: "Audio bandwidth available", from: "1.9", to: "6.7", u: "kHz", n: "Filter values only; firmware chooses the band (drones)", cls: "good" },
  { k: "GNSS patch, zenith gain", from: "−4.9", to: "+1.9", u: "dBic", n: "50 mm metal plate + patch tuned for it, ~$0.30; the lid was not the problem", cls: "good" },
  { k: "LoRa gain toward a hub north of the node", from: "−2.7", to: "+0.6", u: "dBi", n: "Install rule: node at the pole top when the hub is north", cls: "good" },
  { k: "Days on battery with no sun (−20 °C, 2 cells)", from: "22.0", to: "20.3", u: "days", n: "The cost side: the new LDO adds 0.7 mW", cls: "cost" },
  { k: "Node BOM change", from: "", to: "+$0.10", u: "", n: "LDO +$0.12, inductor +$0.04, resistor/cap swaps −$0.07", cls: "cost" },
];

const DEC = [
  ["Node", "circuits", "LDO (TPS7A2033) feeding the RAK3172 from a 3.59 V buck-boost", "Ripple spur 6.4 → −62 dB SPL; GNSS ripple 13.7 → 0.02 mVpp; makes the drone band usable", "+$0.12, ~6 mm², +0.7 mW (22 → 20.3 days)", "accept"],
  ["Node", "circuits", "C46 47 nF → 470 nF (GPS switch slew)", "Inrush 0.92 → 0.23 A; V3V3 dip 70 → 15 mV", "$0", "accept"],
  ["Node", "circuits", "Mic LDO 3.0 V → 2.85 V (TPS7A20285)", "Mic within its 3.0 V absolute maximum", "Clipping −0.45 dB; $0", "accept"],
  ["Node", "circuits", "Mic load 2.2k/22k/10 µF → 27k/270k/1 µF", "Within the ≥ 25 kΩ load spec; +0.44 dB gain; no microphonic 10 µF X5R parts", "+0.07–0.66 dB noise; −$0.07", "accept"],
  ["Node", "circuits", "Drone-band filter: 150 pF C0G, 15 nF", "Passband to 6.7 kHz; per-bin noise unchanged", "$0 hardware; firmware +1.5–4 mW when enabled", "accept"],
  ["Node", "circuits", "C105 820 pF X7R → C0G alone", "Phase σ 0.64° → 0.48° (board only)", "+$0.015", "optional"],
  ["Node", "circuits", "+100 µF on V3V3 instead of the LDO", "Only −6.5 dB of ripple", "+$0.10", "reject"],
  ["Node", "circuits", "Subtract VREF on a spare ADC pin", "−21 dB only if interleaved within 2 µs", "$0", "reject"],
  ["Node", "circuits", "Force PWM mode on the buck-boost", "Ripple gone", "+25 mW: 22 → 5.4 days", "reject"],
  ["Node", "circuits", "Lower-noise op-amp", "Circuit noise is already 5–13 dB below the mic", "Several × the current", "reject"],
  ["Node", "circuits", "One LTO cell instead of two", "−$4–6", "11 days autonomy; dies in a 14-day storm", "reject"],
  ["Node", "RF", "L3 6.8 nH LQG → 7.5 nH LQW wire-wound", "NF 1.14 → 0.97 dB; C/N0 +0.3 dB (L1), +0.4 dB (B1)", "+$0.03–0.05, same footprint", "accept"],
  ["Node", "RF", "GNSS pigtail 100 → ≤ 50 mm", "+0.25 dB C/N0", "$0", "accept"],
  ["Node", "RF", "Tune LoRa C4 / R1", "Copper is already 17.5 dB return loss; any C4 makes it worse", "—", "reject"],
  ["Both", "RF", "Firmware: no LoRa TX during GNSS fixes or ADS-B listening", "Avoids GNSS LNA compression and a −22 dBm blocker at the hub detector", "$0", "firmware"],
  ["Node", "antennas", "50 × 50 mm plate under the GNSS patch + patch tuned for it", "Zenith RHCP −4.9 → +1.9 dBic; resonance back on L1", "~$0.30, inside the case", "accept"],
  ["Node", "antennas", "Install rule: node at the pole top when the hub is north", "Worst direction +3.2–3.7 dB; for a hub to the south the pole helps (+1.4 dB)", "$0", "accept"],
  ["Node", "antennas", "Bracket standoff +100 mm (pole must continue above, hub north)", "Worst direction +2.2 dB", "$2–5, +100 mm", "optional"],
  ["Node", "antennas", "¼-wave whip instead of the ½-wave sleeve whip", "Detunes to 873 MHz on this case", "−$2", "reject"],
  ["Node", "antennas", "End-fed ½-wave whip", "Not robust: +1.1 or −4.0 dB depending on mesh", "same", "reject"],
  ["Node", "antennas", "Side-mounted whip / SMA in the corner", "Within the error", "$0", "reject"],
  ["Hub", "RF", "LNA before each SAW filter", "NF 2.59 → 0.51 dB; range 212 → 306 km; rejection unchanged", "$0 (parts move, re-route)", "accept"],
  ["Hub", "RF", "GCPW 0.36/0.20 → 0.30/0.20 mm", "46 → 50.6 Ω; < 0.01 dB effect", "$0, done while re-routing", "optional"],
  ["Hub", "RF", "L2 cut-out under the SMA pad", "Launch S11 −12.9 → −32 dB, but NF slightly worse", "$0", "reject"],
  ["Hub", "RF", "Drop a SAW or the second LNA", "Range ×0.22 / ×0.41", "−$0.5–1", "reject"],
];

function pipeline() {
  const s = $("pipeline");
  const box = (x, y, w, t, sub, hl) => `<rect x="${x}" y="${y}" width="${w}" height="44" rx="8" class="${hl ? "hl" : ""}"/><text x="${x + w / 2}" y="${y + 19}" text-anchor="middle">${t}</text><text class="sub" x="${x + w / 2}" y="${y + 34}" text-anchor="middle">${sub}</text>`;
  const ar = (x1, y1, x2, y2) => `<path d="M${x1} ${y1} C${(x1 + x2) / 2} ${y1} ${(x1 + x2) / 2} ${y2} ${x2} ${y2}"/>`;
  s.innerHTML = `<defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M0 0L10 5L0 10z" fill="currentColor" stroke="none"/></marker></defs>
  ${box(0, 53, 150, "Board source", "tscircuit + circuit.json")}
  ${box(210, 0, 190, "1 · Circuits", "ngspice, energy model")}
  ${box(210, 53, 190, "2 · RF paths", "scikit-rf, openEMS copper")}
  ${box(210, 106, 190, "3 · Antennas", "openEMS, case + pole")}
  ${box(460, 53, 150, "Proposals", "gain vs cost")}
  ${box(660, 53, 150, "Accept / reject", "gain ≫ cost?", true)}
  ${box(860, 53, 140, "Boards updated", "re-route + checks")}
  ${ar(150, 75, 210, 22)}${ar(150, 75, 210, 75)}${ar(150, 75, 210, 128)}
  ${ar(400, 22, 460, 75)}${ar(400, 75, 460, 75)}${ar(400, 128, 460, 75)}${ar(610, 75, 660, 75)}${ar(810, 75, 860, 75)}`;
  s.style.color = css("--muted");
}

function scoreboard() {
  $("scoreboard").innerHTML = SCORE.map((c) => `<div class="card ${c.cls}"><div class="k">${c.k}</div><div class="v">${c.from ? `<span class="from">${c.from}</span><span class="arrow">→</span>` : ""}<span class="to">${c.to}</span> <small>${c.u}</small></div><div class="n">${c.n}</div></div>`).join("");
}

function decisions() {
  const filters = ["all", "accept", "optional", "firmware", "reject", "Node", "Hub", "circuits", "RF", "antennas"]; let cur = "all";
  const render = () => {
    const rows = DEC.filter((d) => cur === "all" || d[5] === cur || d[0] === cur || d[1] === cur || (d[0] === "Both" && (cur === "Node" || cur === "Hub")));
    $("decisions").innerHTML = `<tr><th>Board</th><th>Study</th><th>Change</th><th>Gain</th><th>Cost / size / power</th><th>Verdict</th></tr>` +
      rows.map((d) => `<tr><td>${d[0]}</td><td>${d[1]}</td><td>${d[2]}</td><td>${d[3]}</td><td>${d[4]}</td><td><span class="verdict ${d[5]}">${d[5]}</span></td></tr>`).join("");
    $("decfilter").querySelectorAll(".chip").forEach((c) => c.classList.toggle("on", c.dataset.f === cur));
  };
  $("decfilter").innerHTML = filters.map((f) => `<span class="chip" data-f="${f}">${f}</span>`).join("");
  $("decfilter").onclick = (e) => { if (e.target.dataset.f) { cur = e.target.dataset.f; render(); } };
  render();
}

// ------------------------------------------------------------------ stories
async function stories() {
  for (const ol of document.querySelectorAll("ol.story")) {
    const base = ol.dataset.src; const st = await getJSON(base + "story.json");
    const steps = Array.isArray(st) ? st : st?.steps;
    if (!steps) { ol.innerHTML = `<li class="pending" style="border:0">This study is still running. Its story appears here when it finishes.</li>`; continue; }
    ol.innerHTML = steps.map((s) => {
      const dead = /dead end|dead-end/i.test(s.title);
      const nums = Object.entries(s.numbers || {}).slice(0, 10).map(([k, v]) => `<span>${k.replace(/_/g, " ")}: <b>${typeof v === "number" ? +v.toPrecision(4) : Array.isArray(v) ? v.map((x) => (typeof x === "number" ? +x.toPrecision(3) : x)).join(", ") : typeof v === "object" ? JSON.stringify(v).slice(0, 60) : v}</b></span>`).join("");
      const imgs = (s.images || []).map((p) => `<img src="${base}${p}" alt="${p}" loading="lazy" data-cap="${s.title.replace(/"/g, "&quot;")}">`).join("");
      return `<li class="${dead ? "dead" : ""}"><h4>${s.title.replace(/^\d+\.\s*/, "")}${dead ? '<span class="deadtag">dead end</span>' : ""}</h4>
        <div class="trio"><div><b>What we ran</b>${s.what_we_ran || ""}</div><div><b>What we saw</b>${s.what_we_saw || ""}</div><div class="concl"><b>What we concluded</b>${s.what_we_concluded || ""}</div></div>
        ${imgs ? `<div class="thumbs">${imgs}</div>` : ""}${nums ? `<div class="nums">${nums}</div>` : ""}</li>`;
    }).join("");
  }
}

function lightbox() {
  const lb = $("lightbox");
  document.addEventListener("click", (e) => {
    const im = e.target.closest(".thumbs img, .imgfig img");
    if (im) { lb.querySelector("img").src = im.src; lb.querySelector("p").textContent = im.dataset.cap || im.alt; lb.hidden = false; }
    else if (e.target.closest("#lightbox")) lb.hidden = true;
  });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") lb.hidden = true; });
}

// ------------------------------------------------------------------ charts
async function charts() {
  const S = "../sim-circuit/spice/", RF = "../sim-circuit/rf/";
  const [rip, nb, en, mc, hub, gn, topo] = await Promise.all([
    getJSON(S + "ripple_spectra.json"), getJSON(S + "noise_budget.json"), getJSON(S + "energy_timeline.json"), getJSON(S + "micchain_curves.json"),
    getCSV(RF + "out_hub/hub_before_after.csv"), getCSV(RF + "out_gnss/gnss_before_after.csv"), getCSV(RF + "out_hub/hub_topologies.csv"),
  ]);
  if (rip && nb) {
    const p = new Plot($("c-ripple"), $("l-ripple"), { x: [20, 2000], xlog: true, y: [-110, 50], xl: "frequency (Hz)", yl: "dB SPL equiv., 1 Hz bin", bands: [{ x0: 30, x1: 500, label: "30–500 Hz band of interest" }] });
    p.add("Mic self-noise", nb.f, nb.mic, { color: css("--text"), dash: [5, 4], w: 2 });
    [["baseline (PFM, as built)", "As built", PAL[5], true], ["+100 uF on V3V3", "+100 µF on V3V3", PAL[7], false], ["VREF on PA10, subtract (interleaved, 2 us skew)", "Subtract VREF (interleaved)", PAL[4], false],
     ["no oversampling (4 kS/s direct)", "As built, no oversampling", PAL[3], false], ["base_0.4mA", "As built, 0.4 mA load", PAL[6], false], ["LDO (TPS7A2033) feeding RAK VDD, U6 at 3.6 V", "With the LDO (accepted)", PAL[2], true], ["P1 LDO at 0.4 mA load", "LDO, 0.4 mA load", PAL[1], false]]
      .forEach(([k, n, c, on]) => rip[k] && p.add(n, rip.f, rip[k], { color: c, on, w: 1 }));
    p.done();
  }
  if (en) {
    const d = en.hour.map((h) => h / 24), pmax = Math.max(...en.poa_Wm2);
    const p = new Plot($("c-energy"), $("l-energy"), { x: [0, 21], y: [0, 100], xl: "day", yl: "battery state of charge (%)",
      underlay: (g, { fx, fy }) => { g.fillStyle = "rgba(242,165,65,.16)"; for (let i = 0; i < d.length - 1; i++) { const v = en.poa_Wm2[i] / pmax; if (v > 0) g.fillRect(fx(d[i]), fy(v * 100, "l"), fx(d[i + 1]) - fx(d[i]) + .5, fy(0, "l") - fy(v * 100, "l")); } } });
    [["soc_2cell_4 fixes/day x 30 s", "2 cells, 4 GPS fixes/day", PAL[2]], ["soc_2cell_hourly x 60 s", "2 cells, hourly GPS", PAL[1]], ["soc_1cell_4 fixes/day x 30 s", "1 cell, 4 fixes/day", PAL[7]], ["soc_1cell_hourly x 60 s", "1 cell, hourly GPS", PAL[5]]]
      .forEach(([k, n, c]) => en[k] && p.add(n, d, en[k].map((v) => v * 100), { color: c, w: 2 }));
    p.done();
    $("l-energy").insertAdjacentHTML("beforeend", `<span style="cursor:default"><i style="background:rgba(242,165,65,.5);height:8px"></i>sunlight on the panel (relative)</span>`);
  }
  if (nb) {
    const p = new Plot($("c-noise"), $("l-noise"), { x: [10, 5000], xlog: true, y: [-30, 15], xl: "frequency (Hz)", yl: "input-referred noise, dB SPL / Hz" });
    [["total", "Total", css("--text"), 2.2], ["mic", "Mic (IM73A135)", PAL[0], 1.6], ["circuit_model", "Op-amps + resistors", PAL[1], 1.6], ["circuit_27k", "Op-amps, 27k mic load", PAL[6], 1.4], ["adc_oversampled", "ADC, 64× oversampled", PAL[2], 1.4], ["adc_direct_4k", "ADC, no oversampling", PAL[5], 1.4]]
      .forEach(([k, n, c, w]) => nb[k] && p.add(n, nb.f, nb[k], { color: c, w, dash: k === "adc_direct_4k" ? [4, 3] : undefined }));
    p.done();
  }
  if (mc) {
    const p = new Plot($("c-mic"), $("l-mic"), { x: [5, 20000], xlog: true, y: [-40, 5], xl: "frequency (Hz)", yl: "gain re 1 V/Pa (dB)" });
    [["baseline", "As built", PAL[5]], ["mic_load_27k", "27k mic load", PAL[0]], ["drone_band", "Drone-band filter", PAL[1]], ["board_v2", "On the board now (2.85 V + 27k + drone band)", PAL[2]]]
      .forEach(([k, n, c]) => mc[k] && p.add(n, mc[k].f, mc[k].gain_db, { color: c, w: 2 }));
    p.done();
  }
  if (hub) {
    const p = new Plot($("c-hub"), $("l-hub"), { x: [1000, 1200], y: [0, 8], yr: [-20, 60], xl: "frequency (MHz)", yl: "noise figure (dB)", yrl: "gain (dB)", bands: [{ x0: 1080, x1: 1100, label: "1090" }] });
    p.add("NF as built (SAW first)", hub.f_MHz, hub.NF_asbuilt, { color: PAL[5], w: 2 }).add("NF, LNA first (accepted)", hub.f_MHz, hub.NF_lnafirst, { color: PAL[2], w: 2 })
      .add("Gain as built", hub.f_MHz, hub.G_asbuilt, { color: PAL[5], dash: [5, 4], axis: "r" }).add("Gain, LNA first", hub.f_MHz, hub.G_lnafirst, { color: PAL[2], dash: [5, 4], axis: "r" }).done();
  }
  if (gn) {
    const p = new Plot($("c-gnss"), $("l-gnss"), { x: [1550, 1600], y: [0, 4], xl: "frequency (MHz)", yl: "system noise figure (dB)", bands: [{ x0: 1574.4, x1: 1576.4, label: "GPS L1" }, { x0: 1560.1, x1: 1562.1, label: "BDS B1", color: "rgba(88,166,255,.10)" }] });
    p.add("6.8 nH LQG (as built)", gn.f_MHz, gn.NF_before, { color: PAL[5], w: 2 }).add("7.5 nH LQG (same cost)", gn.f_MHz, gn.NF_after_7n5LQG, { color: PAL[7], w: 1.5 }).add("7.5 nH LQW wire-wound (accepted)", gn.f_MHz, gn.NF_after_7n5LQW, { color: PAL[2], w: 2 }).done();
  }
  if (topo) bars($("c-topo"), topo);
}

function bars(c, t) {
  c.classList.add("plot");
  const draw = () => {
    const dpr = devicePixelRatio || 1, W = c.clientWidth, H = c.clientHeight; if (!W) return;
    c.width = W * dpr; c.height = H * dpr; const g = c.getContext("2d"); g.setTransform(dpr, 0, 0, dpr, 0, 0);
    const n = t.topology.length, key = Object.keys(t).find((k) => k.startsWith("range_km")), max = Math.max(...t[key]) * 1.15, L = 170, R = 60, rowH = (H - 20) / n;
    g.font = "12px ui-sans-serif, system-ui, sans-serif";
    t.topology.forEach((name, i) => {
      const y = 10 + i * rowH, v = t[key][i], w = (W - L - R) * v / max, built = /as built/.test(name), best = v === Math.max(...t[key]);
      g.fillStyle = css("--muted"); g.textAlign = "right"; g.fillText(name.replace("as built: ", "as built · ").slice(0, 26), L - 8, y + rowH / 2 + 4);
      g.fillStyle = best ? css("--ok") : built ? css("--bad") : css("--line"); g.fillRect(L, y + rowH * .18, w, rowH * .64);
      g.fillStyle = css("--text"); g.textAlign = "left"; g.fillText(`${v.toFixed(0)} km · NF ${t.NF[i].toFixed(2)} dB`, L + w + 6, y + rowH / 2 + 4);
    });
  };
  new ResizeObserver(draw).observe(c); draw();
}

// ------------------------------------------------------------------ 3D radiation pattern
async function pattern3d() {
  const A = "../sim-circuit/antenna/";
  const files = [["lora_L_base", "LoRa 915 MHz, as in CAD (pole above)"], ["lora_L_final", "LoRa 915 MHz, pole flush + GNSS plate"], ["gnss_g_full", "GNSS L1 RHCP, as in CAD (25 mm plate)"], ["gnss_g_full_best", "GNSS L1 RHCP, 50 mm plate + tuned patch"]];
  const got = await Promise.all(files.map(([f]) => getJSON(`${A}data/pattern3d_${f}.json`)));
  const patterns = {}; files.forEach(([f, label], i) => { if (got[i]) patterns[f] = { ...got[i], label }; });
  const d = Object.keys(patterns).length ? { patterns } : null;
  const c = $("c-pattern3d"); c.classList.add("plot");
  if (!d) { c.replaceWith(Object.assign(document.createElement("p"), { className: "pending", textContent: "The antenna study is still running. The 3D pattern appears here when it finishes." })); return; }
  const sets = d.patterns || { pattern: d }; const names = Object.keys(sets); let cur = names[0];
  const leg = $("l-pattern3d");
  leg.innerHTML = names.map((n) => `<span data-n="${n}" class="${n === cur ? "" : "off"}"><i style="background:${css("--accent")}"></i>${sets[n].label || n}</span>`).join("");
  leg.onclick = (e) => { const s = e.target.closest("span"); if (s) { cur = s.dataset.n; leg.querySelectorAll("span").forEach((x) => x.classList.toggle("off", x.dataset.n !== cur)); draw(); } };
  let yaw = 0.7, pitch = 0.35, drag = null;
  c.onpointerdown = (e) => { drag = [e.clientX, e.clientY, yaw, pitch]; c.setPointerCapture(e.pointerId); };
  c.onpointermove = (e) => { if (drag) { yaw = drag[2] + (e.clientX - drag[0]) / 150; pitch = Math.max(-1.5, Math.min(1.5, drag[3] + (e.clientY - drag[1]) / 150)); draw(); } };
  c.onpointerup = () => (drag = null);
  function colour(t) { const s = [[13, 8, 135], [126, 3, 168], [204, 71, 120], [248, 149, 64], [240, 249, 33]]; const x = Math.max(0, Math.min(.999, t)) * (s.length - 1), i = Math.floor(x), f = x - i; return `rgb(${s[i].map((v, k) => Math.round(v + (s[i + 1][k] - v) * f)).join(",")})`; }
  function draw() {
    const p = sets[cur], th = p.theta_deg || p.theta, ph = p.phi_deg || p.phi, G = p.gain_dbi || p.gain;
    const dpr = devicePixelRatio || 1, W = c.clientWidth, H = c.clientHeight; if (!W) return;
    c.width = W * dpr; c.height = H * dpr; const g = c.getContext("2d"); g.setTransform(dpr, 0, 0, dpr, 0, 0);
    const gmax = Math.max(...G.flat()), floor = gmax - 30, R = Math.min(W, H) * 0.42, cx = W / 2, cy = H / 2;
    const rot = (x, y, z) => { const x1 = x * Math.cos(yaw) - y * Math.sin(yaw), y1 = x * Math.sin(yaw) + y * Math.cos(yaw); const y2 = y1 * Math.cos(pitch) - z * Math.sin(pitch), z2 = y1 * Math.sin(pitch) + z * Math.cos(pitch); return [cx + x1 * R, cy - z2 * R, y2]; };
    const pt = (i, j) => { const r = Math.max(0, (G[i][j] - floor) / (gmax - floor)), t = th[i] * Math.PI / 180, f = ph[j] * Math.PI / 180; return rot(r * Math.sin(t) * Math.cos(f), r * Math.sin(t) * Math.sin(f), r * Math.cos(t)); };
    const quads = [];
    for (let i = 0; i < th.length - 1; i++) for (let j = 0; j < ph.length - 1; j++) {
      const q = [pt(i, j), pt(i + 1, j), pt(i + 1, j + 1), pt(i, j + 1)];
      quads.push({ q, z: q.reduce((a, b) => a + b[2], 0) / 4, v: (G[i][j] + G[i + 1][j + 1]) / 2 });
    }
    quads.sort((a, b) => b.z - a.z);
    for (const { q, v } of quads) { g.beginPath(); q.forEach(([x, y], k) => (k ? g.lineTo(x, y) : g.moveTo(x, y))); g.closePath(); g.fillStyle = colour((v - floor) / (gmax - floor)); g.fill(); g.strokeStyle = "rgba(0,0,0,.15)"; g.stroke(); }
    // axes
    g.font = "11px ui-sans-serif, system-ui, sans-serif"; g.fillStyle = css("--muted");
    for (const [v, l] of [[[1.2, 0, 0], "x (east)"], [[0, 1.2, 0], "y (north)"], [[0, 0, 1.2], "up"]]) { const [x, y] = rot(...v); const [ox, oy] = rot(0, 0, 0); g.strokeStyle = css("--muted"); g.beginPath(); g.moveTo(ox, oy); g.lineTo(x, y); g.stroke(); g.fillText(l, x + 3, y); }
    // colour bar
    for (let k = 0; k < 100; k++) { g.fillStyle = colour(k / 100); g.fillRect(W - 24, H - 20 - k * 2, 12, 2); }
    g.fillStyle = css("--text"); g.textAlign = "right"; g.fillText(`${gmax.toFixed(1)} dBi`, W - 28, H - 214); g.fillText(`${floor.toFixed(0)} dBi`, W - 28, H - 20);
    g.textAlign = "left"; g.fillText(p.label || cur, 10, 16);
  }
  new ResizeObserver(draw).observe(c); draw();
}

async function antennaExtra() {
  const A = "../sim-circuit/antenna/", box = $("antenna-extra");
  const [base, flush] = await Promise.all([getJSON(A + "data/pattern3d_lora_L_base.json"), getJSON(A + "data/pattern3d_lora_L_poletop160.json")]);
  if (!base) { box.innerHTML = `<p class="pending">Antenna results pending.</p>`; return; }
  box.innerHTML = `<figure class="chartfig"><figcaption>Horizon gain of the 915 MHz whip, seen from above (pole to the north). Move the mouse to aim at a hub and read both gains.</figcaption><canvas id="c-polar" class="tall"></canvas><div class="legend"><span><i style="background:${PAL[5]}"></i>Pole above the case (CAD)</span><span><i style="background:${PAL[2]}"></i>Node at the pole top</span></div></figure>`;
  const cut = (d) => { const i = d.theta_deg.reduce((b, t, k) => (Math.abs(t - 90) < Math.abs(d.theta_deg[b] - 90) ? k : b), 0); return d.gain_dbi[i]; };
  const cuts = [[cut(base), PAL[5]], flush ? [cut(flush), PAL[2]] : null].filter(Boolean), phi = base.phi_deg;
  const c = $("c-polar"); c.classList.add("plot"); let aim = 230;
  c.onmousemove = (e) => { const r = c.getBoundingClientRect(); aim = (Math.atan2(-(e.clientY - r.top - r.height / 2), e.clientX - r.left - r.width / 2) * 180 / Math.PI + 360) % 360; draw(); };
  function draw() {
    const dpr = devicePixelRatio || 1, W = c.clientWidth, H = c.clientHeight; if (!W) return;
    c.width = W * dpr; c.height = H * dpr; const g = c.getContext("2d"); g.setTransform(dpr, 0, 0, dpr, 0, 0);
    const cx = W / 2, cy = H / 2, R = Math.min(W, H) * 0.4, lo = -8, hi = 6, rr = (v) => R * (Math.max(lo, v) - lo) / (hi - lo);
    g.font = "11px ui-sans-serif, system-ui, sans-serif"; g.strokeStyle = css("--line"); g.fillStyle = css("--muted"); g.textAlign = "left";
    for (const v of [-6, -3, 0, 3, 6]) { g.beginPath(); g.arc(cx, cy, rr(v), 0, 2 * Math.PI); g.stroke(); g.fillText(`${v} dBi`, cx + 3, cy - rr(v) - 2); }
    g.textAlign = "center";
    for (const [a, l] of [[0, "E"], [90, "N · pole"], [180, "W"], [270, "S · panel"]]) { const t = a * Math.PI / 180; g.fillText(l, cx + Math.cos(t) * (R + 16), cy - Math.sin(t) * (R + 16) + 4); }
    for (const [cv, col] of cuts) { g.strokeStyle = col; g.lineWidth = 2; g.beginPath(); cv.forEach((v, k) => { const t = phi[k] * Math.PI / 180, x = cx + Math.cos(t) * rr(v), y = cy - Math.sin(t) * rr(v); k ? g.lineTo(x, y) : g.moveTo(x, y); }); g.closePath(); g.stroke(); }
    const t = aim * Math.PI / 180; g.strokeStyle = css("--accent"); g.setLineDash([4, 4]); g.lineWidth = 1; g.beginPath(); g.moveTo(cx, cy); g.lineTo(cx + Math.cos(t) * R * 1.05, cy - Math.sin(t) * R * 1.05); g.stroke(); g.setLineDash([]);
    const k = Math.round(aim / (phi[1] - phi[0])) % phi.length;
    g.textAlign = "left"; g.fillStyle = css("--text"); g.fillText(`hub bearing ${aim.toFixed(0)}° (0 = east, 90 = north)`, 8, 16);
    cuts.forEach(([cv, col], i) => { g.fillStyle = col; g.fillText(`${i ? "pole top" : "pole above"}: ${cv[k].toFixed(1)} dBi (coarse mesh)`, 8, 32 + i * 15); });
  }
  new ResizeObserver(draw).observe(c); draw();
  const row = document.createElement("div"); row.className = "figrow";
  row.innerHTML = [["plots/geometry_views.png", "openEMS model built from the CAD: case, panel, cells, PCB, pole, whip and patch."],
    ["plots/efield_915_L_base_e3_xy.png", "E-field at 915 MHz, horizontal slice through the whip: the pole's shadow to the north."],
    ["plots/gnss_resonance_shift.png", "GNSS patch resonance step by step: the small ground plate, not the lid, pulls it 26 MHz low."],
    ["plots/lora_pole_distance.png", "Pole distance and height sweep: worst-direction gain."]]
    .map(([src, cap]) => `<figure class="imgfig"><figcaption>${cap}</figcaption><img src="${A}${src}" alt="${cap}" loading="lazy"></figure>`).join("");
  $("study-antenna").insertBefore(row, $("study-antenna").querySelector("h3"));
}

pipeline(); scoreboard(); decisions(); lightbox();
charts(); stories(); pattern3d(); antennaExtra();

import * as E from "./engine.js";

const $ = (id) => document.getElementById(id);
// The site (origin, hub position, airports, optional basemap) comes from
// sites/<name>/site.json; ?site=<name> picks one, default "example" (synthetic).
const SITE = (new URLSearchParams(location.search).get("site") || "example").replace(/[^A-Za-z0-9_-]/g, "");
const SITE_BASE = `sites/${SITE}/`;
let site = null;
const originName = () => (site && site.origin && site.origin.name) || "origin";
const TONAL = new Set(["helicopter", "piston", "turboprop", "quiet", "drone"]);

const st = {
  ds: null, aircraft: [], sim: null, simT: 8 * 3600, playing: false, speed: 20,
  view: { cx: 0, cy: 0, s: 0.045 }, sel: null, drawing: null, dark: [], nodes: [], hub: null,
  spacing: 1750, hidePct: 0, drawAlt: 250, drawSpeed: 50, hist: null, origin: null, running: false,
};
let basemap = null, basemapMeta = null;

// ------------------------------------------------------------------------------- geo
function toXY(lat, lon) {
  const o = st.origin;
  return { x: (lon - o.lon) * 111320 * Math.cos(o.lat * Math.PI / 180), y: (lat - o.lat) * 110540 };
}
function toLatLon(x, y) {
  const o = st.origin;
  return { lat: o.lat + y / 110540, lon: o.lon + x / (111320 * Math.cos(o.lat * Math.PI / 180)) };
}
function mercToLatLon(X, Y, z) {
  const n = 256 * 2 ** z;
  return { lon: X / n * 360 - 180, lat: Math.atan(Math.sinh(Math.PI * (1 - 2 * Y / n))) * 180 / Math.PI };
}
const hhmmss = (t) => { t = Math.max(0, Math.floor(t)); const h = Math.floor(t / 3600), m = Math.floor(t / 60) % 60, s = t % 60; return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`; };
const fmt = (v, d = 0) => (v == null || !Number.isFinite(v) ? "–" : v.toFixed(d));

// ------------------------------------------------------------------------------- controls
const SIM_SLIDERS = {
  windMs: (v) => `${v} m/s`, windFromDeg: (v) => `${v}°`, gustDb: (v) => `${v} dB`, tempC: (v) => `${v} °C`,
  groundMaxDb: (v) => `${v} dB`, fadingSigmaDb: (v) => `${v} dB`, mics: (v) => (v == 2 ? "2 (wind −10 dB)" : "1"),
  micToleranceDb: (v) => `±${v} dB`, toneThrDb: (v) => `${v} dB`, ambientDbHz: (v) => `${v} dB/Hz`,
  sf: (v) => `SF${v}`, txDbm: (v) => `${v} dBm`, extraLossDb: (v) => `${v} dB`, hubRadios: (v) => `${v}`,
  packetSec: (v) => `${v} s`, windowSec: (v) => `${v} s`, maxSigmaM: (v) => `${v} m`, confirmHits: (v) => `${v}`,
};
const LOCAL_SLIDERS = {
  spacing: (v) => `${(v / 1000).toFixed(2)} km`, hidePct: (v) => `${v} %`, drawAlt: (v) => `${v} m`,
  drawSpeed: (v) => `${v} m/s (${Math.round(v * 1.944)} kt)`,
};
function initControls() {
  for (const [k, f] of Object.entries(SIM_SLIDERS)) {
    const el = $(k); el.value = E.DEFAULTS[k]; $(`o-${k}`).textContent = f(el.value);
    el.addEventListener("input", () => {
      $(`o-${k}`).textContent = f(el.value);
      st.sim.setParams({ [k]: Number(el.value) });
      if (k === "micToleranceDb") for (const n of st.nodes) n.gainTrue = null, st.sim.ensureNode(n);
      loraInfo();
    });
  }
  $("nodeMount").value = E.DEFAULTS.nodeMount;
  $("nodeMount").addEventListener("change", () => { st.sim.setParams({ nodeMount: $("nodeMount").value }); loraInfo(); });
  $("bwKHz").value = String(E.DEFAULTS.bwKHz);
  $("bwKHz").addEventListener("change", () => { st.sim.setParams({ bwKHz: Number($("bwKHz").value) }); loraInfo(); });
  for (const [k, f] of Object.entries(LOCAL_SLIDERS)) {
    const el = $(k); el.value = st[k]; $(`o-${k}`).textContent = f(el.value);
    el.addEventListener("input", () => {
      $(`o-${k}`).textContent = f(el.value); st[k] = Number(el.value);
      if (k === "hidePct") applyHide();
    });
  }
  for (const k of ["useCalibration", "hubKnowsWind"]) {
    $(k).checked = E.DEFAULTS[k];
    $(k).addEventListener("change", () => st.sim.setParams({ [k]: $(k).checked }));
  }
  $("relayout").onclick = () => placeNodes($("layout").value);
  $("play").onclick = togglePlay;
  $("speed").onchange = () => (st.speed = Number($("speed").value));
  $("draw").onclick = () => {
    st.drawing = st.drawing ? null : [];
    $("draw").classList.toggle("on", !!st.drawing);
    $("drawhint").textContent = st.drawing ? "Click waypoints; double-click to finish (Esc cancels)." : 'Click "Draw path", click waypoints on the map, double-click to finish. The aircraft starts now.';
  };
  $("runday").onclick = runDay;
  $("day").onchange = () => loadDay($("day").value);
  const showTab = (name) => {
    document.querySelectorAll(".tab").forEach((x) => x.classList.toggle("on", x.dataset.tab === name));
    document.querySelectorAll(".tabpane").forEach((p) => p.classList.toggle("on", p.id === `tab-${name}`));
    if (name === "sim") resize();
  };
  document.querySelectorAll(".tab").forEach((b) => (b.onclick = () => { history.replaceState(null, "", b.dataset.tab === "sim" ? location.pathname + location.search : `#${b.dataset.tab}`); showTab(b.dataset.tab); }));
  if (["#boards", "#about"].includes(location.hash)) showTab(location.hash.slice(1));
  addEventListener("keydown", (e) => {
    if (e.target.tagName === "INPUT" || e.target.tagName === "SELECT") return;
    if (e.code === "Space") { e.preventDefault(); togglePlay(); }
    if (e.code === "Escape" && st.drawing) $("draw").click();
  });
}
function togglePlay() { st.playing = !st.playing; $("play").textContent = st.playing ? "❚❚" : "▶"; }

function loraInfo() {
  const P = st.sim.P, b = E.packetBytes(P), air = E.loraAirtimeMs(b, P.sf, P.bwKHz);
  const dwell = P.bwKHz < 500 && air > 400 ? ' <span class="bad">over the 400 ms US915 dwell limit</span>' : "";
  $("lorainfo").innerHTML = `${b}-byte report → ${air.toFixed(1)} ms on air; sensitivity ${E.loraSensDbm(P.sf, P.bwKHz).toFixed(0)} dBm.${dwell}`;
}

// ------------------------------------------------------------------------------- data
async function init() {
  initControls();
  site = await fetch(`${SITE_BASE}site.json`).then((r) => r.json());
  st.origin = { lat: site.origin.lat, lon: site.origin.lon };
  const idx = await fetch(`${SITE_BASE}data/index.json`).then((r) => r.json());
  if (site.basemap) { basemapMeta = site.basemap; basemap = new Image(); basemap.src = SITE_BASE + site.basemap.image; }
  $("sitename").textContent = site.name || SITE;
  for (const d of idx) {
    const o = document.createElement("option"); o.value = d.date;
    const c = d.classes || {};
    o.textContent = `${d.date} — ${d.aircraft} aircraft`;
    o.dataset.info = Object.entries(c).map(([k, v]) => `${v} ${k}`).join(", ");
    $("day").append(o);
  }
  $("day").value = idx[0].date;
  setupMap();
  await loadDay(idx[0].date);
  renderAbout();
  renderBoards();
  requestAnimationFrame(frame);
}

async function loadDay(date) {
  const ds = await fetch(`${SITE_BASE}data/${date}.json`).then((r) => r.json());
  st.ds = ds;
  $("dayinfo").textContent = $("day").selectedOptions[0].dataset.info;
  st.aircraft = E.prepareAircraft(ds);
  st.dark = [];
  st.hub = st.hub || { x: site.hub.x, y: site.hub.y, name: site.hub.name || "Hub" };
  if (!st.nodes.length) placeNodes("g3", false);
  const P = st.sim ? st.sim.P : {};
  st.sim = new E.Sim(st.aircraft, st.nodes, st.hub, P);
  applyHide();
  buildHistogram();
  // URL options: ?t=HH:MM&speed=60&play=1&hide=50&zoom=0.02
  const q = new URLSearchParams(location.search);
  const tq = q.get("t");
  seek(tq ? tq.split(":").reduce((a, v) => a * 60 + Number(v), 0) * (tq.split(":").length === 2 ? 60 : 1) : 8 * 3600);
  if (q.get("hide")) { st.hidePct = Number(q.get("hide")); $("hidePct").value = st.hidePct; $("o-hidePct").textContent = `${st.hidePct} %`; applyHide(); }
  if (q.get("speed")) { st.speed = Number(q.get("speed")); $("speed").value = q.get("speed"); }
  if (q.get("zoom")) st.view.s = Number(q.get("zoom"));
  if (q.get("warm")) { st.sim.advance(st.simT + Number(q.get("warm")), 1e7); st.simT = st.sim.t; }
  if (q.get("play") && !st.playing) togglePlay();
  loraInfo();
  renderDarkList();
}

function placeNodes(kind, reset = true) {
  const sp = st.spacing;
  let nodes;
  if (kind === "g4") nodes = E.gridNodes(0, 0, sp, 4, 4);
  else if (kind === "g2") nodes = E.gridNodes(0, 0, sp, 2, 2);
  else if (kind === "ring") {
    nodes = [{ id: 1, name: "N1", x: 0, y: 0 }];
    for (let k = 0; k < 8; k++) nodes.push({ id: k + 2, name: `N${k + 2}`, x: Math.round(sp * 1.4 * Math.sin(k * Math.PI / 4)), y: Math.round(sp * 1.4 * Math.cos(k * Math.PI / 4)) });
  } else nodes = E.gridNodes(0, 0, sp, 3, 3);
  st.nodes.splice(0, st.nodes.length, ...nodes);
  if (st.sim && reset) { st.sim.nodes = st.nodes; seek(st.simT); }
}

function applyHide() {
  for (const ac of st.aircraft) {
    if (ac.synthetic) continue;
    const low = ac.segs.some((s) => s.p.some((p) => p[3] < 3000 && Math.hypot(p[1], p[2]) < 20000));
    ac.dark = low && E.hash01(ac.seed, 77) < st.hidePct / 100;
  }
}

function buildHistogram() {
  const bins = new Array(288).fill(0).map(() => new Set());
  for (const ac of st.aircraft) for (const s of ac.segs) for (const p of s.p) {
    if (p[3] < 6000 && Math.hypot(p[1], p[2]) < 15000) bins[Math.min(287, Math.floor(p[0] / 300))].add(ac.id);
  }
  st.hist = bins.map((b) => b.size);
}

function seek(t) {
  st.simT = Math.max(0, Math.min(86399, t));
  st.sim.reset(st.simT - 90);
  st.sim.advance(st.simT, 1e6);
}

function renderDarkList() {
  $("darklist").innerHTML = st.dark.map((ac) => `<div><span class="darkc">${ac.reg}</span><span>${ac.cls} · ${Math.round(ac.segs[0].p[0][3])} m · ${hhmmss(ac.t0)}</span></div>`).join("");
}

function addSynthetic(points) {
  const id = st.aircraft.length;
  const ac = E.syntheticAircraft(id, $("drawCls").value, points, st.drawAlt, st.drawSpeed, st.simT);
  ac.reg = `DARK-${st.dark.length + 1}`;
  st.aircraft.push(ac); st.dark.push(ac);
  renderDarkList();
}

// ------------------------------------------------------------------------------- map
let cv, ctx, W = 0, H = 0, dpr = 1, drag = null, hover = null;
function setupMap() {
  cv = $("map"); ctx = cv.getContext("2d");
  addEventListener("resize", resize); resize();
  cv.addEventListener("wheel", (e) => {
    e.preventDefault();
    const r = cv.getBoundingClientRect(), mx = e.clientX - r.left, my = e.clientY - r.top;
    const w = screenToWorld(mx, my), k = Math.exp(-e.deltaY * 0.0015);
    st.view.s = Math.min(Math.max(st.view.s * k, 0.0015), 2);
    const w2 = screenToWorld(mx, my);
    st.view.cx += w.x - w2.x; st.view.cy += w.y - w2.y;
  }, { passive: false });
  cv.addEventListener("mousedown", (e) => {
    const r = cv.getBoundingClientRect(), mx = e.clientX - r.left, my = e.clientY - r.top, w = screenToWorld(mx, my);
    if (st.drawing) { st.drawing.push([w.x, w.y]); return; }
    const hit = hitTest(mx, my);
    if (hit && hit.type === "node" && e.altKey) {
      st.nodes.splice(st.nodes.indexOf(hit.obj), 1); return;
    }
    if (!hit && e.shiftKey) {
      const id = Math.max(0, ...st.nodes.map((n) => n.id)) + 1;
      const n = { id, name: `N${id}`, x: Math.round(w.x), y: Math.round(w.y) };
      st.nodes.push(n); st.sim.ensureNode(n); return;
    }
    if (hit && (hit.type === "node" || hit.type === "hub")) { drag = { type: "obj", obj: hit.obj, moved: false }; st.sel = hit; return; }
    if (hit) { st.sel = hit; drag = null; return; }
    drag = { type: "pan", mx, my, cx: st.view.cx, cy: st.view.cy };
    cv.style.cursor = "grabbing";
  });
  addEventListener("mousemove", (e) => {
    const r = cv.getBoundingClientRect(), mx = e.clientX - r.left, my = e.clientY - r.top;
    if (!drag) { hover = { mx, my }; return; }
    if (drag.type === "pan") { st.view.cx = drag.cx - (mx - drag.mx) / st.view.s; st.view.cy = drag.cy + (my - drag.my) / st.view.s; }
    else { const w = screenToWorld(mx, my); drag.obj.x = Math.round(w.x); drag.obj.y = Math.round(w.y); drag.moved = true; }
  });
  addEventListener("mouseup", () => { drag = null; cv.style.cursor = "grab"; });
  cv.addEventListener("dblclick", () => {
    if (!st.drawing) return;
    const pts = st.drawing.filter((p, i, a) => i === 0 || Math.hypot(p[0] - a[i - 1][0], p[1] - a[i - 1][1]) > 50);
    if (pts.length >= 2) addSynthetic(pts);
    $("draw").click();
  });
  const tl = $("timeline");
  tl.addEventListener("mousedown", (e) => {
    const r = tl.getBoundingClientRect();
    seek((e.clientX - r.left) / r.width * 86400);
  });
}
function resize() {
  if (!cv) return;
  dpr = devicePixelRatio || 1;
  const r = cv.getBoundingClientRect(); W = r.width; H = r.height;
  cv.width = W * dpr; cv.height = H * dpr;
  const tl = $("timeline"), tr = tl.getBoundingClientRect(); tl.width = tr.width * dpr; tl.height = tr.height * dpr;
}
const worldToScreen = (x, y) => ({ x: W / 2 + (x - st.view.cx) * st.view.s, y: H / 2 - (y - st.view.cy) * st.view.s });
const screenToWorld = (sx, sy) => ({ x: st.view.cx + (sx - W / 2) / st.view.s, y: st.view.cy - (sy - H / 2) / st.view.s });

function hitTest(mx, my) {
  const near = (x, y, r = 10) => { const p = worldToScreen(x, y); return Math.hypot(p.x - mx, p.y - my) < r; };
  for (const n of st.nodes) if (near(n.x, n.y)) return { type: "node", obj: n };
  if (near(st.hub.x, st.hub.y, 12)) return { type: "hub", obj: st.hub };
  for (const f of visibleFits()) if (near(f.p[0], f.p[1], 9)) return { type: "fit", obj: f };
  for (const ac of visibleAircraft()) { const p = E.posAt(ac, st.simT); if (p && near(p.x, p.y, 10)) return { type: "ac", obj: ac }; }
  return null;
}
function visibleAircraft() {
  const out = [];
  for (const ac of st.sim.active || []) {
    if (ac.dark && !$("showDarkTruth").checked) continue;
    const p = E.posAt(ac, st.simT);
    if (!p) continue;
    if (p.z > 6000 && !$("showHigh").checked) continue;
    out.push(ac);
  }
  return out;
}
const visibleFits = () => st.sim.hubTracks.filter((f) => st.simT - f.T < 25);

const css = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
const isDark = () => matchMedia("(prefers-color-scheme: dark)").matches;

function drawMap() {
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.fillStyle = css("--map"); ctx.fillRect(0, 0, W, H);
  const text = css("--text"), muted = css("--muted"), accent = css("--accent"), darkc = css("--dark");
  // basemap
  if (basemap && basemap.complete && basemapMeta) {
    const z = basemapMeta.zoom, X0 = basemapMeta.tx0 * 256, Y0 = basemapMeta.ty0 * 256;
    const a = mercToLatLon(X0, Y0, z), b = mercToLatLon(X0 + basemapMeta.w, Y0 + basemapMeta.h, z);
    const pa = worldToScreen(toXY(a.lat, a.lon).x, toXY(a.lat, a.lon).y), pb = worldToScreen(toXY(b.lat, b.lon).x, toXY(b.lat, b.lon).y);
    ctx.save(); ctx.globalAlpha = 0.5;
    if (isDark()) ctx.filter = "invert(1) hue-rotate(180deg) brightness(0.75) contrast(0.9)";
    ctx.imageSmoothingEnabled = true;
    ctx.drawImage(basemap, pa.x, pa.y, pb.x - pa.x, pb.y - pa.y);
    ctx.restore();
  }
  // scale bar
  const km = [0.5, 1, 2, 5, 10, 20, 50].find((k) => k * 1000 * st.view.s > 80) || 50;
  ctx.strokeStyle = text; ctx.fillStyle = text; ctx.lineWidth = 2;
  ctx.beginPath(); ctx.moveTo(W - 20 - km * 1000 * st.view.s, H - 20); ctx.lineTo(W - 20, H - 20); ctx.stroke();
  ctx.font = "11px system-ui"; ctx.textAlign = "right"; ctx.fillText(`${km} km`, W - 20, H - 26);
  // airports
  ctx.textAlign = "left";
  for (const ap of site.airports || []) {
    const p = worldToScreen(ap.x, ap.y);
    ctx.strokeStyle = muted; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.arc(p.x, p.y, 6, 0, 7); ctx.moveTo(p.x - 9, p.y); ctx.lineTo(p.x + 9, p.y); ctx.stroke();
    ctx.fillStyle = muted; ctx.fillText(ap.name, p.x + 9, p.y - 7);
  }
  const P = st.sim.P;
  // audible range rings
  if ($("showRange").checked) {
    ctx.strokeStyle = "rgba(245,165,36,.35)"; ctx.lineWidth = 1; ctx.setLineDash([3, 4]);
    for (const n of st.nodes) {
      const r = audibleRange(n);
      const p = worldToScreen(n.x, n.y); ctx.beginPath(); ctx.arc(p.x, p.y, r * st.view.s, 0, 7); ctx.stroke();
    }
    ctx.setLineDash([]);
  }
  // LoRa links + packet pulses
  const hubS = worldToScreen(st.hub.x, st.hub.y);
  if ($("showLinks").checked) {
    const recent = new Map();
    for (const pk of st.sim.packets) if (st.simT - pk.t < 1.5 && pk.t <= st.simT + 0.5) recent.set(pk.node, pk);
    for (const n of st.nodes) {
      const m = E.linkMarginDb(P, Math.hypot(n.x - st.hub.x, n.y - st.hub.y), E.bearingDeg(n, st.hub));
      const p = worldToScreen(n.x, n.y), pk = recent.get(n.id);
      ctx.strokeStyle = m < 0 ? css("--bad") : m < 10 ? css("--warn") : css("--ok");
      ctx.globalAlpha = pk ? 0.95 : 0.22; ctx.lineWidth = pk ? 2.5 : 1;
      if (pk && pk.lost) ctx.strokeStyle = css("--bad");
      ctx.beginPath(); ctx.moveTo(p.x, p.y); ctx.lineTo(hubS.x, hubS.y); ctx.stroke();
    }
    ctx.globalAlpha = 1;
  }
  // aircraft
  const heard = heardMap();
  for (const ac of visibleAircraft()) {
    const p = E.posAt(ac, st.simT), s = worldToScreen(p.x, p.y);
    const col = ac.dark ? darkc : (E.CLASSES[ac.cls] || E.CLASSES.unknown).color;
    if ($("showTrails").checked) {
      ctx.strokeStyle = col; ctx.globalAlpha = 0.35; ctx.lineWidth = 1.2; ctx.beginPath();
      for (let k = 120; k >= 0; k -= 6) { const q = E.posAt(ac, st.simT - k); if (!q) continue; const qs = worldToScreen(q.x, q.y); ctx.lineTo(qs.x, qs.y); }
      ctx.stroke(); ctx.globalAlpha = 1;
    }
    const h = heard.get(ac.id);
    if (h && $("showHeard").checked) {
      const e = worldToScreen(h.x, h.y);
      ctx.strokeStyle = col; ctx.setLineDash([2, 3]); ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(e.x, e.y); ctx.lineTo(s.x, s.y); ctx.stroke(); ctx.setLineDash([]);
      ctx.beginPath(); ctx.arc(e.x, e.y, 4, 0, 7); ctx.stroke();
    }
    const ang = Math.atan2(p.vx, p.vy), sz = st.sel && st.sel.obj === ac ? 9 : 7;
    ctx.save(); ctx.translate(s.x, s.y); ctx.rotate(ang);
    ctx.fillStyle = col; ctx.globalAlpha = h ? 1 : 0.55;
    ctx.beginPath(); ctx.moveTo(0, -sz); ctx.lineTo(sz * 0.65, sz * 0.7); ctx.lineTo(0, sz * 0.35); ctx.lineTo(-sz * 0.65, sz * 0.7); ctx.closePath(); ctx.fill();
    if (ac.dark) { ctx.strokeStyle = text; ctx.lineWidth = 1; ctx.stroke(); }
    ctx.restore();
    if (st.view.s > 0.02 || h) {
      ctx.fillStyle = text; ctx.globalAlpha = h ? 0.95 : 0.5; ctx.font = "11px system-ui";
      ctx.fillText(`${ac.reg || ac.cs || ac.hex} ${Math.round(p.z)} m`, s.x + 9, s.y + 3); ctx.globalAlpha = 1;
    }
  }
  // nodes
  const lastObs = (n) => { const a = st.sim.obs.get(n.id); return a && a[a.length - 1]; };
  for (const n of st.nodes) {
    const p = worldToScreen(n.x, n.y), o = lastObs(n);
    const hearing = o && (o.tones.length || o.truth.some((x) => x.heardBb));
    ctx.fillStyle = hearing ? accent : css("--panel2"); ctx.strokeStyle = text; ctx.lineWidth = st.sel && st.sel.obj === n ? 2.5 : 1.2;
    ctx.beginPath(); ctx.arc(p.x, p.y, 7, 0, 7); ctx.fill(); ctx.stroke();
    if (o) for (let i = 0; i < o.tones.length; i++) { ctx.fillStyle = accent; ctx.fillRect(p.x + 9 + i * 4, p.y + 4 - Math.min(o.tones[i].snr, 30) * 0.6, 3, Math.min(o.tones[i].snr, 30) * 0.6); }
    ctx.fillStyle = text; ctx.font = "11px system-ui"; ctx.fillText(n.name, p.x - 8, p.y - 11);
  }
  // hub
  ctx.fillStyle = text; ctx.fillRect(hubS.x - 7, hubS.y - 7, 14, 14);
  ctx.fillStyle = css("--map"); ctx.fillRect(hubS.x - 3, hubS.y - 3, 6, 6);
  ctx.fillStyle = text; ctx.fillText("Hub · ADS-B + LoRa", hubS.x + 11, hubS.y + 4);
  // rejected fits
  if ($("showRejected").checked) {
    ctx.strokeStyle = muted; ctx.lineWidth = 1;
    for (const f of st.sim.rejectedRecent || []) { const p = worldToScreen(f.p[0], f.p[1]); ctx.beginPath(); ctx.moveTo(p.x - 4, p.y - 4); ctx.lineTo(p.x + 4, p.y + 4); ctx.moveTo(p.x + 4, p.y - 4); ctx.lineTo(p.x - 4, p.y + 4); ctx.stroke(); }
  }
  // hub fits
  for (const f of visibleFits()) {
    const p = worldToScreen(f.p[0], f.p[1]), age = st.simT - f.T, a = Math.max(0.25, 1 - age / 25);
    const col = f.dark ? darkc : accent;
    ctx.globalAlpha = a; ctx.strokeStyle = col; ctx.fillStyle = col; ctx.lineWidth = 1.5;
    ctx.beginPath(); ctx.arc(p.x, p.y, Math.max(4, f.sigH * st.view.s), 0, 7); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(p.x - 6, p.y); ctx.lineTo(p.x + 6, p.y); ctx.moveTo(p.x, p.y - 6); ctx.lineTo(p.x, p.y + 6); ctx.stroke();
    const v = worldToScreen(f.p[0] + f.p[3] * 20, f.p[1] + f.p[4] * 20);
    ctx.beginPath(); ctx.moveTo(p.x, p.y); ctx.lineTo(v.x, v.y); ctx.stroke();
    if (f.dark && f.confirmed) { ctx.beginPath(); ctx.arc(p.x, p.y, 4, 0, 7); ctx.fill(); }
    if (age < 11) { ctx.font = "11px system-ui"; ctx.fillText(`${f.dark ? (f.confirmed ? "DARK " : "dark? ") : ""}${Math.round(f.p[2])} m`, p.x + 8, p.y - 8); }
    ctx.globalAlpha = 1;
  }
  // path being drawn
  if (st.drawing && st.drawing.length) {
    ctx.strokeStyle = darkc; ctx.lineWidth = 2; ctx.setLineDash([6, 4]); ctx.beginPath();
    for (const [x, y] of st.drawing) { const p = worldToScreen(x, y); ctx.lineTo(p.x, p.y); }
    if (hover) ctx.lineTo(hover.mx, hover.my);
    ctx.stroke(); ctx.setLineDash([]);
  }
}

// per aircraft: emission point heard by the node with the best SNR right now
function heardMap() {
  const m = new Map();
  for (const n of st.nodes) {
    const a = st.sim.obs.get(n.id), o = a && a[a.length - 1];
    if (!o) continue;
    for (const x of o.truth) {
      if (!x.heardTone && !x.heardBb) continue;
      const snr = Math.max(x.snrT ?? -99, x.snrB ?? -99), cur = m.get(x.ac);
      if (!cur || snr > cur.snr) m.set(x.ac, { x: x.x, y: x.y, snr, te: x.te, n: (cur ? cur.n : 0) + 1 });
      else cur.n++;
    }
  }
  return m;
}

function audibleRange(n) {
  const P = st.sim.P, z = 300, f = 88;
  const N = E.noiseDbHz(P, f, P.windMs, n.exposureDb || 0) + 6;
  let lo = 50, hi = 40000;
  for (let i = 0; i < 30; i++) {
    const d = (lo + hi) / 2, r = Math.hypot(d, z), elev = Math.atan2(z, d) * 180 / Math.PI;
    const L = 118 - 20 * Math.log10(r) - E.absorbDbKm(f) * r / 1000 - P.groundMaxDb * Math.max(0, 1 - elev / P.groundFadeDeg);
    if (L - N > P.toneThrDb) lo = d; else hi = d;
  }
  return lo;
}

function drawTimeline() {
  const tl = $("timeline"), c = tl.getContext("2d"), w = tl.width, h = tl.height;
  c.setTransform(1, 0, 0, 1, 0, 0); c.clearRect(0, 0, w, h);
  if (!st.hist) return;
  const mx = Math.max(...st.hist, 1), bw = w / st.hist.length;
  c.fillStyle = css("--muted"); c.globalAlpha = 0.6;
  st.hist.forEach((v, i) => { const bh = (v / mx) * (h - 6); c.fillRect(i * bw, h - bh, Math.max(bw - 0.5, 0.5), bh); });
  c.globalAlpha = 1; c.fillStyle = css("--muted"); c.font = `${10 * dpr}px system-ui`;
  for (let hr = 0; hr <= 24; hr += 3) c.fillText(String(hr).padStart(2, "0"), hr / 24 * w + 2, 10 * dpr);
  c.fillStyle = css("--accent"); c.fillRect(st.simT / 86400 * w - dpr, 0, 2 * dpr, h);
  for (const a of st.sim.stats.alarms) { c.fillStyle = a.real ? css("--dark") : css("--bad"); c.fillRect(a.T / 86400 * w - dpr, h - 5 * dpr, 2 * dpr, 5 * dpr); }
}

// ------------------------------------------------------------------------------- panels
function renderStats() {
  const S = st.sim.stats, P = st.sim.P, hrs = Math.max(S.simSec / 3600, 1e-6);
  const rows = Object.entries(S.byClass).sort((a, b) => b[1].opp - a[1].opp).map(([cls, s]) => {
    const pct = s.opp ? (100 * s.hit) / s.opp : NaN;
    return `<tr><td><i style="display:inline-block;width:8px;height:8px;border-radius:50%;background:${(E.CLASSES[cls] || E.CLASSES.unknown).color};margin-right:5px"></i>${cls}</td><td>${s.opp}</td><td>${fmt(pct)}%</td><td>${fmt(E.median(s.errH))}</td><td>${fmt(E.median(s.errZ))}</td></tr>`;
  }).join("");
  const lost = Object.values(S.lost).reduce((a, b) => a + b, 0);
  const util = S.simSec ? (100 * S.airtime) / (S.simSec * P.hubRadios) : 0;
  const nodeMw = st.nodes.length ? st.nodes.reduce((s, n) => s + P.nodeBaseMw + ((S.txByNode[n.id] || 0) / Math.max(S.simSec, 1)) * 390, 0) / st.nodes.length : 0;
  const whDay = (nodeMw * 24) / 1000;
  const margins = st.nodes.map((n) => E.linkMarginDb(P, Math.hypot(n.x - st.hub.x, n.y - st.hub.y), E.bearingDeg(n, st.hub)));
  const calib = st.nodes.map((n) => `<tr><td>${n.name}</td><td>${fmt(n.gainTrue, 1)}</td><td>${fmt(st.sim.nodeOffset(n.id), 1)}</td><td>${(st.sim.calib.get(n.id) || { n: 0 }).n}</td></tr>`).join("");
  $("stats").innerHTML = `
    <h3>Hub results <span style="float:right;text-transform:none;letter-spacing:0">${hrs.toFixed(2)} h simulated <button id="rst" style="padding:1px 6px">reset</button></span></h3>
    <table><tr><th>Class</th><th title="Aircraft-windows heard by ≥ ${P.minNodes} nodes for ≥ 5 s">Heard</th><th>Located</th><th>Med err m</th><th>Alt err m</th></tr>${rows || '<tr><td colspan="5" class="hint">Press play.</td></tr>'}</table>
    <div class="kv" style="margin-top:8px">
      <span>Dark-aircraft alarms</span><span><b class="darkc">${S.alarmsTrue}</b> real · <b class="${S.alarmsFalse ? "bad" : ""}">${S.alarmsFalse}</b> false (${fmt(S.alarmsFalse / hrs, 1)}/h)</span>
      <span>Dark aircraft located</span><span>${S.darkHit} of ${S.darkOpp} windows</span>
      <span>Fits accepted / rejected</span><span>${S.fits} / ${S.rejected}</span>
    </div>
    <h3>LoRa</h3>
    <div class="kv">
      <span>Packets</span><span>${S.packets} · lost ${lost ? `<b class="bad">${lost}</b> (${Object.entries(S.lost).map(([k, v]) => `${v} ${k}`).join(", ")})` : 0}</span>
      <span>Channel use</span><span>${fmt(util, 2)} %</span>
      <span>Link margin worst / best</span><span class="${Math.min(...margins) < 0 ? "bad" : ""}">${fmt(Math.min(...margins))} / ${fmt(Math.max(...margins))} dB</span>
    </div>
    <h3>Node power</h3>
    <div class="kv">
      <span>Mean per node</span><span>${fmt(nodeMw, 1)} mW · ${fmt(whDay, 2)} Wh/day</span>
      <span>Dec. solar (2 W panel)</span><span class="${whDay < 1.2 ? "good" : "bad"}">≈ 1.2 Wh/day → ${whDay < 1.2 ? "covers it" : "short"}</span>
    </div>
    <details><summary class="hint" style="cursor:pointer">Mic gain calibration (true vs hub estimate, dB)</summary>
      <table><tr><th>Node</th><th>True</th><th>Est.</th><th>Events</th></tr>${calib}</table></details>`;
  $("rst").onclick = () => seek(st.simT);
  const al = S.alarms.slice().reverse();
  $("alarms").innerHTML = `<h3>Dark-aircraft alarms</h3>${al.length ? `<ul>${al.map((a, i) => `<li data-i="${i}"><span class="${a.real ? "darkc" : "bad"}">${a.real ? "real" : "false"}</span> ${hhmmss(a.T)} · ${a.kind} · ${Math.round(a.z)} m${a.real ? ` · ${st.aircraft[a.truth].reg}` : ""}</li>`).join("")}</ul>` : '<p class="hint">None yet. Hide some ADS-B or draw a dark aircraft.</p>'}`;
  $("alarms").querySelectorAll("li").forEach((li) => (li.onclick = () => { const a = al[li.dataset.i]; st.view.cx = a.x; st.view.cy = a.y; }));
}

function renderDetail() {
  const el = $("detail"), sel = st.sel;
  if (!sel) return;
  const P = st.sim.P;
  if (sel.type === "node") {
    const n = sel.obj, arr = st.sim.obs.get(n.id) || [], o = arr[arr.length - 1];
    const margin = E.linkMarginDb(P, Math.hypot(n.x - st.hub.x, n.y - st.hub.y), E.bearingDeg(n, st.hub));
    const heardRows = o ? o.truth.filter((x) => x.heardTone || x.heardBb).sort((a, b) => Math.max(b.snrT ?? -99, b.snrB) - Math.max(a.snrT ?? -99, a.snrB)).slice(0, 6).map((x) => {
      const ac = st.aircraft[x.ac];
      return `<tr><td class="${ac.dark ? "darkc" : ""}">${ac.reg || ac.hex}</td><td>${fmt(x.r / 1000, 1)}</td><td>${fmt(o.t - x.te, 1)}</td><td>${x.f ? fmt(x.f - ac.f0, 1) : "–"}</td><td>${fmt(Math.max(x.snrT ?? -99, x.snrB), 0)}</td></tr>`;
    }).join("") : "";
    el.innerHTML = `<h3>Node ${n.name}</h3>
      <div class="kv"><span>Position</span><span>${fmt(n.x / 1000, 2)}, ${fmt(n.y / 1000, 2)} km from ${originName()}</span>
      <span>Link to hub</span><span class="${margin < 0 ? "bad" : margin < 10 ? "warnc" : "good"}">${fmt(Math.hypot(n.x - st.hub.x, n.y - st.hub.y) / 1000, 1)} km · margin ${fmt(margin)} dB</span>
      <span>Mic gain true / est.</span><span>${fmt(n.gainTrue, 1)} / ${fmt(st.sim.nodeOffset(n.id), 1)} dB</span>
      <span>Noise 500 Hz band</span><span>${o ? fmt(o.noise, 1) : "–"} dB/Hz</span></div>
      <p class="hint" style="margin-bottom:0">Tones heard, last 3 min (Hz)</p><canvas class="chart" id="ch1"></canvas>
      <p class="hint" style="margin:0">Levels: broadband (line), noise (dashed), tones (dots)</p><canvas class="chart" id="ch2"></canvas>
      <table><tr><th>Heard now</th><th>km</th><th>delay s</th><th>Doppler Hz</th><th>SNR</th></tr>${heardRows || '<tr><td colspan="5" class="hint">nothing</td></tr>'}</table>`;
    drawNodeCharts(arr);
  } else if (sel.type === "hub") {
    el.innerHTML = `<h3>Hub</h3><p class="hint">Mains-powered Pi-class computer at the existing ADS-B receiver: 1090 MHz (hub board) + 978 MHz UAT (RTL-SDR), 1–3 LoRa radios. Drag it to try other sites.</p>`;
  } else if (sel.type === "ac") {
    const ac = sel.obj, p = E.posAt(ac, st.simT), h = heardMap().get(ac.id);
    el.innerHTML = `<h3 class="${ac.dark ? "darkc" : ""}">${ac.reg || ac.hex} ${ac.dark ? "(no ADS-B)" : ""}</h3>
      <div class="kv"><span>Type</span><span>${ac.model || "–"}</span><span>Class</span><span>${ac.cls}${ac.f0 ? ` · tone ${fmt(ac.f0, 1)} Hz` : " · broadband"}</span>
      <span>Callsign / hex</span><span>${ac.cs || "–"} / ${ac.hex}</span>
      ${p ? `<span>Height above ${originName()}</span><span>${Math.round(p.z)} m (${Math.round((p.z + (site.origin.ground_m || 0)) / 0.3048)} ft MSL)</span><span>Ground speed</span><span>${fmt(Math.hypot(p.vx, p.vy), 0)} m/s · climb ${fmt(p.vz, 1)} m/s</span>` : ""}
      <span>Heard by</span><span>${h ? `${h.n} node(s), best SNR ${fmt(h.snr)} dB, sound ${fmt(st.simT - h.te, 1)} s old` : "no node"}</span></div>`;
  } else if (sel.type === "fit") {
    const f = sel.obj, tr = f.truth != null ? st.aircraft[f.truth] : null;
    el.innerHTML = `<h3 class="${f.dark ? "darkc" : ""}">Hub fit · ${f.kind}${f.dark ? (f.confirmed ? " · DARK (confirmed)" : " · dark? (unconfirmed)") : ""}</h3>
      <div class="kv"><span>For time</span><span>${hhmmss(f.tc)} (${fmt(st.simT - f.tc)} s ago)</span>
      <span>Height</span><span>${Math.round(f.p[2])} m ± ${fmt(f.sig[2])}</span><span>Position σ</span><span>${fmt(f.sigH)} m</span>
      <span>Speed</span><span>${fmt(Math.hypot(f.p[3], f.p[4]))} m/s</span>${f.p[5] ? `<span>Tone f0</span><span>${fmt(f.p[5], 1)} Hz</span>` : ""}
      <span>Nodes</span><span>${f.nodes.length} · χ² ${fmt(f.chi, 2)}</span>
      <span>Truth (scoring only)</span><span>${tr ? `${tr.reg || tr.hex}: ${fmt(f.errH)} m off, alt ${fmt(f.errZ)} m` : '<b class="bad">no aircraft within match radius</b>'}</span>
      <span>Matched ADS-B</span><span>${f.adsb != null ? st.aircraft[f.adsb].reg || st.aircraft[f.adsb].hex : "none"}</span></div>`;
  }
}

function drawNodeCharts(arr) {
  const t1 = st.simT, t0 = t1 - 180, rows = arr.filter((r) => r.t >= t0);
  const c1 = $("ch1"), c2 = $("ch2");
  for (const c of [c1, c2]) { const r = c.getBoundingClientRect(); c.width = r.width * dpr; c.height = r.height * dpr; }
  const g1 = c1.getContext("2d"), w = c1.width, h = c1.height;
  let fs = rows.flatMap((r) => r.tones.map((t) => t.f));
  const fmin = fs.length ? Math.min(...fs) - 3 : 60, fmax = fs.length ? Math.max(...fs) + 3 : 140;
  const X = (t) => ((t - t0) / 180) * w, Y1 = (f) => h - ((f - fmin) / (fmax - fmin)) * h;
  g1.fillStyle = css("--muted"); g1.font = `${10 * dpr}px system-ui`; g1.fillText(`${fmax.toFixed(0)}`, 3, 11 * dpr); g1.fillText(`${fmin.toFixed(0)}`, 3, h - 3);
  for (const r of rows) for (const tn of r.tones) {
    let best = null; for (const x of r.truth) if (x.f && (!best || Math.abs(x.f - tn.f) < Math.abs(best.f - tn.f))) best = x;
    const ac = best ? st.aircraft[best.ac] : null;
    g1.fillStyle = ac ? (ac.dark ? css("--dark") : (E.CLASSES[ac.cls] || E.CLASSES.unknown).color) : css("--text");
    g1.fillRect(X(r.t) - dpr, Y1(tn.f) - dpr, 2.5 * dpr, 2.5 * dpr);
  }
  const g2 = c2.getContext("2d");
  const Ls = rows.flatMap((r) => [r.bb, r.noise, ...r.tones.map((t) => t.L)]);
  const lmin = Ls.length ? Math.min(...Ls) - 2 : 0, lmax = Ls.length ? Math.max(...Ls) + 2 : 60;
  const Y2 = (L) => h - ((L - lmin) / (lmax - lmin)) * h;
  g2.fillStyle = css("--muted"); g2.font = `${10 * dpr}px system-ui`; g2.fillText(`${lmax.toFixed(0)} dB`, 3, 11 * dpr); g2.fillText(`${lmin.toFixed(0)}`, 3, h - 3);
  g2.lineWidth = dpr;
  g2.strokeStyle = css("--link"); g2.beginPath(); rows.forEach((r) => g2.lineTo(X(r.t), Y2(r.bb))); g2.stroke();
  g2.setLineDash([4 * dpr, 3 * dpr]); g2.strokeStyle = css("--muted"); g2.beginPath(); rows.forEach((r) => g2.lineTo(X(r.t), Y2(r.noise))); g2.stroke(); g2.setLineDash([]);
  g2.fillStyle = css("--accent"); for (const r of rows) for (const tn of r.tones) g2.fillRect(X(r.t) - dpr, Y2(tn.L) - dpr, 2.5 * dpr, 2.5 * dpr);
}

function renderLegend() {
  const items = ["helicopter", "piston", "turboprop", "jet", "unknown"].map((k) => `<i style="background:${E.CLASSES[k].color}"></i>${E.CLASSES[k].label}`);
  $("legend").innerHTML = `${items.join("<br>")}<br><i style="background:var(--dark)"></i>No ADS-B (dark)<br><i style="background:var(--accent);border-radius:0;width:10px;height:2px;vertical-align:3px"></i>Hub fit (○ = σ)`;
}

// ------------------------------------------------------------------------------- whole-day run
async function runDay() {
  if (st.running) return;
  st.running = true; if (st.playing) togglePlay();
  const box = $("progress"); box.hidden = false;
  st.sim.reset(0);
  const tic = performance.now();
  while (st.sim.t < 86399) {
    st.sim.advance(Math.min(st.sim.t + 900, 86399), 1e6);
    box.firstElementChild.style.width = `${(st.sim.t / 86400) * 100}%`;
    box.lastElementChild.textContent = `Running ${$("day").value}: ${hhmmss(st.sim.t)} (${((performance.now() - tic) / 1000).toFixed(0)} s)`;
    await new Promise((r) => setTimeout(r, 0));
  }
  st.simT = 86399; box.hidden = true; st.running = false;
  renderStats();
}

// ------------------------------------------------------------------------------- about / boards
function renderAbout() {
  const C = Object.entries(E.CLASSES).map(([k, c]) => `<tr><td>${c.label}</td><td>${c.tone ? `${c.tone[0]}–${c.tone[1]} Hz` : "none (broadband)"}</td><td>${c.Lt ?? "–"}</td><td>${c.Lb}</td></tr>`).join("");
  const D = E.DEFAULTS;
  $("about").innerHTML = `
  <h2>What this simulates</h2>
  <p>ADS-B tracks are treated as sound sources. The bundled example site uses synthetic tracks (<code>tools/synth_tracks.py</code>); <code>tools/extract_tracks.py</code> turns your own dump1090 SBS recordings into a local site (see the README). A network of solar sensor nodes, each with one or two microphones, listens. Every second a node reports the tones it hears (frequency and level, up to ${D.maxTones}) and one broadband level. Every ${D.packetSec} s it sends those reports to the hub by LoRa. The hub sees only the packets that arrive. It fits a straight-line, constant-speed source to the levels and Doppler-shifted tones, then compares each fit with ADS-B. Fits with no ADS-B aircraft nearby that are confirmed by consecutive windows raise a <b>dark-aircraft alarm</b>.</p>
  <p>The true aircraft positions are used only for scoring: the "Located" and error columns, and real/false labels on alarms. The hub's fitting never sees them. Calibration uses ADS-B positions, which a real hub would have too.</p>
  <h2>Physics on the node side</h2>
  <ul>
    <li><b>Retarded time:</b> a node hears where the aircraft <i>was</i>, solved iteratively with the wind-corrected speed of sound (${E.soundSpeed(D.tempC).toFixed(1)} m/s at ${D.tempC} °C). The dashed line on the map joins the emission point to the current position.</li>
    <li><b>Doppler:</b> f = f0 / (1 − v·u / c).</li>
    <li><b>Level:</b> source level − 20 log r − absorption(f)·r − ground effect (up to ${D.groundMaxDb} dB at grazing angles, gone above ${D.groundFadeDeg}°) + slow fading (σ ${D.fadingSigmaDb} dB, about 10 s correlation) + the node's mic gain error (±${D.micToleranceDb} dB). Climbing aircraft below 3 km get +${D.climbBoostDb} dB.</li>
    <li><b>Noise:</b> ambient ${D.ambientDbHz} dB/Hz at 100 Hz, falling 3 dB/octave, plus wind noise ${D.windNoiseDbHz} dB/Hz at 5 m/s (scales as 50 log v, falls 6 dB/octave). Two mics remove 10 dB of wind noise. Gusts and site exposure vary per node.</li>
    <li><b>Detection:</b> a tone needs ${D.toneThrDb} dB SNR in a 4 Hz bin. Tones closer than 2 Hz merge.</li>
  </ul>
  <table><tr><th>Class</th><th>Tracked tone</th><th>Tone level dB re 1 m (4 Hz bin)</th><th>Broadband dB/Hz re 1 m (250–750 Hz)</th></tr>${C}</table>
  <h2>Radio</h2>
  <p>Airtime from the Semtech LoRa formula (preamble 8, CR 4/5, CRC on, explicit header). Sensitivity is −174 + 10 log BW + 6 dB NF + the required SNR for the SF. The link uses free-space loss at 915 MHz plus an adjustable terrain/foliage loss (default ${D.extraLossDb} dB) with a ${D.antDbi} dBi hub antenna. The node antenna uses the horizon pattern from the openEMS case study (Simulations page): about 1.5–1.8 dBi on average, falling to about −2 dBi toward the steel pole when the pole continues above the case. Mounting the node at the pole top removes that shadow. Each node picks a random slot inside each ${D.packetSec} s window. Packets on the same channel that overlap are lost, unless one is ≥ 6 dB stronger (capture). A node with nothing to report sends a heartbeat every ${D.heartbeatSec / 60} min. Node power is ${D.nodeBaseMw} mW plus about 390 mW while transmitting at +20 dBm. <b>[verify]</b> The 500 kHz channel is assumed to fall under FCC 15.247 digital modulation, with no 400 ms dwell limit.</p>
  <h2>Hub</h2>
  <ul>
    <li>Every ${D.fitEverySec} s it fits the last ${D.windowSec} s of delivered data, one packet interval behind real time.</li>
    <li>Per-node tone tracks (continuity in frequency) are seeded by the strongest. Other nodes' tracks within ±8 % in frequency are associated, one per node. A 7-parameter source (x, y, z, vx, vy, f0, level) is fitted with Levenberg–Marquardt from 8 starting headings, with retarded time and Doppler in the model. Tracks that don't fit are pruned and the source refitted.</li>
    <li><b>Broadband (jets):</b> one source per window, fitted from level excess over each node's noise floor.</li>
    <li><b>Gates:</b> position σ < ${D.maxSigmaM} m, within ${D.maxNodeDistM / 1000} km of a node that heard it, and confirmation by ${D.confirmHits} consecutive fits that agree with predicted motion.</li>
    <li><b>Calibration:</b> for fits that match an ADS-B aircraft, the per-node level residual against the true position updates that node's gain offset.</li>
    <li><b>Wind:</b> unknown to the hub unless "Hub knows the wind" is ticked.</li>
  </ul>
  <h2>Known simplifications</h2>
  <ul>
    <li>Flat ground at the site origin's elevation, so no terrain shadowing or mountain reflections.</li>
    <li>No refraction from temperature or wind gradients.</li>
    <li>One tracked tone per tonal aircraft.</li>
    <li>Engine directivity is folded into fading.</li>
    <li>Jets only as broadband, one at a time.</li>
    <li>Aircraft that are not in the FAA registry are "unknown" and modelled as jets.</li>
    <li>ADS-B positions are taken as truth, although they are 4 s samples interpolated linearly.</li>
  </ul>
  <p>Full system design: <a href="../DESIGN.md">DESIGN.md</a> · boards: <a href="../boards/README.md">boards/README.md</a></p>`;
}

async function renderBoards() {
  const el = $("boards");
  let data = null;
  try { const r = await fetch("boards/boards.json", { cache: "no-store" }); if (r.ok) data = await r.json(); } catch {}
  const img = (f, alt) => `<div class="svgbox"><img src="boards/${f}" alt="${alt}" onerror="this.parentElement.outerHTML='<p class=hint>${f} not exported yet.</p>'"></div>`;
  const bomTable = (rows) => {
    if (!Array.isArray(rows) || !rows.length) return '<p class="hint">No BOM rows.</p>';
    const keys = Object.keys(rows[0]).filter((k) => k !== "board" && rows.some((r) => r[k] !== "" && r[k] != null));
    return `<table><tr>${keys.map((k) => `<th>${k}</th>`).join("")}</tr>${rows.map((r) => `<tr>${keys.map((k) => `<td>${r[k] ?? ""}</td>`).join("")}</tr>`).join("")}</table>`;
  };
  const boards = data && (data.boards || data);
  const get = (name) => {
    if (!boards) return null;
    if (Array.isArray(boards)) return boards.filter((r) => (r.board || "").toLowerCase().includes(name));
    return boards[name] && (boards[name].bom || boards[name]);
  };
  el.innerHTML = `
    <h2>Hub ADS-B receiver board</h2>
    <p>Pico 2 W (RP2350). 1090 MHz SAW → LNA → SAW → log detector → fast comparator into PIO for pulse slicing, with the detector level on an ADC pin. SX1262 LoRa receiver for the node network. 978 MHz UAT is received by an RTL-SDR on the hub computer.</p>
    <div class="grid2">${img("hub-schematic.svg", "hub schematic")}${img("hub-pcb.svg", "hub PCB")}</div>
    ${bomTable(get("hub"))}
    <h2>Solar sensor node board</h2>
    <p>180 × 30 mm, 4 layers. RAK3172 (STM32WLE5 + SX1262) to a U.FL. Two IM73A135 analog MEMS mics, 170 mm apart, each with a TLV9002 ×100 gain stage into the ADC. Quiet TPS7A20 2.85 V LDO for the mics (enable on PA8), and a TPS7A20 3.3 V LDO giving the RAK3172 a clean supply (its ADC reference). BQ24650 solar MPPT charger set to 2.694 V for a 1S2P LTO pack. TPS63802 buck-boost to 3.59 V. TMP102 temperature sensor. ATGM336H GPS with an AT2659S LNA, switched off between fixes. Estimated 7.2–9.5 mW.</p>
    <div class="grid2">${img("node-schematic.svg", "node schematic")}${img("node-pcb.svg", "node PCB")}</div>
    ${bomTable(get("node"))}
    <h2>Status</h2>
    <p>Both boards are laid out and routed entirely in tscircuit, following the plan in <a href="../boards/FLOORPLAN.md">FLOORPLAN.md</a>. The routes are saved and replayed on every build, with hand fixes for the few spots the autorouter got wrong. Both boards build with 0 errors, 0 shorts, and 0 netlist or placement errors or warnings. Not yet built or measured. Before ordering, check JLC's 4-layer via limits (0.2 mm drill, 0.3 mm pad) and the impedance stackup. Not verified: IM73A135 pinout and supply range, QPL9547 performance at 3.3 V, E22 decoupling values, 50 Ω line geometry against JLC's calculator.</p>
    <p class="hint">Source and build notes: <a href="../boards/README.md">boards/README.md</a>. tscircuit projects in <code>boards/</code>. The schematic and PCB images are build output: <code>make board-assets</code> exports them.</p>`;
}

// ------------------------------------------------------------------------------- loop
let lastFrame = performance.now(), lastPanel = 0;
function frame(now) {
  const dt = Math.min((now - lastFrame) / 1000, 0.25); lastFrame = now;
  if (st.sim && !st.running) {
    if (st.playing) {
      st.simT = Math.min(st.simT + dt * st.speed, 86399);
      st.sim.advance(st.simT, 3000);
      if (st.sim.t < Math.floor(st.simT) - 30) st.simT = st.sim.t; // can't keep up: slow down
    }
    if ($("tab-sim").classList.contains("on")) {
      drawMap(); drawTimeline();
      $("clock").textContent = hhmmss(st.simT);
      if (now - lastPanel > 300) { renderStats(); renderDetail(); lastPanel = now; }
    }
  }
  requestAnimationFrame(frame);
}

renderLegend();
init();

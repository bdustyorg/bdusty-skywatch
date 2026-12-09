// skywatch simulation engine — pure module, no DOM. Runs in the browser and under node.
//
// Truth side: real ADS-B tracks (plus optional synthetic "dark" aircraft) radiate sound;
// each node hears a delayed (retarded-time), Doppler-shifted, attenuated version over
// its own wind/ambient noise and reports tones + a broadband level once per second.
// Reports travel to the hub in LoRa packets (airtime, link margin, collisions).
// Hub side: sees only delivered packets. It associates tones across nodes, fits a
// constant-velocity source to levels + Doppler (with retarded time), compares fits with
// ADS-B, calibrates node gains from ADS-B aircraft, and flags audio-only ("dark") tracks.
//
// Every number below is a modelling assumption, exposed in DEFAULTS so the UI can change it.

export const CLASSES = {
  // tone: tracked blade-pass tone [Hz range]; Lt: tone level dB re 1 m in a 4 Hz bin;
  // Lb: broadband density dB/Hz re 1 m in the 250–750 Hz band (null = not modelled).
  helicopter: { tone: [80, 110], Lt: 121, Lb: 96, label: "Helicopter", color: "#e5484d" },
  piston:     { tone: [70, 105], Lt: 118, Lb: 92, label: "Piston", color: "#f5a524" },
  turboprop:  { tone: [100, 135], Lt: 123, Lb: 98, label: "Turboprop", color: "#30a46c" },
  jet:        { tone: null, Lt: null, Lb: 103, label: "Jet", color: "#3e63dd" },
  unknown:    { tone: null, Lt: null, Lb: 101, label: "Unknown", color: "#8e8c99" },
  quiet:      { tone: [40, 60], Lt: 96, Lb: 70, label: "Glider/quiet", color: "#a18072" },
  drone:      { tone: [150, 220], Lt: 100, Lb: 78, label: "Drone", color: "#d6409f" },
};

export const DEFAULTS = {
  // atmosphere
  tempC: 10, windMs: 2, windFromDeg: 225, gustDb: 3,
  // propagation
  groundMaxDb: 10,          // excess attenuation at grazing incidence (soft ground/snow)
  groundFadeDeg: 12,        // elevation angle above which ground effect vanishes
  fadingSigmaDb: 3,         // slow turbulence/directivity fading, ~10 s correlation
  climbBoostDb: 5,          // takeoff/climb power
  // noise
  ambientDbHz: 25,          // quiet valley at 100 Hz, falls 3 dB/octave
  windNoiseDbHz: 40,        // single foam-covered mic at 5 m/s, 100 Hz
  mics: 2,                  // 2 = dual-mic wind rejection (−10 dB on wind noise)
  micToleranceDb: 3,        // unit-to-unit sensitivity spread (true offsets, unknown to hub)
  // node detection
  toneThrDb: 8, bbThrDb: 3, maxTones: 3, freqNoiseHz: 0.1, levelNoiseDb: 1,
  // LoRa
  sf: 8, bwKHz: 500, txDbm: 20, antDbi: 2, nodeMount: "pole_above", extraLossDb: 25, hubRadios: 1,
  packetSec: 8, heartbeatSec: 600,
  nodeBaseMw: 7.5,
  // hub
  fitEverySec: 10, windowSec: 30, matchRadiusM: 1500, minNodes: 3,
  useCalibration: true, hubKnowsWind: false,
  maxSigmaM: 600, maxNodeDistM: 4000, gateM: 1000, confirmHits: 2,
  // world
  maxRangeM: 40000,
};

// ---------------------------------------------------------------------------------------
// small deterministic helpers

export function hash01(a, b = 0, c = 0) {
  let h = (Math.imul(a | 0, 0x9e3779b1) ^ Math.imul(b | 0, 0x85ebca77) ^ Math.imul(c | 0, 0xc2b2ae3d)) >>> 0;
  h ^= h >>> 16; h = Math.imul(h, 0x7feb352d) >>> 0;
  h ^= h >>> 15; h = Math.imul(h, 0x846ca68b) >>> 0;
  h ^= h >>> 16;
  return (h >>> 0) / 4294967296;
}
export function gauss(a, b, c) {
  const u = Math.max(hash01(a, b, c), 1e-9), v = hash01(a ^ 0x5bd1e995, b, c + 7);
  return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v);
}
// smooth unit-variance noise in time
function smooth(seedA, seedB, t, period) {
  const s = t / period, i = Math.floor(s), f = s - i, w = f * f * (3 - 2 * f);
  const g0 = gauss(seedA, seedB, i), g1 = gauss(seedA, seedB, i + 1);
  return g0 + (g1 - g0) * w;
}
function strHash(s) { let h = 2166136261; for (let i = 0; i < s.length; i++) h = Math.imul(h ^ s.charCodeAt(i), 16777619); return h >>> 0; }

export const soundSpeed = (tc) => 331.3 * Math.sqrt(1 + tc / 273.15);

// atmospheric absorption, dB/km, ~10 °C, dry (30 % RH) — interpolated in log f
const ABS = [[63, 0.1], [125, 0.4], [250, 1.1], [500, 2.5], [1000, 5.0], [2000, 12]];
export function absorbDbKm(f) {
  if (f <= ABS[0][0]) return ABS[0][1];
  for (let i = 1; i < ABS.length; i++) {
    if (f <= ABS[i][0]) {
      const [f0, a0] = ABS[i - 1], [f1, a1] = ABS[i];
      const w = Math.log(f / f0) / Math.log(f1 / f0);
      return a0 + (a1 - a0) * w;
    }
  }
  return ABS[ABS.length - 1][1];
}
const groundAtt = (P, elevDeg) => P.groundMaxDb * Math.max(0, 1 - elevDeg / P.groundFadeDeg);
const dbsum = (a, b) => 10 * Math.log10(10 ** (a / 10) + 10 ** (b / 10));

export function noiseDbHz(P, f, windMs, gust) {
  const amb = P.ambientDbHz - 3 * Math.log2(f / 100);
  const w = Math.max(windMs, 0.3);
  let wind = P.windNoiseDbHz + 50 * Math.log10(w / 5) - 20 * Math.log10(f / 100) + gust;
  if (P.mics >= 2) wind -= 10;
  return dbsum(amb, wind);
}

// ---------------------------------------------------------------------------------------
// LoRa

const SNR_REQ = { 7: -7.5, 8: -10, 9: -12.5, 10: -15, 11: -17.5, 12: -20 };
export function loraAirtimeMs(payloadBytes, sf, bwKHz) {
  const tsym = (2 ** sf) / (bwKHz * 1000) * 1000; // ms
  const de = tsym > 16 ? 1 : 0;
  const num = 8 * payloadBytes - 4 * sf + 28 + 16;
  const nPay = 8 + Math.max(Math.ceil(num / (4 * (sf - 2 * de))) * 5, 0);
  return (8 + 4.25) * tsym + nPay * tsym;
}
export const loraSensDbm = (sf, bwKHz) => -174 + 10 * Math.log10(bwKHz * 1000) + 6 + SNR_REQ[sf];
// Node 915 MHz whip horizon gain vs azimuth (dBi, 5° steps, 0 = east, 90 = north = pole side),
// from the openEMS study (sim-circuit/antenna, pattern3d_lora_*.json, θ = 90° cut at 915 MHz),
// shifted to the fine-mesh mean and less 0.5 dB whip/coax loss [assumed].
// "pole_above": the steel pole continues above the case (as in the CAD) and shadows the north.
// "pole_flush": node at the pole top (recommended install rule).
export const NODE_HORIZON_DBI = {
  pole_above: [3.44, 3.25, 3.02, 2.74, 2.41, 2.03, 1.61, 1.15, 0.66, 0.16, -0.34, -0.81, -1.23, -1.59, -1.86, -2.04, -2.13, -2.12, -2.02, -1.86, -1.64, -1.38, -1.09, -0.79, -0.49, -0.21, 0.06, 0.3, 0.51, 0.68, 0.82, 0.93, 1.01, 1.07, 1.12, 1.16, 1.21, 1.28, 1.38, 1.52, 1.7, 1.93, 2.19, 2.47, 2.77, 3.06, 3.35, 3.6, 3.83, 4.02, 4.16, 4.27, 4.33, 4.35, 4.34, 4.3, 4.24, 4.17, 4.1, 4.03, 3.97, 3.93, 3.9, 3.89, 3.88, 3.88, 3.88, 3.86, 3.83, 3.78, 3.7, 3.59],
  pole_flush: [1.06, 1.08, 1.1, 1.12, 1.15, 1.18, 1.23, 1.28, 1.34, 1.4, 1.46, 1.52, 1.55, 1.57, 1.56, 1.53, 1.47, 1.39, 1.29, 1.19, 1.1, 1.03, 0.98, 0.97, 1.0, 1.06, 1.15, 1.27, 1.4, 1.55, 1.69, 1.84, 1.97, 2.1, 2.22, 2.32, 2.4, 2.48, 2.53, 2.58, 2.61, 2.62, 2.62, 2.61, 2.58, 2.53, 2.46, 2.37, 2.27, 2.14, 2.0, 1.84, 1.68, 1.5, 1.33, 1.16, 1.01, 0.89, 0.78, 0.71, 0.67, 0.66, 0.67, 0.7, 0.75, 0.8, 0.85, 0.9, 0.94, 0.98, 1.01, 1.04],
};
export function nodeAntGainDbi(P, bearingDeg) {
  const cut = NODE_HORIZON_DBI[P.nodeMount];
  if (!cut || bearingDeg == null) return P.antDbi;
  const a = ((bearingDeg % 360) + 360) % 360 / 5, i = Math.floor(a) % 72, f = a - Math.floor(a);
  return cut[i] * (1 - f) + cut[(i + 1) % 72] * f;
}
// bearingDeg: direction from the node to the hub, degrees counter-clockwise from east.
// The hub antenna is P.antDbi; the node antenna follows the simulated pattern unless nodeMount = "isotropic".
export function linkMarginDb(P, distM, bearingDeg) {
  const fspl = 20 * Math.log10(Math.max(distM, 10) / 1000) + 20 * Math.log10(915) + 32.45;
  return P.txDbm + P.antDbi + nodeAntGainDbi(P, bearingDeg) - fspl - P.extraLossDb - loraSensDbm(P.sf, P.bwKHz);
}
export const bearingDeg = (from, to) => Math.atan2(to.y - from.y, to.x - from.x) * 180 / Math.PI;
export const packetBytes = (P) => 8 + P.packetSec * (P.maxTones * 3 + 1);

// ---------------------------------------------------------------------------------------
// aircraft tracks

export function prepareAircraft(ds) {
  return ds.aircraft.map((a, i) => makeAircraft(a, i));
}
export function makeAircraft(a, i) {
  const cls = CLASSES[a.cls] ? a.cls : "unknown";
  const C = CLASSES[cls];
  const h = strHash(a.hex || String(i));
  const f0 = C.tone ? C.tone[0] + (C.tone[1] - C.tone[0]) * hash01(h, 1) : null;
  const segs = a.segs.map((s) => ({ t0: s[0][0], t1: s[s.length - 1][0], p: s }));
  return {
    id: i, hex: a.hex, reg: a.reg, model: a.model, cs: a.cs, cls, seed: h,
    f0, Lt: C.Lt != null ? C.Lt + 4 * (hash01(h, 2) - 0.5) : null,
    Lb: C.Lb + 4 * (hash01(h, 3) - 0.5),
    segs, t0: segs[0].t0, t1: segs[segs.length - 1].t1,
    dark: !!a.dark, synthetic: !!a.synthetic,
  };
}

// position at time t (linear interpolation), or null outside any segment
export function posAt(ac, t) {
  if (t < ac.t0 || t > ac.t1) return null;
  for (const s of ac.segs) {
    if (t < s.t0 || t > s.t1) continue;
    const p = s.p;
    let lo = 0, hi = p.length - 1;
    while (hi - lo > 1) { const m = (lo + hi) >> 1; if (p[m][0] <= t) lo = m; else hi = m; }
    const a = p[lo], b = p[hi], dt = b[0] - a[0] || 1, w = (t - a[0]) / dt;
    return {
      x: a[1] + (b[1] - a[1]) * w, y: a[2] + (b[2] - a[2]) * w, z: Math.max(a[3] + (b[3] - a[3]) * w, 2),
      vx: (b[1] - a[1]) / dt, vy: (b[2] - a[2]) / dt, vz: (b[3] - a[3]) / dt,
    };
  }
  return null;
}

// emission time for sound reaching (nx,ny,nz) at time t; wind = {wx, wy}
function retarded(ac, nx, ny, nz, t, c, wind) {
  let p = posAt(ac, t);
  if (!p) return null;
  let te = t;
  for (let k = 0; k < 5; k++) {
    const dx = nx - p.x, dy = ny - p.y, dz = nz - p.z, r = Math.hypot(dx, dy, dz);
    const ceff = c + (wind.wx * dx + wind.wy * dy) / r;
    te = t - r / ceff;
    const q = posAt(ac, te);
    if (!q) return null;
    p = q;
  }
  return { te, p };
}

// ---------------------------------------------------------------------------------------
// simulation

export class Sim {
  constructor(aircraft, nodes, hub, params = {}) {
    this.P = { ...DEFAULTS, ...params };
    this.aircraft = aircraft;
    this.nodes = nodes;   // [{id, x, y, name}]
    this.hub = hub;       // {x, y}
    this.reset(0);
  }

  reset(t) {
    this.t = Math.floor(t);
    this.obs = new Map();     // node id -> array of per-second reports (last 400 s)
    this.hubObs = new Map();  // node id -> per-second reports delivered to hub
    this.pending = new Map(); // node id -> reports waiting for the next packet
    this.lastPacket = new Map();
    this.packets = [];        // recent packets for display/stats
    this.inflight = [];       // sent, not yet received
    this.hubTracks = [];      // recent hub fits
    this.nextFit = this.t + this.P.fitEverySec;
    this.calib = new Map();   // node id -> {sum, n}
    this.trackList = []; this.nextTrackId = 1; this.rejectedRecent = [];
    this.stats = freshStats();
    for (const n of this.nodes) this.ensureNode(n);
  }

  ensureNode(n) {
    if (!this.obs.has(n.id)) {
      this.obs.set(n.id, []); this.hubObs.set(n.id, []); this.pending.set(n.id, []);
      this.lastPacket.set(n.id, -1e9);
    }
    if (n.gainTrue == null) n.gainTrue = this.P.micToleranceDb * (2 * hash01(n.id, 99) - 1);
    if (n.exposureDb == null) n.exposureDb = 4 * (hash01(n.id, 98) - 0.5);
  }

  setParams(p) { Object.assign(this.P, p); }

  wind() {
    const th = (this.P.windFromDeg + 180) * Math.PI / 180; // blowing toward
    return { wx: this.P.windMs * Math.sin(th), wy: this.P.windMs * Math.cos(th) };
  }

  // advance to time t (whole seconds); cap work per call
  advance(t, maxSteps = 3600) {
    let n = 0;
    while (this.t < Math.floor(t) && n < maxSteps) { this.tick(this.t + 1); n++; }
    return n;
  }

  tick(t) {
    this.t = t;
    const P = this.P, c = soundSpeed(P.tempC), wind = this.wind();
    const cx = this.centroid();
    const active = [];
    for (const ac of this.aircraft) {
      if (t < ac.t0 || t - 120 > ac.t1) continue;
      const p = posAt(ac, Math.min(t, ac.t1));
      if (!p || Math.hypot(p.x - cx.x, p.y - cx.y) > P.maxRangeM) continue;
      active.push(ac);
    }
    this.active = active;
    for (const node of this.nodes) {
      this.ensureNode(node);
      const rep = this.hear(node, t, active, c, wind);
      push(this.obs.get(node.id), rep, 400);
      this.pending.get(node.id).push(rep);
    }
    this.radio(t);
    this.deliver(t);
    if (t >= this.nextFit) { this.nextFit = t + P.fitEverySec; this.fuse(t); }
  }

  centroid() {
    if (!this.nodes.length) return { x: 0, y: 0 };
    let x = 0, y = 0; for (const n of this.nodes) { x += n.x; y += n.y; }
    return { x: x / this.nodes.length, y: y / this.nodes.length };
  }

  // what one node hears during second t
  hear(node, t, active, c, wind) {
    const P = this.P, nz = 1.5;
    const gust = P.gustDb * smooth(node.id, 7, t, 6) + node.exposureDb;
    const truth = [];
    let bbPow = 0;
    const tones = [];
    for (const ac of active) {
      const r0 = retarded(ac, node.x, node.y, nz, t, c, wind);
      if (!r0) continue;
      const { te, p } = r0;
      const dx = node.x - p.x, dy = node.y - p.y, dz = nz - p.z;
      const r = Math.hypot(dx, dy, dz);
      const ux = dx / r, uy = dy / r, uz = dz / r;
      const elev = Math.asin(Math.min(1, Math.abs(dz) / r)) * 180 / Math.PI;
      const ceff = c + wind.wx * ux + wind.wy * uy;
      const vdot = p.vx * ux + p.vy * uy + p.vz * uz;
      const boost = p.vz > 2 && p.z < 3000 ? P.climbBoostDb : 0;
      const fade = P.fadingSigmaDb * smooth(node.id * 7919 + ac.seed, 3, t, 10);
      const spread = 20 * Math.log10(Math.max(r, 1));
      const rec = { ac: ac.id, te, x: p.x, y: p.y, z: p.z, r, heardTone: false, heardBb: false };
      if (ac.f0 != null) {
        const f = ac.f0 / (1 - vdot / ceff);
        const L = ac.Lt + boost - spread - absorbDbKm(f) * r / 1000 - groundAtt(P, elev) + fade + node.gainTrue;
        const N = noiseDbHz(P, f, P.windMs, gust) + 6; // 4 Hz bin
        rec.f = f; rec.Lt = L; rec.snrT = L - N;
        if (L - N > P.toneThrDb) {
          rec.heardTone = true;
          tones.push({ f: f + P.freqNoiseHz * gauss(node.id, t, ac.seed),
                       L: L + P.levelNoiseDb * gauss(node.id + 1, t, ac.seed), snr: L - N });
        }
      }
      const Lb = ac.Lb + boost - spread - absorbDbKm(500) * r / 1000 - groundAtt(P, elev) + fade + node.gainTrue;
      const Nb = noiseDbHz(P, 500, P.windMs, gust);
      rec.Lb = Lb; rec.snrB = Lb - Nb;
      rec.heardBb = Lb - Nb > P.bbThrDb;
      bbPow += 10 ** (Lb / 10);
      truth.push(rec);
    }
    // merge tones closer than 2 Hz (spectral peaks blend), keep strongest maxTones
    tones.sort((a, b) => b.L - a.L);
    const kept = [];
    for (const tn of tones) {
      if (kept.length >= P.maxTones) break;
      if (kept.every((k) => Math.abs(k.f - tn.f) > 2)) kept.push(tn);
    }
    const Nb = noiseDbHz(P, 500, P.windMs, gust);
    const bb = 10 * Math.log10(bbPow + 10 ** (Nb / 10)) + P.levelNoiseDb * gauss(node.id + 2, t, 1);
    // node-side noise-floor tracker: falls quickly, rises 0.02 dB/s (ignores passing aircraft)
    node._floor = node._floor == null || node._floorT !== t - 1 ? bb : bb < node._floor ? 0.8 * node._floor + 0.2 * bb : node._floor + 0.02;
    node._floorT = t;
    return { t, tones: kept, bb, floor: node._floor, noise: Nb, truth };
  }

  // LoRa: one packet per packetSec window when anything was heard (else heartbeat)
  radio(t) {
    const P = this.P;
    if (t % P.packetSec !== 0) return;
    const air = loraAirtimeMs(packetBytes(P), P.sf, P.bwKHz) / 1000;
    const batch = [];
    for (const node of this.nodes) {
      const reps = this.pending.get(node.id);
      this.pending.set(node.id, []);
      const any = reps.some((r) => r.tones.length || r.truth.some((x) => x.heardBb));
      const hb = t - this.lastPacket.get(node.id) >= P.heartbeatSec;
      if (!reps.length || (!any && !hb)) {
        // nothing to report: hub still learns the noise floor from heartbeats only
        continue;
      }
      this.lastPacket.set(node.id, t);
      const start = t + P.packetSec * hash01(node.id, t, 5); // random slot in the next window
      const margin = linkMarginDb(P, Math.hypot(node.x - this.hub.x, node.y - this.hub.y), bearingDeg(node, this.hub));
      batch.push({ node: node.id, start, end: start + air, ch: node.id % P.hubRadios,
                   margin, reps, lost: margin < 0 ? "link" : null, t });
    }
    // collisions on the same channel; capture if 6 dB stronger
    for (let i = 0; i < batch.length; i++) for (let j = i + 1; j < batch.length; j++) {
      const a = batch[i], b = batch[j];
      if (a.ch !== b.ch || a.end <= b.start || b.end <= a.start) continue;
      if (a.margin - b.margin < 6) a.lost = a.lost || "collision";
      if (b.margin - a.margin < 6) b.lost = b.lost || "collision";
    }
    const S = this.stats;
    for (const pk of batch) {
      S.packets++; S.airtime += air; S.txByNode[pk.node] = (S.txByNode[pk.node] || 0) + air;
      if (pk.lost) { S.lost[pk.lost] = (S.lost[pk.lost] || 0) + 1; }
      else this.inflight.push(pk);
      push(this.packets, { node: pk.node, t: pk.start, air, lost: pk.lost, margin: pk.margin }, 300);
    }
    S.simSec = Math.max(S.simSec, t - (S.t0 ?? (S.t0 = t)));
  }

  deliver(t) {
    const keep = [];
    for (const pk of this.inflight) {
      if (pk.end > t) { keep.push(pk); continue; }
      for (const r of pk.reps) push(this.hubObs.get(pk.node), { t: r.t, tones: r.tones, bb: r.bb, floor: r.floor }, 400);
    }
    this.inflight = keep;
  }

  // ---------------------------------------------------------------------------------
  // hub fusion

  nodeOffset(id) {
    if (!this.P.useCalibration) return 0;
    const c = this.calib.get(id);
    return c && c.n >= 3 ? c.sum / c.n : 0;
  }

  fuse(T) {
    const P = this.P, c = soundSpeed(P.tempC);
    const wind = P.hubKnowsWind ? this.wind() : { wx: 0, wy: 0 };
    const w1 = T - 2 * P.packetSec - 1, w0 = w1 - P.windowSec;
    const nodeById = new Map(this.nodes.map((n) => [n.id, n]));
    const tracks = [];
    // 1. per-node tone tracks
    for (const [id, arr] of this.hubObs) {
      if (!nodeById.has(id)) continue;
      const open = [];
      for (const r of arr) {
        if (r.t < w0 || r.t > w1) continue;
        for (const tn of r.tones) {
          let best = null;
          for (const tr of open) {
            const last = tr.pts[tr.pts.length - 1];
            if (r.t - last.t <= 3 && r.t > last.t && Math.abs(tn.f - last.f) < 1.5 && (!best || Math.abs(tn.f - last.f) < best.d))
              best = { tr, d: Math.abs(tn.f - last.f) };
          }
          if (best) best.tr.pts.push({ t: r.t, f: tn.f, L: tn.L, snr: tn.snr });
          else open.push({ node: id, pts: [{ t: r.t, f: tn.f, L: tn.L, snr: tn.snr }] });
        }
      }
      for (const tr of open) if (tr.pts.length >= 4) {
        tr.fm = median(tr.pts.map((p) => p.f)); tr.snr = Math.max(...tr.pts.map((p) => p.snr));
        tracks.push(tr);
      }
    }
    // 2. seed + associate + fit
    tracks.sort((a, b) => b.snr - a.snr);
    const used = new Set();
    const fits = [];
    for (const seed of tracks) {
      if (used.has(seed)) continue;
      let cand = [seed];
      for (const tr of tracks) {
        if (tr === seed || used.has(tr) || tr.node === seed.node) continue;
        if (Math.abs(tr.fm - seed.fm) / seed.fm < 0.08) cand.push(tr);
      }
      // keep one track per node: the closest in frequency
      const per = new Map();
      for (const tr of cand) {
        const o = per.get(tr.node);
        if (!o || Math.abs(tr.fm - seed.fm) < Math.abs(o.fm - seed.fm)) per.set(tr.node, tr);
      }
      cand = [...per.values()];
      if (cand.length < P.minNodes) continue;
      let fit = this.fitTonal(cand, nodeById, (w0 + w1) / 2, c, wind);
      if (!fit) continue;
      // prune tracks that do not fit, refit
      const good = cand.filter((tr) => fit.trackResid.get(tr) < 3);
      if (good.length < P.minNodes) continue;
      if (good.length < cand.length) { fit = this.fitTonal(good, nodeById, (w0 + w1) / 2, c, wind, fit.p); if (!fit) continue; }
      if (fit.chi > 4 || fit.p[2] < 15 || fit.p[2] > 8000) continue;
      for (const tr of good) used.add(tr);
      fits.push({ kind: "tone", tc: (w0 + w1) / 2, p: fit.p, sig: fit.sig, nodes: good.map((g) => g.node), chi: fit.chi, obs: fit.obs });
    }
    // 3. broadband: one source per window, nodes with excess over their noise floor
    const bbFit = this.fitBroadband(nodeById, w0, w1, c, wind);
    if (bbFit) fits.push(bbFit);
    // 4. quality gate: position must be constrained and near the nodes that heard it
    const accepted = [];
    for (const f of fits) {
      f.sigH = Math.hypot(f.sig[0], f.sig[1]);
      f.near = Math.min(...f.nodes.map((id) => { const n = nodeById.get(id); return Math.hypot(n.x - f.p[0], n.y - f.p[1]); }));
      if (Number.isFinite(f.sigH) && f.sigH < P.maxSigmaM && f.near < P.maxNodeDistM) accepted.push(f);
      else this.stats.rejected++;
    }
    // 5. track continuity: a fit confirms a track if it lands where the previous fit predicted
    for (const f of accepted) {
      let best = null;
      for (const tr of this.trackList) {
        if (tr.kind !== f.kind || T - tr.lastT > 3 * P.fitEverySec || tr.lastT === T) continue;
        const dt = f.tc - tr.tc, px = tr.p[0] + tr.p[3] * dt, py = tr.p[1] + tr.p[4] * dt;
        const d = Math.hypot(px - f.p[0], py - f.p[1]);
        const fok = f.kind !== "tone" || Math.abs(f.p[5] - tr.p[5]) / tr.p[5] < 0.03;
        if (d < P.gateM && fok && (!best || d < best.d)) best = { tr, d };
      }
      let tr;
      if (best) { tr = best.tr; tr.hits++; tr.p = f.p; tr.tc = f.tc; tr.lastT = T; }
      else { tr = { id: this.nextTrackId++, kind: f.kind, p: f.p, tc: f.tc, lastT: T, hits: 1, alarm: false }; this.trackList.push(tr); }
      f.track = tr.id; f.confirmed = tr.hits >= P.confirmHits; f.trackRef = tr;
    }
    this.trackList = this.trackList.filter((tr) => T - tr.lastT < 120);
    // 6. compare with ADS-B, label, score, calibrate
    for (const f of accepted) this.judge(f, T);
    this.scoreOpportunities(w0, w1, accepted);
    this.hubTracks = this.hubTracks.filter((h) => T - h.T < 90).concat(accepted.map((f) => { const { trackRef, obs, ...rest } = f; return { ...rest, T }; }));
    this.rejectedRecent = fits.filter((f) => !accepted.includes(f)).map((f) => ({ p: f.p, kind: f.kind, T }));
  }

  // model: params p = [x, y, z, vx, vy, f0, Lw] at time tc; observations from tone tracks
  fitTonal(tracks, nodeById, tc, c, wind, init) {
    const obs = [];
    for (const tr of tracks) {
      const n = nodeById.get(tr.node), off = this.nodeOffset(tr.node);
      for (const pt of tr.pts) obs.push({ n, tr, t: pt.t, f: pt.f, L: pt.L - off });
    }
    const resid = (p) => {
      const out = new Array(obs.length * 2);
      for (let i = 0; i < obs.length; i++) {
        const o = obs[i], pr = predict(p, o.n, o.t, tc, c, wind, this.P, true);
        out[2 * i] = (pr.f - o.f) / 0.3;
        out[2 * i + 1] = (pr.L - o.L) / 4;
      }
      return out;
    };
    const fm = median(obs.map((o) => o.f));
    const inits = [];
    if (init) inits.push(init.slice());
    else {
      // centroid weighted by level
      let sx = 0, sy = 0, sw = 0;
      for (const tr of tracks) { const n = nodeById.get(tr.node), w = 10 ** (Math.max(...tr.pts.map((p) => p.L)) / 20); sx += n.x * w; sy += n.y * w; sw += w; }
      const cx = sx / sw, cy = sy / sw;
      for (let k = 0; k < 8; k++) {
        const th = k * Math.PI / 4;
        inits.push([cx, cy, 400, 55 * Math.sin(th), 55 * Math.cos(th), fm, 118]);
      }
    }
    let best = null;
    for (const p0 of inits) {
      // Lw is linear in residuals: start it at the best value for this geometry
      const r = lm(resid, p0, [1, 1, 1, 0.05, 0.05, 0.01, 0.01], (p) => { p[2] = Math.min(Math.max(p[2], 10), 12000); }, 30);
      if (!best || r.cost < best.cost) best = r;
    }
    if (!best) return null;
    const dof = Math.max(obs.length * 2 - 7, 1);
    const chi = best.cost / dof;
    const trackResid = new Map();
    const rr = resid(best.p);
    for (const tr of tracks) {
      let s = 0, k = 0;
      obs.forEach((o, i) => { if (o.tr === tr) { s += rr[2 * i] ** 2 + rr[2 * i + 1] ** 2; k += 2; } });
      trackResid.set(tr, Math.sqrt(s / Math.max(k, 1)));
    }
    return { p: best.p, sig: best.sig.map((s) => s * Math.sqrt(Math.max(chi, 1))), chi, trackResid, obs };
  }

  fitBroadband(nodeById, w0, w1, c, wind) {
    const P = this.P, obs = [];
    for (const [id, arr] of this.hubObs) {
      const n = nodeById.get(id);
      if (!n) continue;
      const off = this.nodeOffset(id);
      let k = 0; const pts = [];
      for (const r of arr) {
        if (r.t < w0 || r.t > w1) continue;
        const floor = r.floor, ex = r.bb - floor;
        if (ex > P.bbThrDb) { k++; pts.push({ n, t: r.t, L: 10 * Math.log10(10 ** (r.bb / 10) - 10 ** (floor / 10)) - off, node: id }); }
      }
      if (k >= 5) obs.push(...pts);
    }
    const nodesUsed = [...new Set(obs.map((o) => o.node))];
    if (nodesUsed.length < P.minNodes) return null;
    const tc = (w0 + w1) / 2;
    const resid = (p) => obs.map((o) => (predict([p[0], p[1], p[2], p[3], p[4], null, p[5]], o.n, o.t, tc, c, wind, P, false).L - o.L) / 4);
    let sx = 0, sy = 0, sw = 0;
    for (const o of obs) { const w = 10 ** (o.L / 20); sx += o.n.x * w; sy += o.n.y * w; sw += w; }
    let best = null;
    for (let k = 0; k < 8; k++) {
      const th = k * Math.PI / 4;
      const r = lm(resid, [sx / sw, sy / sw, 1200, 80 * Math.sin(th), 80 * Math.cos(th), 100], [1, 1, 1, 0.05, 0.05, 0.01],
        (p) => { p[2] = Math.min(Math.max(p[2], 20), 12000); }, 30);
      if (!best || r.cost < best.cost) best = r;
    }
    const chi = best.cost / Math.max(obs.length - 6, 1);
    if (chi > 3) return null;
    const p = best.p;
    return { kind: "broadband", tc, p: [p[0], p[1], p[2], p[3], p[4], null, p[5]],
             sig: [best.sig[0], best.sig[1], best.sig[2], best.sig[3], best.sig[4], 0, best.sig[5]].map((s) => s * Math.sqrt(Math.max(chi, 1))),
             nodes: nodesUsed, chi, obs };
  }

  // compare a hub fit with every aircraft at the fit's emission time
  judge(f, T) {
    const P = this.P;
    let best = null;
    for (const ac of this.active || []) {
      const q = posAt(ac, f.tc);
      if (!q) continue;
      const d = Math.hypot(q.x - f.p[0], q.y - f.p[1]);
      if (d < P.matchRadiusM && (!best || d < best.d)) best = { ac, d, dz: f.p[2] - q.z, q };
    }
    f.truth = best ? best.ac.id : null;
    f.errH = best ? best.d : null;
    f.errZ = best ? best.dz : null;
    // what the hub can know: is there an ADS-B aircraft (non-dark) near the fit?
    let adsb = null;
    for (const ac of this.active || []) {
      if (ac.dark) continue;
      const q = posAt(ac, f.tc);
      if (!q) continue;
      const d = Math.hypot(q.x - f.p[0], q.y - f.p[1]);
      if (d < P.matchRadiusM && (!adsb || d < adsb.d)) adsb = { ac, d, q };
    }
    f.adsb = adsb ? adsb.ac.id : null;
    f.dark = !adsb;
    const S = this.stats;
    S.fits++;
    if (!best) {
      let nd = Infinity, nac = null;
      for (const ac of this.active || []) { const q = posAt(ac, f.tc); if (q) { const d = Math.hypot(q.x - f.p[0], q.y - f.p[1]); if (d < nd) { nd = d; nac = ac; } } }
      (S.falseNear || (S.falseNear = [])).push({ kind: f.kind, d: Math.round(nd), cls: nac && nac.cls, sigH: Math.round(Math.hypot(f.sig[0], f.sig[1])), z: Math.round(f.p[2]), n: f.nodes.length, chi: +f.chi.toFixed(2) });
    }
    // one alarm per confirmed audio-only track
    if (f.dark && f.confirmed && f.trackRef && !f.trackRef.alarm) {
      f.trackRef.alarm = true;
      const real = best && best.ac.dark;
      if (real) S.alarmsTrue++; else S.alarmsFalse++;
      push(S.alarms, { T, x: f.p[0], y: f.p[1], z: f.p[2], real, truth: best ? best.ac.id : null, kind: f.kind }, 200);
    }
    if (!best) { S.falseFits++; S.falseByKind[f.kind] = (S.falseByKind[f.kind] || 0) + 1; if (f.dark) S.falseDarkNoTruth++; }
    else {
      const cls = best.ac.cls;
      const st = S.byClass[cls] || (S.byClass[cls] = { fits: 0, errH: [], errZ: [], opp: 0, hit: 0 });
      st.fits++; st.errH.push(best.d); st.errZ.push(Math.abs(best.dz));
      if (best.ac.dark) { S.darkFits++; if (f.dark) S.darkFlagged++; }
      else if (f.dark) S.falseDark++;
    }
    // calibration from ADS-B aircraft: per-node level residual against the true position
    if (adsb && f.obs && f.kind === "tone") {
      const c = soundSpeed(P.tempC), wind = { wx: 0, wy: 0 };
      const ac = adsb.ac, perNode = new Map();
      for (const o of f.obs) {
        const r0 = retarded(ac, o.n.x, o.n.y, 1.5, o.t, c, wind);
        if (!r0) continue;
        const pr = levelModel(r0.p, o.n, o.f, P, f.p[6]);
        const a = perNode.get(o.n.id) || []; a.push(o.L + this.nodeOffset(o.n.id) - pr); perNode.set(o.n.id, a);
      }
      if (perNode.size >= 3) {
        const means = [...perNode].map(([id, a]) => [id, median(a)]);
        const mu = means.reduce((s, [, m]) => s + m, 0) / means.length;
        for (const [id, m] of means) {
          const cal = this.calib.get(id) || { sum: 0, n: 0 };
          cal.sum += m - mu; cal.n++; this.calib.set(id, cal);
        }
      }
    }
  }

  // truth: which aircraft were localisable (heard by >= minNodes for >= 5 s) in the window
  scoreOpportunities(w0, w1, fits) {
    const P = this.P, heard = new Map();
    for (const [id, arr] of this.obs) for (const r of arr) {
      if (r.t < w0 || r.t > w1) continue;
      for (const x of r.truth) if (x.heardTone || x.heardBb) {
        const m = heard.get(x.ac) || new Map(); m.set(id, (m.get(id) || 0) + 1); heard.set(x.ac, m);
      }
    }
    const S = this.stats;
    for (const [acId, m] of heard) {
      const nodes = [...m.values()].filter((v) => v >= 5).length;
      if (nodes < P.minNodes) continue;
      const ac = this.aircraft[acId];
      const st = S.byClass[ac.cls] || (S.byClass[ac.cls] = { fits: 0, errH: [], errZ: [], opp: 0, hit: 0 });
      st.opp++;
      if (fits.some((f) => f.truth === acId)) st.hit++;
      if (ac.dark) { S.darkOpp++; if (fits.some((f) => f.truth === acId && f.dark)) S.darkHit++; }
    }
  }
}

function freshStats() {
  return { packets: 0, airtime: 0, lost: {}, txByNode: {}, simSec: 0, fits: 0, falseFits: 0,
           byClass: {}, falseByKind: {}, falseDarkNoTruth: 0, rejected: 0, alarmsTrue: 0, alarmsFalse: 0, alarms: [], darkOpp: 0, darkHit: 0, darkFits: 0, darkFlagged: 0, falseDark: 0 };
}

// hub-side model prediction for a straight-line source
function predict(p, n, t, tc, c, wind, P, tonal) {
  const [x, y, z, vx, vy, f0, Lw] = p;
  let te = t, px = x, py = y;
  for (let k = 0; k < 4; k++) {
    px = x + vx * (te - tc); py = y + vy * (te - tc);
    const dx = n.x - px, dy = n.y - py, dz = 1.5 - z, r = Math.hypot(dx, dy, dz);
    te = t - r / (c + (wind.wx * dx + wind.wy * dy) / r);
  }
  px = x + vx * (te - tc); py = y + vy * (te - tc);
  const dx = n.x - px, dy = n.y - py, dz = 1.5 - z, r = Math.hypot(dx, dy, dz);
  const ux = dx / r, uy = dy / r;
  const ceff = c + wind.wx * ux + wind.wy * uy;
  const f = tonal ? f0 / (1 - (vx * ux + vy * uy) / ceff) : 500;
  const elev = Math.asin(Math.min(1, Math.abs(dz) / r)) * 180 / Math.PI;
  const L = Lw - 20 * Math.log10(r) - absorbDbKm(f) * r / 1000 - groundAtt(P, elev);
  return { f, L };
}
function levelModel(p, n, f, P, Lw) {
  const dx = n.x - p.x, dy = n.y - p.y, dz = 1.5 - p.z, r = Math.hypot(dx, dy, dz);
  const elev = Math.asin(Math.min(1, Math.abs(dz) / r)) * 180 / Math.PI;
  return Lw - 20 * Math.log10(r) - absorbDbKm(f) * r / 1000 - groundAtt(P, elev);
}

// Levenberg–Marquardt with a numeric Jacobian
export function lm(resid, p0, h, clamp, iters = 30) {
  let p = p0.slice(); clamp(p);
  let r = resid(p), cost = sumsq(r), lam = 1e-2;
  const m = p.length;
  let JtJ = null;
  for (let it = 0; it < iters; it++) {
    const J = [];
    for (let j = 0; j < m; j++) {
      const q = p.slice(); q[j] += h[j]; clamp(q);
      const dj = q[j] - p[j] || h[j];
      const rq = resid(q);
      J.push(rq.map((v, i) => (v - r[i]) / dj));
    }
    JtJ = Array.from({ length: m }, (_, a) => Array.from({ length: m }, (_, b) => dot(J[a], J[b])));
    const g = J.map((col) => dot(col, r));
    let improved = false;
    for (let tries = 0; tries < 8; tries++) {
      const A = JtJ.map((row, a) => row.map((v, b) => (a === b ? v * (1 + lam) + 1e-9 : v)));
      const d = solve(A, g.map((v) => -v));
      if (!d) { lam *= 10; continue; }
      const q = p.map((v, j) => v + d[j]); clamp(q);
      const rq = resid(q), cq = sumsq(rq);
      if (cq < cost) { p = q; r = rq; const rel = (cost - cq) / cost; cost = cq; lam = Math.max(lam / 3, 1e-7); improved = true; if (rel < 1e-6) it = iters; break; }
      lam *= 10;
    }
    if (!improved) break;
  }
  let sig = new Array(m).fill(Infinity);
  if (JtJ) {
    const inv = invert(JtJ);
    if (inv) sig = inv.map((row, i) => Math.sqrt(Math.max(row[i], 0)));
  }
  return { p, cost, sig };
}
const dot = (a, b) => { let s = 0; for (let i = 0; i < a.length; i++) s += a[i] * b[i]; return s; };
const sumsq = (a) => dot(a, a);
function solve(A, b) {
  const n = b.length, M = A.map((row, i) => [...row, b[i]]);
  for (let c = 0; c < n; c++) {
    let piv = c; for (let r = c + 1; r < n; r++) if (Math.abs(M[r][c]) > Math.abs(M[piv][c])) piv = r;
    if (Math.abs(M[piv][c]) < 1e-12) return null;
    [M[c], M[piv]] = [M[piv], M[c]];
    for (let r = 0; r < n; r++) if (r !== c) { const f = M[r][c] / M[c][c]; for (let k = c; k <= n; k++) M[r][k] -= f * M[c][k]; }
  }
  return M.map((row, i) => row[n] / row[i]);
}
function invert(A) {
  const n = A.length, cols = [];
  for (let j = 0; j < n; j++) { const e = new Array(n).fill(0); e[j] = 1; const x = solve(A, e); if (!x) return null; cols.push(x); }
  return A.map((_, i) => cols.map((col) => col[i]));
}
function push(arr, v, max) { arr.push(v); if (arr.length > max) arr.splice(0, arr.length - max); }
export function median(a) { if (!a.length) return NaN; const s = [...a].sort((x, y) => x - y), m = s.length >> 1; return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2; }
export function percentile(a, q) { if (!a.length) return NaN; const s = [...a].sort((x, y) => x - y); return s[Math.min(s.length - 1, Math.floor(q * s.length))]; }

// default layout: 3x3 grid around the site origin, spacing in metres
export function gridNodes(cx, cy, spacing, nx = 3, ny = 3) {
  const out = []; let id = 1;
  for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++)
    out.push({ id: id++, name: `N${id - 1}`, x: Math.round(cx + (i - (nx - 1) / 2) * spacing), y: Math.round(cy + (j - (ny - 1) / 2) * spacing) });
  return out;
}

// synthetic dark aircraft along a polyline of [x, y] points
export function syntheticAircraft(id, cls, waypoints, zAgl, speed, tStart) {
  const pts = []; let t = tStart;
  for (let i = 0; i < waypoints.length - 1; i++) {
    const [x0, y0] = waypoints[i], [x1, y1] = waypoints[i + 1];
    const d = Math.hypot(x1 - x0, y1 - y0), n = Math.max(1, Math.ceil(d / (speed * 4)));
    for (let k = 0; k < n; k++) { const w = k / n; pts.push([t + (d / speed) * w, x0 + (x1 - x0) * w, y0 + (y1 - y0) * w, zAgl]); }
    t += d / speed;
  }
  const last = waypoints[waypoints.length - 1];
  pts.push([t, last[0], last[1], zAgl]);
  return makeAircraft({ hex: `dark${id}`, reg: `DARK-${id}`, model: `synthetic ${cls}`, cls, cs: "", segs: [pts], dark: true, synthetic: true }, id);
}

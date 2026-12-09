// Headless run of the simulator engine over one day of a site's tracks.
// node tools/run_sim.mjs [day] [startHH] [hours] [key=value ...]
//   site=<name>   sim/sites/<name>/ (default "example", synthetic tracks)
//   day defaults to the site's first day; key=value pairs override engine DEFAULTS.
import { readFileSync } from "node:fs";
import { Sim, prepareAircraft, gridNodes, syntheticAircraft, median } from "../sim/engine.js";

const args = process.argv.slice(2);
const pos = args.filter((s) => !s.includes("="));
const params = {};
for (const s of args.filter((s) => s.includes("="))) {
  const [k, v] = s.split("=");
  params[k] = v === "true" ? true : v === "false" ? false : isNaN(Number(v)) ? v : Number(v);
}
const siteName = String(params.site || "example").replace(/[^A-Za-z0-9_-]/g, "");
delete params.site;
const base = new URL(`../sim/sites/${siteName}/`, import.meta.url);
const site = JSON.parse(readFileSync(new URL("site.json", base)));
const index = JSON.parse(readFileSync(new URL("data/index.json", base)));
const date = pos[0] || index[0].date, startH = pos[1] || "8", hours = pos[2] || "4";
const ds = JSON.parse(readFileSync(new URL(`data/${date}.json`, base)));
const ac = prepareAircraft(ds);
const t0 = Number(startH) * 3600, t1 = t0 + Number(hours) * 3600;
// two synthetic dark aircraft crossing the grid
ac.push(syntheticAircraft(ac.length, "helicopter", [[-6000, -4000], [5000, 3000], [7000, -5000]], 250, 55, t0 + 600));
ac.push(syntheticAircraft(ac.length, "piston", [[6000, 6000], [-6000, -2000]], 600, 60, t0 + 1800));
const nodes = gridNodes(0, 0, Number(params.spacing || 1750));
const hub = { x: site.hub.x, y: site.hub.y };
const sim = new Sim(ac, nodes, hub, params);
sim.reset(t0);
const tic = performance.now();
sim.advance(t1, 1e9);
const ms = performance.now() - tic;
const S = sim.stats;
console.log(`${site.name}: ${date} ${startH}h +${hours}h: ${(ms / 1000).toFixed(1)} s wall (${((t1 - t0) / (ms / 1000)).toFixed(0)}x real time)`);
console.log(`packets ${S.packets}, lost ${JSON.stringify(S.lost)}, airtime ${S.airtime.toFixed(1)} s (${(100 * S.airtime / (t1 - t0)).toFixed(3)} % of time, all nodes)`);
console.log(`rejected ${S.rejected}; false by kind ${JSON.stringify(S.falseByKind)}; DARK ALARMS true ${S.alarmsTrue} false ${S.alarmsFalse}`);
console.log(`fits ${S.fits}, false ${S.falseFits}; dark: opp ${S.darkOpp} hit ${S.darkHit}, fits on dark ${S.darkFits} flagged ${S.darkFlagged}; ADS-B fits wrongly flagged dark ${S.falseDark}`);
for (const [cls, st] of Object.entries(S.byClass))
  console.log(`  ${cls.padEnd(10)} opp ${String(st.opp).padStart(4)} hit ${String(st.hit).padStart(4)} fits ${String(st.fits).padStart(4)}  medH ${median(st.errH).toFixed(0)} m  medZ ${median(st.errZ).toFixed(0)} m`);
console.log("calib (true vs est dB):", nodes.map((n) => `${n.name} ${n.gainTrue.toFixed(1)}/${sim.nodeOffset(n.id).toFixed(1)}`).join("  "));

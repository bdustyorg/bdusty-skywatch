// Engine smoke test on the synthetic example site: node --test tests/engine.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { Sim, prepareAircraft, gridNodes, syntheticAircraft, DEFAULTS } from "../sim/engine.js";

const base = new URL("../sim/sites/example/", import.meta.url);
const site = JSON.parse(readFileSync(new URL("site.json", base)));
const [first] = JSON.parse(readFileSync(new URL("data/index.json", base)));
const day = JSON.parse(readFileSync(new URL(`data/${first.date}.json`, base)));

test("grid layout", () => {
  const n = gridNodes(0, 0, 1750);
  assert.equal(n.length, 9);
  assert.deepEqual([n[4].x, n[4].y], [0, 0]);
});

test("20 simulated minutes hear, report and fit", () => {
  const ac = prepareAircraft(day);
  assert.equal(ac.length, first.aircraft);
  const t0 = 8 * 3600;
  ac.push(syntheticAircraft(ac.length, "helicopter", [[-4000, -3000], [4000, 3000]], 250, 55, t0 + 60));
  const sim = new Sim(ac, gridNodes(0, 0, 1750), { x: site.hub.x, y: site.hub.y }, {});
  sim.reset(t0);
  sim.advance(t0 + 1200, 1e9);
  const S = sim.stats;
  assert.ok(S.packets > 0, "nodes sent packets");
  assert.ok(S.fits > 0, "the hub fitted sources");
  assert.ok(S.darkOpp > 0, "the dark helicopter was heard");
  assert.equal(sim.P.packetSec, DEFAULTS.packetSec);
});

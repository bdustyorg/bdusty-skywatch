#!/usr/bin/env python3
"""Write a synthetic day of ADS-B-like tracks for a simulator site.

The public repo ships no recorded traffic. This makes a plausible, deterministic
day around a site's origin instead: jet overflights, jet and turboprop arrivals
and departures on one runway through the origin, piston traffic in the circuit
and in transit, and low helicopter transits. Output has the same format as
tools/extract_tracks.py:

  {"date", "origin": {lat, lon, ground_m}, "synthetic": true, "aircraft": [
     {"hex", "reg", "model", "cls", "cs", "segs": [[[t, x, y, z], ...], ...]}]}

t = seconds since local midnight, x/y = metres east/north of the origin,
z = metres above the origin's ground. Identifiers are fake on purpose
(hex "x....", registrations "EX-...", callsigns "EXA...").

Usage: synth_tracks.py [--site sim/sites/example] [--day example-day] [--seed 1]
Stdlib only.
"""
import argparse
import json
import math
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STEP = 4.0              # seconds between kept points, as extract_tracks.py --step
RADIUS = 45000.0        # keep points within this range of the origin


class Track:
    """Builds one aircraft's points by flying straight legs at constant speed."""

    def __init__(self, t0, x, y, z):
        self.t, self.x, self.y, self.z = t0, x, y, z
        self.pts = [[round(t0, 1), round(x), round(y), round(z)]]

    def leg(self, x1, y1, z1, speed):
        d3 = math.dist((self.x, self.y, self.z), (x1, y1, z1))
        n = max(1, math.ceil(d3 / speed / STEP))
        for k in range(1, n + 1):
            w = k / n
            t = self.t + d3 / speed * w
            px = self.x + (x1 - self.x) * w
            py = self.y + (y1 - self.y) * w
            pz = self.z + (z1 - self.z) * w
            self.pts.append([round(t, 1), round(px), round(py), round(pz)])
        self.t += d3 / speed
        self.x, self.y, self.z = x1, y1, z1
        return self

    def segments(self):
        """Split into segments inside RADIUS (as the extractor does)."""
        segs, cur = [], []
        for p in self.pts:
            if math.hypot(p[1], p[2]) <= RADIUS:
                cur.append(p)
            elif cur:
                if len(cur) >= 3:
                    segs.append(cur)
                cur = []
        if len(cur) >= 3:
            segs.append(cur)
        return segs


def edge_point(rng, r=RADIUS + 5000):
    a = rng.uniform(0, 2 * math.pi)
    return r * math.cos(a), r * math.sin(a)


def runway_end(heading_deg, dist):
    """Point `dist` metres along the runway heading from the origin (heading: degrees from north)."""
    h = math.radians(heading_deg)
    return dist * math.sin(h), dist * math.cos(h)


def make_day(rng, runway_deg):
    out = []
    n = {"jet": 0, "turboprop": 0, "piston": 0, "helicopter": 0, "unknown": 0}

    def add(cls, model, tr):
        segs = tr.segments()
        if not segs:
            return
        n[cls] += 1
        i = sum(n.values())
        out.append({"hex": f"x{i:05d}", "reg": f"EX-{i:03d}", "model": model, "cls": cls,
                    "cs": f"EXA{100 + i}", "segs": segs})

    def t_of_day():
        # busier in the morning and late afternoon, quiet at night
        return rng.choice([rng.uniform(6.5, 11.5), rng.uniform(13, 19.5)]) * 3600

    # jet and unknown overflights at cruise or mid altitudes
    for _ in range(110):
        x0, y0 = edge_point(rng)
        x1, y1 = edge_point(rng)
        if math.hypot(x1 - x0, y1 - y0) < 30000:
            continue
        cls = "jet" if rng.random() < 0.85 else "unknown"
        z = rng.choice([9000, 10000, 10700, 11300]) if cls == "jet" else rng.uniform(3000, 7000)
        add(cls, f"synthetic {cls} overflight", Track(t_of_day(), x0, y0, z).leg(x1, y1, z, rng.uniform(200, 240)))

    # arrivals and departures on the runway through the origin (3 deg glide, 7 % climb)
    for _ in range(28):
        cls = "jet" if rng.random() < 0.65 else "turboprop"
        spd = 75 if cls == "jet" else 60
        rwy = runway_deg if rng.random() < 0.7 else (runway_deg + 180) % 360
        if rng.random() < 0.5:   # arrival: from far out, onto final, down to the origin
            fx, fy = runway_end(rwy + 180, 18000)
            x0, y0 = edge_point(rng)
            tr = Track(t_of_day(), x0, y0, 3000).leg(fx, fy, 950, spd * 1.6).leg(0, 0, 10, spd)
            add(cls, f"synthetic {cls} arrival", tr)
        else:                    # departure: climb out along the runway, then turn out
            cx, cy = runway_end(rwy, 15000)
            x1, y1 = edge_point(rng)
            tr = Track(t_of_day(), 0, 0, 10).leg(cx, cy, 1050, spd * 1.1).leg(x1, y1, 5000, spd * 2.2)
            add(cls, f"synthetic {cls} departure", tr)

    # piston circuits (rectangular pattern 300 m above ground) and transits
    for _ in range(6):
        hx, hy = runway_end(runway_deg, 1)
        ux, uy = hx, hy                           # unit vector along the runway
        vx, vy = -uy, ux                          # crosswind leg direction
        L, W = 2500.0, 1300.0
        corners = [(ux * L, uy * L), (ux * L + vx * W, uy * L + vy * W),
                   (-ux * L + vx * W, -uy * L + vy * W), (-ux * L, -uy * L), (0, 0)]
        tr = Track(t_of_day(), 0, 0, 10)
        for _lap in range(rng.randint(2, 4)):
            for k, (cx, cy) in enumerate(corners):
                tr.leg(cx, cy, 10 if k == len(corners) - 1 else 300, 45)
        add("piston", "synthetic piston circuit", tr)
    for _ in range(5):
        x0, y0 = edge_point(rng)
        x1, y1 = edge_point(rng)
        z = rng.uniform(900, 2200)
        add("piston", "synthetic piston transit", Track(t_of_day(), x0, y0, z).leg(x1, y1, z, rng.uniform(50, 65)))

    # helicopter transits, low, with a dog-leg
    for _ in range(4):
        x0, y0 = edge_point(rng)
        x1, y1 = edge_point(rng)
        mx, my = rng.uniform(-6000, 6000), rng.uniform(-6000, 6000)
        z = rng.uniform(200, 500)
        tr = Track(t_of_day(), x0, y0, z).leg(mx, my, z, 55).leg(x1, y1, z, 55)
        add("helicopter", "synthetic helicopter transit", tr)

    out.sort(key=lambda a: a["segs"][0][0][0])
    return out, n


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--site", type=Path, default=ROOT / "sim" / "sites" / "example")
    ap.add_argument("--day", default="example-day")
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    site = json.loads((a.site / "site.json").read_text())
    rng = random.Random(a.seed)
    aircraft, counts = make_day(rng, float(site.get("runway_deg", 90)))
    o = site["origin"]
    doc = {"date": a.day, "origin": {"lat": o["lat"], "lon": o["lon"], "ground_m": o["ground_m"]},
           "synthetic": True, "aircraft": aircraft}
    data = a.site / "data"
    data.mkdir(parents=True, exist_ok=True)
    p = data / f"{a.day}.json"
    p.write_text(json.dumps(doc, separators=(",", ":")) + "\n")
    index_path = data / "index.json"
    index = json.loads(index_path.read_text()) if index_path.exists() else []
    index = [e for e in index if e["date"] != a.day]
    index.append({"date": a.day, "aircraft": len(aircraft), "classes": counts, "synthetic": True})
    index.sort(key=lambda e: e["date"])
    index_path.write_text(json.dumps(index, indent=1) + "\n")
    print(f"{a.day}: {len(aircraft)} aircraft {counts} -> {p} ({p.stat().st_size // 1000} kB)")


if __name__ == "__main__":
    main()

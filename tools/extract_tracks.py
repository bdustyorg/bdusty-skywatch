#!/usr/bin/env python3
"""Turn recorded dump1090 SBS days into compact track files for the simulator.

Reads <archive>/sbs-YYYY-MM-DD.csv.gz (one gzip file per local day of dump1090
SBS/BaseStation output, port 30003, as written by any SBS recorder), keeps
aircraft within --radius-km of the site origin, and writes
<site>/data/<date>.json plus <site>/data/index.json:

  {"date", "origin": {lat, lon, ground_m}, "aircraft": [
     {"hex", "reg", "model", "cls", "cs", "segs": [[[t, x, y, z], ...], ...]}]}

t = seconds since local midnight (SBS timestamps are the recorder's local time),
x/y = metres east/north of the origin, z = metres above the origin's ground
(barometric altitude minus the origin's elevation; terrain is not modelled).
A point is kept every --step s; a gap over --gap s starts a new segment.

The origin comes from <site>/site.json ("origin": {"lat", "lon", "ground_m"}).
Put real sites under sim/sites/local/ (git-ignored) or anywhere outside the
repo, never in a committed site: recorded tracks and a real origin pin down
where the receiver is.

Aircraft class comes from an FAA registry SQLite file (--faa-db) with a table
  aircraft(hex TEXT, n_number TEXT, mfr TEXT, model TEXT,
           aircraft_type TEXT, engine_type TEXT)
built from the FAA Releasable Aircraft Database (MASTER + ACFTREF + ENGINE).
Without it every aircraft is "unknown".

Usage:
  extract_tracks.py --archive DIR [--faa-db FILE] [--site sim/sites/local] 2026-08-06 ...
"""
import argparse
import gzip
import json
import math
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FT = 0.3048


def classify(row):
    """Acoustic class from FAA aircraft_type / engine_type."""
    if not row:
        return "unknown"
    atype, eng = (row[0] or "").lower(), (row[1] or "").lower()
    if "rotor" in atype:
        return "helicopter"
    if "turbo-prop" in eng or "turboprop" in eng or "turbo-shaft" in eng:
        return "turboprop"
    if "turbo" in eng or "jet" in eng:
        return "jet"
    if "piston" in eng or "reciprocating" in eng:
        return "piston"
    if "glider" in atype or "balloon" in atype:
        return "quiet"
    return "unknown"


def to_xy(origin, lat, lon):
    lat0, lon0 = origin
    x = (lon - lon0) * 111320.0 * math.cos(math.radians(lat0))
    y = (lat - lat0) * 110540.0
    return x, y


def secs(tstr):
    h, m, s = tstr.split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def extract(path, origin, ground_ft, radius_m, step, gap, db):
    alt = {}      # hex -> last altitude ft
    cs = {}       # hex -> callsign
    pts = {}      # hex -> list of (t, x, y, z)
    with gzip.open(path, "rt", errors="replace") as f:
        for ln in f:
            p = ln.rstrip("\n").split(",")
            if len(p) < 16 or p[0] != "MSG":
                continue
            hx = p[4].lower()
            if p[10].strip():
                cs[hx] = p[10].strip()
            if p[11]:
                try:
                    alt[hx] = float(p[11])
                except ValueError:
                    pass
            if p[1] != "3" or not p[14] or not p[15]:
                continue
            try:
                lat, lon = float(p[14]), float(p[15])
                t = secs(p[7])
            except ValueError:
                continue
            a = alt.get(hx)
            if a is None:
                continue
            x, y = to_xy(origin, lat, lon)
            if x * x + y * y > radius_m * radius_m:
                continue
            pts.setdefault(hx, []).append((t, x, y, (a - ground_ft) * FT))

    out = []
    for hx, arr in pts.items():
        arr.sort()
        segs, cur, last_keep = [], [], None
        for t, x, y, z in arr:
            if cur and t - cur[-1][0] > gap:
                if len(cur) >= 3:
                    segs.append(cur)
                cur, last_keep = [], None
            if last_keep is None or t - last_keep >= step:
                # reject single-fix position glitches (> 400 m/s implied)
                if cur:
                    pt, px, py, _ = cur[-1]
                    dt = max(t - pt, 0.1)
                    if math.hypot(x - px, y - py) / dt > 400:
                        continue
                cur.append([round(t, 1), round(x), round(y), round(z)])
                last_keep = t
        if len(cur) >= 3:
            segs.append(cur)
        if not segs:
            continue
        row = db.execute(
            "select aircraft_type, engine_type, n_number, mfr, model from aircraft where hex=?",
            (hx,)).fetchone() if db else None
        out.append({
            "hex": hx,
            "reg": ("N" + row[2]) if row and row[2] else "",
            "model": (f"{row[3]} {row[4]}".strip() if row else ""),
            "cls": classify(row),
            "cs": cs.get(hx, ""),
            "segs": segs,
        })
    out.sort(key=lambda a: a["segs"][0][0][0])
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dates", nargs="+")
    ap.add_argument("--archive", type=Path, required=True, help="directory with sbs-YYYY-MM-DD.csv.gz")
    ap.add_argument("--faa-db", type=Path, help="FAA registry SQLite (see above); optional")
    ap.add_argument("--site", type=Path, default=ROOT / "sim" / "sites" / "local",
                    help="site directory holding site.json; tracks go to <site>/data")
    ap.add_argument("--radius-km", type=float, default=60)
    ap.add_argument("--step", type=float, default=4)
    ap.add_argument("--gap", type=float, default=90)
    a = ap.parse_args(argv)
    site = json.loads((a.site / "site.json").read_text())
    o = site["origin"]
    origin, ground_m = (o["lat"], o["lon"]), float(o["ground_m"])
    out_dir = a.site / "data"
    out_dir.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(f"file:{a.faa_db}?mode=ro", uri=True) if a.faa_db else None
    index_path = out_dir / "index.json"
    index = json.loads(index_path.read_text()) if index_path.exists() else []
    for d in a.dates:
        ac = extract(a.archive / f"sbs-{d}.csv.gz", origin, ground_m / FT,
                     a.radius_km * 1000, a.step, a.gap, db)
        doc = {"date": d, "origin": {"lat": o["lat"], "lon": o["lon"], "ground_m": round(ground_m)},
               "aircraft": ac}
        p = out_dir / f"{d}.json"
        p.write_text(json.dumps(doc, separators=(",", ":")))
        counts = {}
        for x in ac:
            counts[x["cls"]] = counts.get(x["cls"], 0) + 1
        print(f"{d}: {len(ac)} aircraft {counts} -> {p} ({p.stat().st_size // 1000} kB)")
        index = [e for e in index if e["date"] != d]
        index.append({"date": d, "aircraft": len(ac), "classes": counts})
    index.sort(key=lambda e: e["date"])
    index_path.write_text(json.dumps(index, indent=1))


if __name__ == "__main__":
    main()

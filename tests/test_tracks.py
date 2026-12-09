"""Track tools: the synthetic example site is reproducible, and extract_tracks.py
turns SBS recordings into the simulator format. Stdlib only."""
import gzip
import json
import math
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = ROOT / "sim" / "sites" / "example"
sys.path.insert(0, str(ROOT / "tools"))
import extract_tracks  # noqa: E402


class ExampleSite(unittest.TestCase):
    def setUp(self):
        self.site = json.loads((EXAMPLE / "site.json").read_text())
        self.index = json.loads((EXAMPLE / "data" / "index.json").read_text())

    def test_regenerates_byte_identical(self):
        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp) / "example"
            site.mkdir()
            shutil.copy(EXAMPLE / "site.json", site / "site.json")
            subprocess.run([sys.executable, "-I", str(ROOT / "tools" / "synth_tracks.py"), "--site", str(site)],
                           check=True, capture_output=True)
            for name in ("example-day.json", "index.json"):
                self.assertEqual((site / "data" / name).read_bytes(), (EXAMPLE / "data" / name).read_bytes(), name)

    def test_day_is_synthetic_and_well_formed(self):
        for entry in self.index:
            self.assertTrue(entry.get("synthetic"), "the public example site carries synthetic days only")
            day = json.loads((EXAMPLE / "data" / f"{entry['date']}.json").read_text())
            self.assertTrue(day.get("synthetic"))
            for k in ("lat", "lon", "ground_m"):
                self.assertEqual(day["origin"][k], self.site["origin"][k])
            self.assertEqual(len(day["aircraft"]), entry["aircraft"])
            for ac in day["aircraft"]:
                self.assertTrue(ac["hex"].startswith("x") and ac["reg"].startswith("EX-"), ac["hex"])
                for seg in ac["segs"]:
                    self.assertGreaterEqual(len(seg), 3)
                    ts = [p[0] for p in seg]
                    self.assertEqual(ts, sorted(ts))
                    self.assertTrue(all(0 <= t < 86400 for t in ts))
                    self.assertTrue(all(math.hypot(p[1], p[2]) <= 45000 for p in seg))

    def test_hub_is_a_config_value(self):
        hub = self.site["hub"]
        self.assertGreater(math.hypot(hub["x"], hub["y"]), 10000)


def sbs(t, hexid, msg, lat="", lon="", alt="", cs=""):
    f = ["MSG", str(msg), "1", "1", hexid, "1", "2026/01/01", t, "2026/01/01", t,
         cs, alt, "", "", lat, lon, "", "", "", "", "", "0"]
    return ",".join(f)


class ExtractTracks(unittest.TestCase):
    def test_round_trip_from_sbs(self):
        site = json.loads((EXAMPLE / "site.json").read_text())
        lat0, lon0 = site["origin"]["lat"], site["origin"]["lon"]
        ground_ft = site["origin"]["ground_m"] / 0.3048
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "site").mkdir()
            shutil.copy(EXAMPLE / "site.json", tmp / "site" / "site.json")
            lines = [sbs("08:00:00.000", "ABC123", 1, cs="EXA1"), sbs("08:00:00.500", "ABC123", 5, alt=f"{ground_ft + 3281:.0f}")]
            # one aircraft flying east along the origin's latitude at ~100 m/s, a fix every second
            for k in range(60):
                lon = lon0 + (k * 100) / (111320 * math.cos(math.radians(lat0)))
                lines.append(sbs(f"08:00:{k:02d}.900", "ABC123", 3, lat=f"{lat0:.5f}", lon=f"{lon:.5f}",
                                 alt=f"{ground_ft + 3281:.0f}"))
            lines.append(sbs("08:01:00.000", "FFFFFF", 3, lat="45.0", lon="-90.0", alt="30000"))  # far away
            with gzip.open(tmp / "sbs-2026-01-01.csv.gz", "wt") as f:
                f.write("\n".join(lines) + "\n")
            out = subprocess.run([sys.executable, "-I", str(ROOT / "tools" / "extract_tracks.py"),
                                  "--archive", str(tmp), "--site", str(tmp / "site"), "2026-01-01"],
                                 check=True, capture_output=True, text=True).stdout
            self.assertIn("1 aircraft", out)
            day = json.loads((tmp / "site" / "data" / "2026-01-01.json").read_text())
            (ac,) = day["aircraft"]
            self.assertEqual((ac["hex"], ac["cs"], ac["cls"]), ("abc123", "EXA1", "unknown"))
            (seg,) = ac["segs"]
            self.assertEqual(len(seg), 15)                       # one point per 4 s over 60 s
            self.assertAlmostEqual(seg[0][0], 8 * 3600 + 0.9, places=1)
            self.assertLess(abs(seg[-1][1] - 5600), 60)          # x: 56 fixes x 100 m east
            self.assertLess(abs(seg[-1][2]), 5)                  # y: on the origin's latitude
            self.assertLess(abs(seg[0][3] - 1000), 2)            # z: 3281 ft above ground
            index = json.loads((tmp / "site" / "data" / "index.json").read_text())
            self.assertEqual(index, [{"date": "2026-01-01", "aircraft": 1, "classes": {"unknown": 1}}])

    def test_classify(self):
        c = extract_tracks.classify
        self.assertEqual(c(("Rotorcraft", "Turbo-shaft")), "helicopter")
        self.assertEqual(c(("Fixed wing multi engine", "Turbo-prop")), "turboprop")
        self.assertEqual(c(("Fixed wing multi engine", "Turbo-fan")), "jet")
        self.assertEqual(c(("Fixed wing single engine", "Reciprocating")), "piston")
        self.assertEqual(c(None), "unknown")


if __name__ == "__main__":
    unittest.main()

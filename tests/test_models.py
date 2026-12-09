"""Consistency checks on the engineering models. numpy-dependent parts skip without numpy."""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPICE = ROOT / "sim-circuit" / "spice"

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None


class EnergyModel(unittest.TestCase):
    def lat(self):
        m = re.search(r"^LAT_DEG = ([\d.]+)", (SPICE / "energy.py").read_text(), re.M)
        return float(m.group(1))

    def test_results_match_model_latitude(self):
        res = json.loads((SPICE / "energy_results.json").read_text())
        self.assertEqual(res["assumptions"]["lat"], self.lat())
        summary = json.loads((SPICE / "results.json").read_text())["energy_daily_Wh"]
        self.assertAlmostEqual(summary["clear_day_harvest"], round(res["clear_day_harvest_Wh"], 2))

    def test_design_noon_sun_matches_latitude(self):
        noon = 90 - self.lat() - 23.44
        m = re.search(r"Noon sun elevation on 21 December is about (\d+)°", (ROOT / "DESIGN.md").read_text())
        self.assertIsNotNone(m)
        self.assertEqual(int(m.group(1)), round(noon))


@unittest.skipIf(np is None, "numpy not installed")
class RfNoise(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(ROOT / "sim-circuit" / "rf"))
        import rfnoise
        cls.R = rfnoise
        cls.f = np.array([1.09e9, 1.575e9])

    def pad(self):
        R, f = self.R, self.f
        return R.shunt(f, 1 / 292.4) * R.series(f, 17.6) * R.shunt(f, 1 / 292.4)   # 3 dB matched pi pad

    def test_matched_pad_nf_equals_loss(self):
        np.testing.assert_allclose(self.pad().NF(), 3.0, atol=0.02)

    def test_mismatched_line_nf_is_inverse_available_gain(self):
        tl = self.R.tline(self.f, 50, 2.0, 1.0, 1.0)
        _, GA, _, _ = tl.gains(Zs=20 + 10j)
        np.testing.assert_allclose(tl.NF(20 + 10j), -10 * np.log10(GA), atol=1e-6)

    def test_cascade_obeys_friis(self):
        R, f = self.R, self.f
        G = 0.17 * np.exp(1j * np.deg2rad(39))
        S = np.zeros((2, 2, 2), complex)
        S[:, 0, 0] = 0.3; S[:, 1, 0] = 10; S[:, 0, 1] = 0.02; S[:, 1, 1] = 0.3
        amp = R.active(f, S, np.array([0.22, 0.22]), np.array([G, G]), 1.93)
        pad = self.pad()
        _, GA, _, Zout = pad.gains()
        friis = pad.F() + (amp.F(Zout) - 1) / GA
        np.testing.assert_allclose((pad * amp).NF(), 10 * np.log10(friis), atol=1e-6)


if __name__ == "__main__":
    unittest.main()

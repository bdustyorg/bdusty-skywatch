"""Skywatch solar node: openEMS antenna model (915 MHz whip + GNSS patch in the case).

Geometry follows cad/src/node_case.py (world frame, mm): x = east, y = north (back of the
case), z = up. Origin = front-bottom-centre of the housing. The panel faces south (-y).

Run inside the sim container:
    sim-circuit/run.sh python3 /work/sim-circuit/antenna/antsim.py <case-name> [<case-name> ...]
Cases are defined in cases.py. Each run writes runs/<name>/result.npz and the openEMS data
in runs/<name>/sim (deleted after post-processing unless KEEP=1).
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import time

import numpy as np

for _a, _t in (("float", float), ("int", int), ("complex", complex), ("bool", bool)):
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        setattr(np, _a, _t)  # openEMS 0.0.35 python uses removed numpy aliases
from CSXCAD import ContinuousStructure
from CSXCAD.SmoothMeshLines import SmoothMeshLines
from openEMS import openEMS
from openEMS.physical_constants import C0, EPS0

HERE = os.path.dirname(os.path.abspath(__file__))
RUNS = os.path.join(HERE, "runs")
NTHREADS = int(os.environ.get("NTHREADS", "14"))

# ---------------------------------------------------------------- case geometry (CAD)
W, D, H, T = 210.0, 56.0, 160.0, 3.0
LID_T = 3.0
CY = D / 2
PANEL = dict(x0=-67.5, x1=67.5, z0=45.0, z1=155.0, y=-1.5)
PCB = dict(x0=-90.0, x1=90.0, y0=CY - 15, y1=CY + 15, z=12.0)
CELLS = [dict(x0=2.5, x1=67.5, y=14.3, z=62.5, r=9.2), dict(x0=2.5, x1=67.5, y=14.3, z=82.5, r=9.2)]
POLE_R = 24.0
POLE_Y_CAD = D + LID_T + 17 + 24  # 100 mm
GNSS_X, GNSS_Y = -10.0, CY

# ---------------------------------------------------------------- defaults
DEFAULT = dict(
    band="lora",            # lora (915 MHz) | gnss (1575.42 MHz)
    ant="sleeve",           # quarter | sleeve | efhw | none
    mount="top",            # top | side
    ant_x=70.0,             # x of the top-mount SMA
    # whip dimensions (mm); tuned in cases.py
    Lq=76.0,                # quarter-wave conductor length above the port
    Lh=20.0, Ls=74.0, Lr=74.0,   # sleeve: hinge (coax only), sleeve, top radiator
    Le=152.0,               # end-fed half-wave conductor length
    whip_w=4.0,             # square conductor side (r_eq ~ 0.59 w)
    case=True,              # plastic housing, panel, PCB, cells, wires
    plastic_eps=2.9, plastic_tand=0.01,
    panel=True, cells=True, wires=True,
    pole=dict(y=POLE_Y_CAD, x=0.0, ztop=280.0),   # None = no pole
    pole_bottom="pml",      # pml (runs into the PML) | value (z of bottom end)
    gnss=True,              # GNSS patch present
    gnss_port="term",       # term (50 ohm, passive) | excite | none
    gnss_x=GNSS_X, gnss_y=GNSS_Y,
    gnss_gap=0.0,           # air gap between the patch element and the inside of the top wall
    gnss_gnd=25.0,          # square ground plate side under the ceramic (mm)
    gnss_wall=True,         # plastic top wall above the patch (only used when case=False)
    gnss_alone=False,       # patch + optional wall slab only (no case, no whip)
    patch=dict(L=19.0, c=2.0, d=2.0, eps=20.0, tand=0.0005, h=4.0, cer=25.0, diag=1),
    fine=None,              # fine mesh (mm) near feeds; default per band
    maxres=None,            # max cell (mm); default lambda/30 per band
    margin=None,            # air margin from structure to PML (mm)
    endcrit=None,
    nf2ff_freqs=None,
    theta_step=3.0, phi_step=5.0,
)


def deep_update(d, u):
    d = json.loads(json.dumps(d))
    for k, v in u.items():
        if isinstance(v, dict) and isinstance(d.get(k), dict):
            d[k].update(v)
        else:
            d[k] = v
    return d


class Model:
    def __init__(self, cfg):
        self.cfg = cfg
        self.lines = {"x": set(), "y": set(), "z": set()}
        self.fine = {"x": [], "y": [], "z": []}  # (lo, hi, step) refinement windows
        self.bbox = np.array([[1e9, 1e9, 1e9], [-1e9, -1e9, -1e9]])
        self.ports = []
        self.prims = []  # (kind, name, a, b, extra) for drawing

    # -- helpers
    def _grow(self, a, b):
        a, b = np.minimum(a, b), np.maximum(a, b)
        self.bbox[0] = np.minimum(self.bbox[0], a)
        self.bbox[1] = np.maximum(self.bbox[1], b)

    def edges(self, a, b, axes="xyz"):
        for i, ax in enumerate("xyz"):
            if ax in axes:
                self.lines[ax].add(round(float(a[i]), 3))
                self.lines[ax].add(round(float(b[i]), 3))

    def box(self, prop, a, b, pri=10, mesh=True, grow=True):
        prop.AddBox(list(map(float, a)), list(map(float, b)), priority=pri)
        self.prims.append(("box", prop.GetName(), list(map(float, a)), list(map(float, b)), None))
        if mesh:
            self.edges(a, b)
        if grow:
            self._grow(np.array(a, float), np.array(b, float))

    def refine(self, ax, lo, hi, step):
        self.fine[ax].append((lo, hi, step))

    def wire(self, prop, pts, pri=10):
        """Manhattan thin wire (zero radius, on mesh edges)."""
        pts = np.array(pts, float)
        for p in pts:
            for i, ax in enumerate("xyz"):
                self.lines[ax].add(round(float(p[i]), 3))
        prop.AddCurve(pts.T.tolist(), priority=pri)
        self.prims.append(("wire", prop.GetName(), pts.tolist(), None, None))
        self._grow(pts.min(0), pts.max(0))

    # -- build
    def build(self, sim_path):
        c = self.cfg
        lora = c["band"] == "lora"
        self.f0 = 915e6 if lora else 1575.42e6
        self.fc = 400e6 if lora else 250e6
        lam = C0 / self.f0 * 1e3
        fine = c["fine"] or (1.0 if lora else 0.5)
        maxres = c["maxres"] or lam / 30
        margin = c["margin"] or (lam / 4 if lora else lam / 3)
        self.fine_res = fine

        FDTD = openEMS(EndCriteria=c["endcrit"] or (1e-4 if lora else 1e-5), NrTS=int(c.get("nrts", 400000)))
        FDTD.SetGaussExcite(self.f0, self.fc)
        FDTD.SetBoundaryCond(["PML_8"] * 6)
        CSX = ContinuousStructure()
        FDTD.SetCSX(CSX)
        mesh = CSX.GetGrid()
        mesh.SetDeltaUnit(1e-3)
        self.FDTD, self.CSX = FDTD, CSX

        pec = CSX.AddMetal("pec")
        self.pec = pec
        w = 2 * np.pi * self.f0
        if c["gnss_alone"]:
            self.build_patch(pec, wall=c["gnss_wall"])
        else:
            if c["case"]:
                self.build_case(pec)
            if c["pole"]:
                self.build_pole(pec)
            if c["ant"] != "none":
                self.build_whip(pec)
            if c["gnss"]:
                self.build_patch(pec, wall=False)

        # ---- mesh
        # air margin, then 8 PML cells at maxres (PML_8 eats the outer 8 cells)
        lo = self.bbox[0] - margin - 8 * maxres
        hi = self.bbox[1] + margin + 8 * maxres
        lo, hi = np.floor(lo), np.ceil(hi)
        mesh_lines = {}
        for i, ax in enumerate("xyz"):
            L = set(self.lines[ax])
            L.add(float(lo[i]))
            L.add(float(hi[i]))
            for (a, b, s) in self.fine[ax]:
                n = max(int(np.ceil((b - a) / s)), 1)
                L.update(np.round(np.linspace(a, b, n + 1), 3).tolist())
            L = np.array(sorted(v for v in L if lo[i] - 1e-6 <= v <= hi[i] + 1e-6))
            # merge lines closer than ~fine/2 (keeps the timestep sane)
            keep = [L[0]]
            for v in L[1:]:
                if v - keep[-1] >= 0.45 * fine:
                    keep.append(v)
            L = np.array(keep)
            L = SmoothMeshLines(L, maxres, 1.4)
            mesh_lines[ax] = L
            mesh.SetLines(ax, L)
        self.mesh_lines = mesh_lines
        self.ncells = int(np.prod([len(v) for v in mesh_lines.values()]))

        # ---- ports (after mesh so the port snaps to lines that exist)
        self.port_objs = []
        for (nr, a, b, d, exc) in self.ports:
            p = FDTD.AddLumpedPort(nr, 50, a, b, d, excite=exc, priority=50)
            self.port_objs.append(p)

        # nf2ff box: 4 cells inside the PML-adjacent margin
        # nf2ff box halfway through the air margin, snapped to mesh lines
        snap = lambda L, v: float(L[np.argmin(np.abs(L - v))])
        nfa = [snap(mesh_lines[ax], self.bbox[0][i] - margin / 2) for i, ax in enumerate("xyz")]
        nfb = [snap(mesh_lines[ax], self.bbox[1][i] + margin / 2) for i, ax in enumerate("xyz")]
        self.nf_box = (nfa, nfb)
        # NOTE: an explicit box at bbox +/- margin/2 gave wrong Prad/patterns (eff 0.5, asymmetric
        # omni). The automatic box (just inside the PML) matches the reference dipole; use it.
        if c.get("nf_auto", True):
            self.nf2ff = FDTD.CreateNF2FFBox()
        else:
            self.nf2ff = FDTD.CreateNF2FFBox(start=nfa, stop=nfb)
        # frequency-domain E field on planes (dump_type 10), hdf5: dump_plane=("y", 28) -> Ef_plane.h5,
        # dump_plane2=("z", 220) -> Ef_plane2.h5
        for key, dname in (("dump_plane", "Ef_plane"), ("dump_plane2", "Ef_plane2")):
            if not c.get(key):
                continue
            ax, v = c[key]
            i = "xyz".index(ax)
            a = [mesh_lines[k][9] for k in "xyz"]
            b = [mesh_lines[k][-10] for k in "xyz"]  # whole air region (outside PML)
            vv = float(mesh_lines[ax][np.argmin(np.abs(mesh_lines[ax] - v))])
            a[i] = b[i] = vv
            dmp = CSX.AddDump(dname, dump_type=10, frequency=[self.f0], file_type=1)
            dmp.AddBox(a, b)
        os.makedirs(sim_path, exist_ok=True)
        CSX.Write2XML(os.path.join(sim_path, "geom.xml"))

    def lossy(self, name, eps, tand):
        w = 2 * np.pi * self.f0
        return self.CSX.AddMaterial(name, epsilon=eps, kappa=w * EPS0 * eps * tand)

    def build_case(self, pec):
        c = self.cfg
        plastic = self.lossy("plastic", c["plastic_eps"], c["plastic_tand"])
        air = self.CSX.AddMaterial("air_in", epsilon=1.0)
        self.box(plastic, [-W / 2, 0, 0], [W / 2, D + LID_T, H], pri=1)
        self.box(air, [-W / 2 + T, T, T], [W / 2 - T, D, H - T], pri=2)
        if c["panel"]:
            p = PANEL
            self.box(pec, [p["x0"], p["y"], p["z0"]], [p["x1"], p["y"], p["z1"]])
        p = PCB
        self.box(pec, [p["x0"], p["y0"], p["z"]], [p["x1"], p["y1"], p["z"]])
        if c["cells"]:
            for cl in CELLS:
                pec.AddCylinder([cl["x0"], cl["y"], cl["z"]], [cl["x1"], cl["y"], cl["z"]], cl["r"], priority=10)
                self.prims.append(("cylx", "cell", [cl["x0"], cl["y"], cl["z"]], [cl["x1"], cl["y"], cl["z"]], cl["r"]))
                self.edges([cl["x0"], cl["y"] - cl["r"], cl["z"] - cl["r"]], [cl["x1"], cl["y"] + cl["r"], cl["z"] + cl["r"]])
                self.lines["y"].add(cl["y"])
                self.lines["z"].add(cl["z"])
                self.refine("y", cl["y"] - cl["r"], cl["y"] + cl["r"], 3.0)
                self.refine("z", cl["z"] - cl["r"], cl["z"] + cl["r"], 3.0)
            # holder strap: cells in parallel; wire to J2
            self.wire(pec, [[35, 14.3, 62.5], [35, 14.3, 82.5]])
        if c["wires"]:
            if c["cells"]:
                self.wire(pec, [[5, 14.3, 62.5], [-14, 14.3, 62.5], [-14, 38, 62.5], [-14, 38, PCB["z"]]])
            if c["panel"]:
                self.wire(pec, [[-40, PANEL["y"], 70], [-40, 38, 70], [-59, 38, 70], [-59, 38, PCB["z"]]])
            if c["gnss"]:
                gz = self.gnss_z()["gnd"]
                gy1 = c["gnss_y"] + c["gnss_gnd"] / 2 - 1
                self.wire(pec, [[63, 16, PCB["z"]], [63, 16, 30], [63, 50, 30], [63, 50, 110],
                                [c["gnss_x"], 50, 110], [c["gnss_x"], 50, gz - 6], [c["gnss_x"], min(gy1, 50), gz - 6],
                                [c["gnss_x"], min(gy1, 50), gz]])

    def build_pole(self, pec):
        c = self.cfg
        p = c["pole"]
        zbot = -400.0 if c["pole_bottom"] == "pml" else float(c["pole_bottom"])
        pec.AddCylinder([p["x"], p["y"], zbot], [p["x"], p["y"], p["ztop"]], POLE_R, priority=10)
        self.prims.append(("cylz", "pole", [p["x"], p["y"], zbot], [p["x"], p["y"], p["ztop"]], POLE_R))
        a = [p["x"] - POLE_R, p["y"] - POLE_R, p["ztop"]]
        b = [p["x"] + POLE_R, p["y"] + POLE_R, p["ztop"]]
        self.edges(a, b)
        self.lines["x"].add(p["x"]); self.lines["y"].add(p["y"])
        self.refine("x", p["x"] - POLE_R, p["x"] + POLE_R, 6.0)
        self.refine("y", p["y"] - POLE_R, p["y"] + POLE_R, 6.0)
        zb = zbot if c["pole_bottom"] != "pml" else -60.0  # bbox: bottom margin set by case
        self._grow(np.array(a, float) - [0, 0, p["ztop"] - zb], np.array(b, float))
        if c["pole_bottom"] != "pml":
            self.lines["z"].add(zbot)

    # ---------------------------------------------------------------- whip
    def whip_geometry(self):
        """Return (sma boxes, path from SMA tip to the vertical axis start, port spec)."""
        c = self.cfg
        if c["mount"] == "top":
            x, y = c["ant_x"], CY
            sma = [([x - 3, y - 3, H - T - 12], [x + 3, y + 3, H + 9]), ([x - 5, y - 5, H], [x + 5, y + 5, H + 3])]
            tip = np.array([x, y, H + 9])
            return sma, tip, "z", np.array([x, y, H + 9])
        if c["mount"] == "side":
            # SMA through the east wall at z = 140, whip hinged 90 deg to vertical
            z, y = c.get("side_z", 140.0), CY
            x0 = W / 2
            sma = [([x0 - T - 12, y - 3, z - 3], [x0 + 9, y + 3, z + 3]), ([x0, y - 5, z - 5], [x0 + 3, y + 5, z + 5])]
            tip = np.array([x0 + 9, y, z])
            return sma, tip, "x", np.array([x0 + 9 + 14, y, z])
        raise ValueError(c["mount"])

    def whip_exc(self):
        return 1.0 if self.cfg["band"] == "lora" else 0.0

    def build_whip(self, pec):
        c = self.cfg
        sma, tip, sdir, axis0 = self.whip_geometry()
        for a, b in sma:
            self.box(pec, a, b)
        hw = c["whip_w"] / 2
        f = self.fine_res
        ax_x, ax_y = axis0[0], axis0[1]
        for ax, v in (("x", ax_x), ("y", ax_y)):
            self.refine(ax, v - 6, v + 6, f)
        # pigtail shield from J4 to the SMA bottom (thin wire)
        if c["case"] and c["wires"]:
            if c["mount"] == "top":
                xs = c["ant_x"]
                self.wire(pec, [[7, 40, PCB["z"]], [7, 40, 135], [xs, 40, 135], [xs, CY, 135], [xs, CY, H - T - 12]])
            else:
                self.wire(pec, [[7, 40, PCB["z"]], [7, 40, 120], [80, 40, 120], [80, CY, 120],
                                [80, CY, c.get("side_z", 140.0)], [W / 2 - T - 12, CY, c.get("side_z", 140.0)]])
        gap = 2.0
        kind = c["ant"]
        if kind in ("quarter", "efhw"):
            L = c["Lq"] if kind == "quarter" else c["Le"]
            # port at the SMA tip
            pa = tip.copy(); pb = tip.copy()
            i = "xyz".index(sdir)
            pb[i] += gap
            pa2 = pa.copy(); pb2 = pb.copy()
            for j in range(3):
                if j != i:
                    pa2[j] -= 1; pb2[j] += 1
            self.ports.append((1, pa2.tolist(), pb2.tolist(), sdir, self.whip_exc()))
            self.edges(pa2, pb2)
            self._grow(pa2, pb2)
            seg_start = pb.copy()
            remaining = L
            if c["mount"] == "side":
                # horizontal hinge stub to the vertical axis
                d = axis0[0] - seg_start[0]
                self.box(pec, [seg_start[0], ax_y - hw, axis0[2] - hw], [axis0[0] + hw, ax_y + hw, axis0[2] + hw])
                self.refine("z", axis0[2] - 6, axis0[2] + 6, f)
                remaining -= d
                zs = axis0[2] + hw
            else:
                zs = seg_start[2]
            self.box(pec, [ax_x - hw, ax_y - hw, zs], [ax_x + hw, ax_y + hw, zs + remaining])
            self.refine("z", tip[2] - 4, tip[2] + 6, f)
            self.feed_z = tip[2]
            return
        if kind == "sleeve":
            # coax outer (2 x 2) from SMA tip to the feed point, sleeve tube around it (open at the
            # bottom, shorted to the coax outer at the top), feed gap, top radiator.
            z0 = tip[2] if c["mount"] == "top" else axis0[2]
            if c["mount"] == "side":
                self.box(pec, [tip[0], ax_y - 1, z0 - 1], [ax_x + 1, ax_y + 1, z0 + 1])
                self.refine("z", z0 - 6, z0 + 6, f)
            zsb = z0 + c["Lh"]
            zf = zsb + c["Ls"]
            self.box(pec, [ax_x - 1, ax_y - 1, z0], [ax_x + 1, ax_y + 1, zf])
            s = 5.0
            for (a, b) in (([ax_x - s, ax_y - s, zsb], [ax_x - s, ax_y + s, zf]),
                           ([ax_x + s, ax_y - s, zsb], [ax_x + s, ax_y + s, zf]),
                           ([ax_x - s, ax_y - s, zsb], [ax_x + s, ax_y - s, zf]),
                           ([ax_x - s, ax_y + s, zsb], [ax_x + s, ax_y + s, zf]),
                           ([ax_x - s, ax_y - s, zf], [ax_x + s, ax_y + s, zf])):
                self.box(pec, a, b)
            self.ports.append((1, [ax_x - 1, ax_y - 1, zf], [ax_x + 1, ax_y + 1, zf + gap], "z", self.whip_exc()))
            self.box(pec, [ax_x - hw, ax_y - hw, zf + gap], [ax_x + hw, ax_y + hw, zf + gap + c["Lr"]])
            self.refine("z", zf - 4, zf + gap + 4, f)
            self.feed_z = zf
            return
        raise ValueError(kind)

    # ---------------------------------------------------------------- GNSS patch
    def gnss_z(self):
        c = self.cfg
        p = c["patch"]
        top = H - T - c["gnss_gap"]  # element plane
        return dict(el=top, gnd=top - p["h"])

    def build_patch(self, pec, wall):
        c = self.cfg
        p = c["patch"]
        x0, y0 = c["gnss_x"], c["gnss_y"]
        z = self.gnss_z()
        cer = self.lossy("ceramic", p["eps"], p["tand"])
        hc = p["cer"] / 2
        self.box(cer, [x0 - hc, y0 - hc, z["gnd"]], [x0 + hc, y0 + hc, z["el"]], pri=5)
        g = c["gnss_gnd"] / 2
        self.box(pec, [x0 - g, y0 - g, z["gnd"]], [x0 + g, y0 + g, z["gnd"]])
        # element: square L with two opposite corners truncated by c (legs)
        L, t = p["L"] / 2, p["c"]
        if p["diag"] > 0:  # truncate (+,+) and (-,-)
            pts = [(-L, -L + t), (-L + t, -L), (L, -L), (L, L - t), (L - t, L), (-L, L)]
        else:              # truncate (+,-) and (-,+)
            pts = [(-L, -L), (L - t, -L), (L, -L + t), (L, L), (-L + t, L), (-L, L - t)]
        xs = [x0 + a for a, b in pts]
        ys = [y0 + b for a, b in pts]
        pec.AddPolygon([xs, ys], "z", z["el"], priority=20)
        self.prims.append(("poly", "patch", [xs, ys], z["el"], None))
        self.edges([x0 - L, y0 - L, z["el"]], [x0 + L, y0 + L, z["el"]])
        f = self.fine_res if c["band"] == "gnss" else 1.0
        self.refine("x", x0 - hc - 1, x0 + hc + 1, f)
        self.refine("y", y0 - hc - 1, y0 + hc + 1, f)
        self.refine("z", z["gnd"], z["el"], min(1.0, p["h"] / 4))
        # probe feed (lumped port across the ceramic), offset along +x from the centre
        fx = x0 + p["d"]
        if c["gnss_port"] != "none":
            exc = 1.0 if c["band"] == "gnss" else 0.0
            a = [fx - 0.5 * f, y0 - 0.5 * f, z["gnd"]]
            b = [fx + 0.5 * f, y0 + 0.5 * f, z["el"]]
            self.ports.append((2, a, b, "z", exc))
            self.edges(a, b)
        if wall:
            plastic = self.lossy("plastic", c["plastic_eps"], c["plastic_tand"])
            s = c.get("wall_size", 100.0) / 2
            self.box(plastic, [x0 - s, y0 - s, H - T], [x0 + s, y0 + s, H], pri=1)
        self.refine("z", z["el"], H, 1.0)


# ---------------------------------------------------------------- post-processing
def realized_gain(nf, P_inc):
    """Return realized gain total, theta, phi, RHCP, LHCP (linear) for nf2ff result index 0."""
    out = []
    for fi in range(len(nf.freq)):
        Et, Ep = nf.E_theta[fi], nf.E_phi[fi]
        r = nf.r
        Z0 = 376.73
        U = lambda E: (r ** 2) * np.abs(E) ** 2 / (2 * Z0)
        ER = (Et + 1j * Ep) / np.sqrt(2)
        EL = (Et - 1j * Ep) / np.sqrt(2)
        k = 4 * np.pi / P_inc[fi]
        out.append(dict(tot=k * U(np.sqrt(np.abs(Et) ** 2 + np.abs(Ep) ** 2)), th=k * U(Et), ph=k * U(Ep),
                        R=k * U(ER), L=k * U(EL), Prad=float(nf.Prad[fi])))
    return out


def run_case(name, cfg):
    os.chdir(HERE)  # openEMS leaves cwd in the (deleted) sim dir
    path = os.path.join(RUNS, name)
    sim_path = os.path.join(path, "sim")
    if os.path.exists(sim_path):
        shutil.rmtree(sim_path)
    os.makedirs(path, exist_ok=True)
    m = Model(cfg)
    m.build(sim_path)
    t0 = time.time()
    print(f"[{name}] cells {m.ncells/1e6:.2f} M  lines {[len(v) for v in m.mesh_lines.values()]}", flush=True)
    m.FDTD.Run(sim_path, cleanup=False, verbose=0, numThreads=NTHREADS)
    trun = time.time() - t0
    lora = cfg["band"] == "lora"
    f = np.linspace(800e6, 1030e6, 231) if lora else np.linspace(1500e6, 1650e6, 301)
    res = dict(f=f, cfg=json.dumps(cfg), ncells=m.ncells, trun=trun,
               nlines=np.array([len(m.mesh_lines[a]) for a in "xyz"]))
    exc = None
    for p in m.port_objs:
        p.CalcPort(sim_path, f, ref_impedance=50)
        res[f"p{p.number}_uinc"] = p.uf_inc
        res[f"p{p.number}_uref"] = p.uf_ref
        res[f"p{p.number}_utot"] = p.uf_tot
        res[f"p{p.number}_itot"] = p.if_tot
        res[f"p{p.number}_Pinc"] = p.P_inc
        if p.excite:
            exc = p
    s11 = exc.uf_ref / exc.uf_inc
    res["s11"] = s11
    res["zin"] = exc.uf_tot / exc.if_tot
    for p in m.port_objs:
        if p is not exc:
            res["s_other"] = p.uf_ref / exc.uf_inc  # passive port: reflected = outgoing wave

    # far field
    if cfg["nf2ff_freqs"]:
        ffreq = np.array(cfg["nf2ff_freqs"], float)
    else:
        ffreq = np.array([902e6, 915e6, 928e6]) if lora else np.array([1575.42e6])
    th = np.arange(0, 180 + 1e-6, cfg["theta_step"])
    ph = np.arange(0, 360, cfg["phi_step"])
    nf = m.nf2ff.CalcNF2FF(sim_path, ffreq, th, ph, center=[0, 0, 0])
    Pinc = np.interp(ffreq, f, exc.P_inc)
    G = realized_gain(nf, Pinc)
    res.update(ff_f=ffreq, theta=th, phi=ph, Pinc_ff=Pinc)
    for i, g in enumerate(G):
        for k in ("tot", "th", "ph", "R", "L"):
            res[f"G{k}_{i}"] = g[k]
        res[f"Prad_{i}"] = g["Prad"]
    if not lora:
        # zenith CP vs frequency (cheap: one direction, many frequencies)
        fz = np.linspace(1540e6, 1620e6, 81)
        nz = m.nf2ff.CalcNF2FF(sim_path, fz, [0.0], [0.0], center=[0, 0, 0], outfile="zen.h5")
        Pz = np.interp(fz, f, exc.P_inc)
        Gz = realized_gain(nz, Pz)
        res["zen_f"] = fz
        res["zen_R"] = np.array([g["R"][0, 0] for g in Gz])
        res["zen_L"] = np.array([g["L"][0, 0] for g in Gz])
    np.savez_compressed(os.path.join(path, "result.npz"), **res)
    summ = summarize(res)
    with open(os.path.join(path, "summary.json"), "w") as fh:
        json.dump(summ, fh, indent=1)
    print(f"[{name}] done in {trun:.0f}s: {json.dumps(summ)}", flush=True)
    for dname in ("Ef_plane", "Ef_plane2"):
        src = os.path.join(sim_path, dname + ".h5")
        if os.path.exists(src):
            shutil.copy(src, os.path.join(path, dname + ".h5"))
    with open(os.path.join(path, "mesh.json"), "w") as fh:
        json.dump({a: [float(v) for v in m.mesh_lines[a]] for a in "xyz"}, fh)
    if not os.environ.get("KEEP"):
        shutil.rmtree(sim_path, ignore_errors=True)
    return summ


def db(x):
    return 10 * np.log10(np.maximum(np.abs(x), 1e-30))


def summarize(r):
    cfg = json.loads(str(r["cfg"]))
    f = r["f"]
    s11 = db(np.abs(r["s11"]) ** 2)
    out = dict(ncells_M=round(r["ncells"] / 1e6, 3), trun_s=round(float(r["trun"])))
    th = r["theta"]
    if cfg["band"] == "lora":
        band = (f >= 902e6) & (f <= 928e6)
        out["s11_band_max_db"] = round(float(s11[band].max()), 2)
        out["s11_915_db"] = round(float(np.interp(915e6, f, s11)), 2)
        out["f_s11_min_MHz"] = round(float(f[np.argmin(s11)] / 1e6), 1)
        z = np.interp(915e6, f, r["zin"].real) + 1j * np.interp(915e6, f, r["zin"].imag)
        out["zin_915"] = [round(z.real, 1), round(z.imag, 1)]
        ih = int(np.argmin(np.abs(th - 90)))
        for i, ff in enumerate(r["ff_f"]):
            g = r[f"Gtot_{i}"]
            hor = g[ih, :]
            tag = f"{ff/1e6:.0f}"
            out[f"hor_mean_dbi_{tag}"] = round(float(db(hor.mean())), 2)
            out[f"hor_min_dbi_{tag}"] = round(float(db(hor.min())), 2)
            out[f"hor_max_dbi_{tag}"] = round(float(db(hor.max())), 2)
            out[f"peak_dbi_{tag}"] = round(float(db(g.max())), 2)
            # radiation efficiency (Prad / accepted)
            acc = r["Pinc_ff"][i] * (1 - np.interp(ff, f, np.abs(r["s11"]) ** 2))
            out[f"rad_eff_{tag}"] = round(float(r[f"Prad_{i}"] / acc), 3)
        if "s_other" in r:
            out["s21_915_db"] = round(float(np.interp(915e6, f, db(np.abs(r["s_other"]) ** 2))), 2)
    else:
        out["f_s11_min_MHz"] = round(float(f[np.argmin(s11)] / 1e6), 2)
        out["s11_min_db"] = round(float(s11.min()), 2)
        out["s11_1575_db"] = round(float(np.interp(1575.42e6, f, s11)), 2)
        fz = r["zen_f"]
        R, L = r["zen_R"], r["zen_L"]
        ar = (np.sqrt(R) + np.sqrt(L)) / np.abs(np.sqrt(R) - np.sqrt(L))
        ar_db = 20 * np.log10(ar)
        out["f_ar_min_MHz"] = round(float(fz[np.argmin(ar_db)] / 1e6), 2)
        out["ar_min_db"] = round(float(ar_db.min()), 2)
        out["ar_1575_db"] = round(float(np.interp(1575.42e6, fz, ar_db)), 2)
        out["f_rhcp_peak_MHz"] = round(float(fz[np.argmax(R)] / 1e6), 2)
        out["zen_rhcp_1575_dbic"] = round(float(np.interp(1575.42e6, fz, db(R))), 2)
        out["zen_lhcp_1575_dbic"] = round(float(np.interp(1575.42e6, fz, db(L))), 2)
        out["zen_rhcp_peak_dbic"] = round(float(db(R.max())), 2)
        gR = r["GR_0"]
        up = th <= 90
        # elevation 10..90 deg mean RHCP (linear average over solid angle)
        el = 90 - th
        sel = (el >= 10)
        wts = np.sin(np.deg2rad(th[sel]))[:, None]
        out["rhcp_mean_el10_dbic"] = round(float(db((gR[sel] * wts).sum() / (wts.sum() * gR.shape[1]))), 2)
        for e in (10, 20, 30, 45):
            ii = int(np.argmin(np.abs(el - e)))
            out[f"rhcp_el{e}_min_dbic"] = round(float(db(gR[ii].min())), 2)
            out[f"rhcp_el{e}_mean_dbic"] = round(float(db(gR[ii].mean())), 2)
    return out


if __name__ == "__main__":
    sys.path.insert(0, HERE)
    from cases import CASES
    names = sys.argv[1:]
    allres = {}
    for n in names:
        cfg = deep_update(DEFAULT, CASES[n])
        try:
            allres[n] = run_case(n, cfg)
        except Exception as e:  # keep going with the other cases
            import traceback
            traceback.print_exc()
            print(f"[{n}] FAILED {e}", flush=True)

"""openEMS helpers for skywatch trace EM (units: mm).

Stackup (JLC04161H-7628, [verify against JLC]): L1 copper 35 um on 0.2104 mm prepreg (eps_r 4.4,
tan_d 0.02) over L2 (GND).  L2 is either the PEC z-min boundary (fast) or an explicit sheet with
voids, in which case the core below goes down to L4 (PEC boundary) at z = -1.31 mm.
Solder mask is not modelled in 3-D (the 2-D solver covers it: about -1 ohm).
"""
import os, json
import numpy as np
np.int = int  # openEMS 0.0.35 ports.py uses np.int (removed in numpy >= 1.24)
np.float = float
from CSXCAD import ContinuousStructure
from openEMS import openEMS
from openEMS.physical_constants import EPS0, C0

H = 0.2104
T = 0.035
ER = 4.4
TAND = 0.02
Z_L4 = -1.31
F0, FC = 1.5e9, 1.4e9
NTHREADS = 12


def smooth(lines, maxres, ratio=1.4, mindist=0.012):
    """Keep given lines (merged if closer than mindist) and fill with CSXCAD's SmoothMeshLines."""
    from CSXCAD.CSRectGrid import CSRectGrid
    lines = np.unique(np.round(np.asarray(lines, float), 5))
    keep = [lines[0]]
    for v in lines[1:]:
        if v - keep[-1] >= mindist:
            keep.append(v)
    g = CSRectGrid()
    g.SetLines('x', np.array(keep))
    g.SmoothMeshLines('x', maxres, ratio)
    return np.array(g.GetLines('x'))


def edge_lines(x0, x1, fine):
    """1/3-2/3 rule lines around a metal edge."""
    return [x0 - fine / 3 * 1, x0 + fine * 2 / 3, x1 - fine * 2 / 3, x1 + fine / 3]


class Model:
    def __init__(self, name, sim_root, box, l2='boundary', air=2.0, bc_x=('MUR', 'MUR'), bc_y=('MUR', 'MUR'), endcrit=1e-4, nrts=400000, t=None):
        self.name = name
        self.t = T if t is None else t
        self.path = os.path.join(sim_root, name)
        self.box = box  # (x0, x1, y0, y1)
        self.l2 = l2
        self.FDTD = openEMS(NrTS=nrts, EndCriteria=endcrit)
        self.FDTD.SetGaussExcite(F0, FC)
        zmin_bc = 'PEC'
        self.FDTD.SetBoundaryCond([bc_x[0], bc_x[1], bc_y[0], bc_y[1], zmin_bc, 'MUR'])
        self.CSX = ContinuousStructure()
        self.FDTD.SetCSX(self.CSX)
        self.mesh = self.CSX.GetGrid()
        self.mesh.SetDeltaUnit(1e-3)
        self.air = air
        self.zbot = 0.0 if l2 == 'boundary' else Z_L4
        kappa = 2 * np.pi * F0 * EPS0 * ER * TAND
        self.sub = self.CSX.AddMaterial('FR4', epsilon=ER, kappa=kappa)
        self.cu = self.CSX.AddMetal('cu')
        self.airm = self.CSX.AddMaterial('air', epsilon=1.0)
        self.xl, self.yl = [box[0], box[1]], [box[2], box[3]]
        self.rects = []   # for plotting: (kind, x0, y0, x1, y1)
        self.vias = []
        self.ports = []
        self.board_x1 = None

    def substrate(self, x0, x1, y0, y1):
        self.sub.AddBox([x0, y0, self.zbot], [x1, y1, H], priority=1)
        self.xl += [x0, x1]

    def l2_sheet(self, voids=()):
        """explicit L2 copper (z = 0) with rectangular voids (only when l2 != 'boundary')."""
        x0, x1, y0, y1 = self.box
        self.cu.AddBox([x0, y0, 0], [x1, y1, 0], priority=5)
        for (a, b, c, d) in voids:
            self.sub.AddBox([a, c, -0.001], [b, d, 0.001], priority=6)
            self.xl += [a, b]; self.yl += [c, d]
            self.rects.append(('void', a, c, b, d))

    def rect(self, x0, y0, x1, y1, kind='cu', mesh=True, prio=30):
        x0, x1 = sorted([x0, x1]); y0, y1 = sorted([y0, y1])
        self.cu.AddBox([x0, y0, H], [x1, y1, H + self.t], priority=prio)
        self.rects.append((kind, x0, y0, x1, y1))
        if mesh:
            self.xl += [x0, x1]; self.yl += [y0, y1]

    def poly(self, pts, kind='pour', prio=10, hole=False):
        pts = np.asarray(pts)
        prop = self.airm if hole else self.cu
        if self.t > 0:
            prop.AddLinPoly(points=[pts[:, 0], pts[:, 1]], norm_dir='z', elevation=H, length=self.t, priority=prio)
        else:
            prop.AddPolygon(points=[pts[:, 0], pts[:, 1]], norm_dir='z', elevation=H, priority=prio)
        self.rects.append(('hole' if hole else kind, pts))

    def via(self, x, y, drill, top=None):
        top = H + self.t if top is None else top
        self.cu.AddCylinder([x, y, 0], [x, y, top], drill / 2, priority=40)
        self.vias.append((x, y, drill))

    def trace(self, pts, width, kind='trace'):
        for (xa, ya), (xb, yb) in zip(pts[:-1], pts[1:]):
            if abs(ya - yb) < 1e-9:
                self.rect(min(xa, xb), ya - width / 2, max(xa, xb), ya + width / 2, kind)
            elif abs(xa - xb) < 1e-9:
                self.rect(xa - width / 2, min(ya, yb), xa + width / 2, max(ya, yb), kind)
            else:  # diagonal: approximate by its bounding polygon
                d = np.array([xb - xa, yb - ya]); d /= np.linalg.norm(d); n = np.array([-d[1], d[0]]) * width / 2
                P = np.array([[xa, ya] + n, [xb, yb] + n, [xb, yb] - n, [xa, ya] - n])
                self.poly(P, kind, prio=30)

    def lumped_port(self, x0, y0, x1, y1, excite, R=50.0, z0=0.0):
        n = len(self.ports) + 1
        p = self.FDTD.AddLumpedPort(n, R, [x0, y0, z0], [x1, y1, H], 'z', excite=excite, priority=50)
        self.ports.append(p)
        self.xl += [x0, x1]; self.yl += [y0, y1]
        self.rects.append(('port', x0, y0, x1, y1))
        return p

    def msl_port(self, x0, x1, w, yc, excite, feed_shift=0.0, meas_shift=None):
        n = len(self.ports) + 1
        kw = dict(excite=excite, priority=35)
        if feed_shift:
            kw['FeedShift'] = feed_shift
        if meas_shift is not None:
            kw['MeasPlaneShift'] = meas_shift
        p = self.FDTD.AddMSLPort(n, self.cu, [x0, yc - w / 2, H], [x1, yc + w / 2, 0], 'x', 'z', **kw)
        self.rects.append(('port', min(x0, x1), yc - w / 2, max(x0, x1), yc + w / 2))
        self.ports.append(p)
        return p

    def build_mesh(self, fine=0.03, maxres_xy=0.25, xextra=(), yextra=(), zfine=None):
        self.xs = smooth(list(self.xl) + list(xextra), maxres_xy)
        self.ys = smooth(list(self.yl) + list(yextra), maxres_xy)
        nz = 5
        tt = self.t
        zl = list(np.linspace(0, H, nz + 1)) + ([H + tt / 2, H + tt] if tt > 0 else [])
        zl += list(H + tt + np.geomspace(0.03, self.air, 9))
        if self.l2 != 'boundary':
            zl += list(-np.geomspace(0.04, -Z_L4, 8)) + [Z_L4]
        self.zs = np.unique(np.round(zl, 5))
        return self

    def apply_mesh(self):
        for d, l in zip('xyz', (self.xs, self.ys, self.zs)):
            self.mesh.SetLines(d, l)
        return len(self.xs) * len(self.ys) * len(self.zs)

    def add_efield_dump(self, freqs, z):
        d = self.CSX.AddDump('Ef', dump_type=10, frequency=list(freqs), file_type=1)
        x0, x1, y0, y1 = self.box
        d.AddBox([x0, y0, z], [x1, y1, z])

    def run(self, freqs):
        os.makedirs(self.path, exist_ok=True)
        ncell = self.apply_mesh()
        self.FDTD.Run(self.path, cleanup=True, numThreads=NTHREADS, verbose=1)
        return ncell


def read_fd_dump(path):
    import h5py
    with h5py.File(path, 'r') as h:
        x = np.array(h['Mesh/x']); y = np.array(h['Mesh/y']); z = np.array(h['Mesh/z'])
        fd = h['FieldData/FD']
        re = np.array(fd['f0_real']); im = np.array(fd['f0_imag'])
    return x, y, z, re + 1j * im


def plot_geometry(m, fn, title, zoom=None):
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle, Polygon
    fig, ax = plt.subplots(figsize=(10, 6))
    col = {'cu': '#c87533', 'trace': '#c87533', 'pad': '#d98d4a', 'pour': '#e8c39e', 'hole': 'white', 'port': 'red', 'void': '#7fb3ff', 'gnd': '#e8c39e'}
    for r in m.rects:
        if len(r) == 2:
            ax.add_patch(Polygon(r[1], closed=True, fc=col.get(r[0], 'gray'), ec='k', lw=0.3, alpha=0.9 if r[0] != 'hole' else 1))
    for r in m.rects:
        if len(r) == 5:
            k, a, b, c, d = r
            ax.add_patch(Rectangle((a, b), c - a, d - b, fc=col.get(k, 'gray'), ec='k', lw=0.4, alpha=0.5 if k == 'void' else 0.95, zorder=3 if k != 'port' else 6))
    for (x, y, dr) in m.vias:
        ax.add_patch(plt.Circle((x, y), dr / 2, color='k', zorder=5))
    for x in m.xs: ax.axvline(x, color='b', lw=0.2, alpha=0.45, zorder=10)
    for y in m.ys: ax.axhline(y, color='b', lw=0.2, alpha=0.45, zorder=10)
    x0, x1, y0, y1 = zoom or m.box
    ax.set_xlim(x0, x1); ax.set_ylim(y0, y1); ax.set_aspect('equal')
    ax.set_xlabel('x (mm, board coords)'); ax.set_ylabel('y (mm)')
    ax.set_title(f'{title}\nmesh {len(m.xs)}x{len(m.ys)}x{len(m.zs)} = {len(m.xs)*len(m.ys)*len(m.zs)/1e3:.0f}k cells (blue lines = FDTD mesh; red = ports; black = vias)')
    fig.tight_layout(); fig.savefig(fn, dpi=140); plt.close(fig)

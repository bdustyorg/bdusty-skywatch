"""Post-processing for the skywatch antenna study: metrics, plots, CSV/JSON exports.

Run in the sim container:
    sim-circuit/run.sh python3 /work/sim-circuit/antenna/postproc.py
"""

from __future__ import annotations

import csv
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import antsim  # noqa: E402  (numpy alias shim)
from cases import CASES  # noqa: E402

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Circle, Rectangle  # noqa: E402

RUNS = os.path.join(HERE, "runs")
PLOTS = os.path.join(HERE, "plots")
DATA = os.path.join(HERE, "data")
os.makedirs(PLOTS, exist_ok=True)
os.makedirs(DATA, exist_ok=True)
plt.rcParams.update({"figure.dpi": 110, "font.size": 9, "axes.grid": True, "grid.alpha": 0.3})


def db10(x):
    return 10 * np.log10(np.maximum(np.abs(x), 1e-30))


def have(name):
    return os.path.exists(os.path.join(RUNS, name, "result.npz"))


def load(name):
    r = dict(np.load(os.path.join(RUNS, name, "result.npz"), allow_pickle=True))
    r["cfgd"] = json.loads(str(r["cfg"]))
    return r


# ------------------------------------------------------------------ end-fed matching
def lmatch_efhw(r, f_design=915e6, QL=40.0, QC=200.0):
    """Lossy L-network (shunt C at the antenna side, series L) designed at f_design.

    The network transforms the high end-fed impedance to 50 ohm. Returns
    (gamma_in(f), power delivered to the antenna / available power(f)). QL, QC: component
    Q values **[assumed]** (0402/0603 wire-wound L ~40 at 915 MHz, C0G C ~200).
    """
    f = r["f"]
    Za = r["zin"]
    Z0 = 50.0
    # design on the lossless network: shunt B across the antenna, then series X
    Za0 = np.interp(f_design, f, Za.real) + 1j * np.interp(f_design, f, Za.imag)
    Ya = 1 / Za0
    Ga = Ya.real
    # need Re(1/(Ya + jB)) = 50 -> choose B so that the admittance has G and susceptance
    # such that the series part resonates out
    Bt = np.sqrt(Ga / Z0 - Ga ** 2)  # Re(1/(Ga + jBt)) = Z0
    B = Bt - Ya.imag                 # shunt element susceptance (capacitive if > 0)
    Zp = 1 / (Ga + 1j * Bt)
    X = -Zp.imag                     # series reactance to cancel
    w0 = 2 * np.pi * f_design
    w = 2 * np.pi * f
    if B > 0:
        Cs = B / w0
        Ysh = 1j * w * Cs + w * Cs / QC
    else:
        Ls = -1 / (B * w0)
        Ysh = 1 / (1j * w * Ls + w * Ls / QL)
    if X > 0:
        Lser = X / w0
        Zse = 1j * w * Lser + w * Lser / QL
    else:
        Cser = -1 / (X * w0)
        Zse = 1 / (1j * w * Cser) + 1 / (w * Cser * QC)
    # ABCD: series Zse then shunt Ysh then antenna Za (from the 50 ohm side)
    A = 1 + Zse * Ysh
    Bm = Zse
    Cm = Ysh
    Dm = np.ones_like(A)
    Zin = (A * Za + Bm) / (Cm * Za + Dm)
    gam = (Zin - Z0) / (Zin + Z0)
    # power into the antenna for 1 W available from a 50 ohm source
    Vs = 2 * np.sqrt(2 * Z0)  # source EMF for 1 W available
    I1 = Vs / (Z0 + Zin)
    V1 = I1 * Zin
    # V2, I2 at the antenna: [V1, I1] = ABCD [V2, I2]
    det = A * Dm - Bm * Cm
    V2 = (Dm * V1 - Bm * I1) / det
    I2 = (-Cm * V1 + A * I1) / det
    Pant = 0.5 * np.real(V2 * np.conj(I2))
    comp = dict(shunt=("C", B / w0) if B > 0 else ("L", -1 / (B * w0)),
                series=("L", X / w0) if X > 0 else ("C", -1 / (X * w0)))
    return gam, Pant, comp


def gain_arrays(r):
    """Realized gain [nf, ntheta, nphi] (linear) per far-field frequency, with matching applied
    for the end-fed whip."""
    nf = len(r["ff_f"])
    G = np.array([r[f"Gtot_{i}"] for i in range(nf)])
    if r["cfgd"]["ant"] == "efhw":
        gam, Pant, _ = lmatch_efhw(r)
        s11raw = np.abs(r["s11"]) ** 2
        for i, ff in enumerate(r["ff_f"]):
            acc_raw = 1 - np.interp(ff, r["f"], s11raw)
            G[i] *= np.interp(ff, r["f"], Pant) / acc_raw
    return G


def s11_db(r):
    if r["cfgd"]["ant"] == "efhw":
        gam, _, _ = lmatch_efhw(r)
        return r["f"], 20 * np.log10(np.abs(gam))
    return r["f"], 20 * np.log10(np.abs(r["s11"]))


def lora_metrics(name):
    r = load(name)
    G = gain_arrays(r)
    th, ph = r["theta"], r["phi"]
    ih = int(np.argmin(np.abs(th - 90)))
    hor = G[:, ih, :]                       # [freq, phi]
    hmean = hor.mean()                      # mean over azimuth and the 3 band frequencies
    hor_f = hor.mean(0)
    imin = int(np.argmin(hor_f))
    f, s = s11_db(r)
    band = (f >= 902e6) & (f <= 928e6)
    # +/- 5 deg elevation band (low-elevation robustness)
    sel = np.abs(th - 90) <= 6
    m = dict(
        name=name,
        horizon_mean_dbi=round(float(db10(hmean)), 2),
        horizon_min_dbi=round(float(db10(hor_f.min())), 2),
        horizon_min_az_deg=float(ph[imin]),
        horizon_max_dbi=round(float(db10(hor_f.max())), 2),
        el_pm6_mean_dbi=round(float(db10(G[:, sel, :].mean())), 2),
        s11_band_max_db=round(float(s[band].max()), 2),
        s11_915_db=round(float(np.interp(915e6, f, s)), 2),
        peak_dbi=round(float(db10(G.max())), 2),
        ncells_M=round(float(r["ncells"]) / 1e6, 2),
        trun_s=round(float(r["trun"])),
    )
    if "s_other" in r:
        m["whip_to_gnss_s21_915_db"] = round(float(np.interp(915e6, r["f"], 20 * np.log10(np.abs(r["s_other"])))), 2)
    if r["cfgd"]["ant"] == "efhw":
        _, _, comp = lmatch_efhw(r)
        m["efhw_match"] = {k: [v[0], float(v[1])] for k, v in comp.items()}
        m["efhw_zin_915"] = [float(np.interp(915e6, r["f"], r["zin"].real)), float(np.interp(915e6, r["f"], r["zin"].imag))]
    return m, r, G


# ------------------------------------------------------------------ geometry drawing
COL = {"pec": "#555b63", "plastic": "#c9d3dd", "air_in": "white", "ceramic": "#d8c08a", "cell": "#2e7d6b",
       "pole": "#8c939a", "patch": "#b08d2c"}


def model_for(name, cfg=None):
    cfg = cfg or antsim.deep_update(antsim.DEFAULT, CASES[name])
    m = antsim.Model(cfg)
    m.build(os.path.join("/tmp", "geom_" + name))
    return m


def draw_view(ax, m, view, lim=None, mesh=False, label=True):
    """view: 'xz' (front, from -y), 'yz' (side, from +x), 'xy' (top)."""
    i, j = {"xz": (0, 2), "yz": (1, 2), "xy": (0, 1)}[view]
    for kind, name, a, b, ex in m.prims:
        if kind == "box":
            if name == "air_in":
                continue
            x0, x1 = sorted([a[i], b[i]])
            y0, y1 = sorted([a[j], b[j]])
            w, h = max(x1 - x0, 0.8), max(y1 - y0, 0.8)
            fc = COL.get(name, "#777")
            if name == "plastic":
                ax.add_patch(Rectangle((x0, y0), w, h, fc=fc, ec="#7d8a96", lw=0.8, alpha=0.45, zorder=1))
            else:
                ax.add_patch(Rectangle((x0, y0), w, h, fc=fc, ec="k", lw=0.4, zorder=3))
        elif kind == "wire":
            p = np.array(a)
            ax.plot(p[:, i], p[:, j], color="#b5651d", lw=0.9, zorder=4)
        elif kind in ("cylx", "cylz"):
            r = ex
            c0, c1 = np.array(a), np.array(b)
            axis = 0 if kind == "cylx" else 2
            if axis in (i, j):
                lo = np.minimum(c0, c1) - r
                hi = np.maximum(c0, c1) + r
                lo[axis], hi[axis] = min(c0[axis], c1[axis]), max(c0[axis], c1[axis])
                ax.add_patch(Rectangle((lo[i], lo[j]), hi[i] - lo[i], hi[j] - lo[j], fc=COL[name], ec="k", lw=0.4, zorder=2, alpha=0.9))
            else:
                ax.add_patch(Circle((c0[i], c0[j]), r, fc=COL[name], ec="k", lw=0.4, zorder=2, alpha=0.9))
        elif kind == "poly":
            xs, ys = a
            if view == "xy":
                ax.fill(xs, ys, fc=COL["patch"], ec="k", lw=0.4, zorder=5)
            else:
                k = 0 if view == "xz" else 1
                v = xs if k == 0 else ys
                ax.plot([min(v), max(v)], [b, b], color=COL["patch"], lw=2.5, zorder=5)
    for (nr, a, b, d, exc) in m.ports:
        ax.plot([(a[i] + b[i]) / 2], [(a[j] + b[j]) / 2], marker="*", ms=9 if exc else 6,
                color="red" if exc else "orange", zorder=8)
    if mesh:
        L = m.mesh_lines
        names = "xyz"
        for v in L[names[i]]:
            ax.axvline(v, color="#3060c0", lw=0.25, alpha=0.6, zorder=0)
        for v in L[names[j]]:
            ax.axhline(v, color="#3060c0", lw=0.25, alpha=0.6, zorder=0)
    ax.set_aspect("equal")
    if lim:
        ax.set_xlim(lim[0]); ax.set_ylim(lim[1])
    ax.set_xlabel(f"{'xyz'[i]} (mm)"); ax.set_ylabel(f"{'xyz'[j]} (mm)")


def plot_geometry():
    m = model_for("L_base")
    fig, axs = plt.subplots(1, 3, figsize=(14, 6.2))
    draw_view(axs[0], m, "xz", lim=((-140, 140), (-30, 360)))
    axs[0].set_title("Front view (from south, -y): case, panel, cells, PCB, whip, patch")
    draw_view(axs[1], m, "yz", lim=((-30, 140), (-30, 360)))
    axs[1].set_title("Side view (from east, +x): panel at y<0, pole behind")
    draw_view(axs[2], m, "xy", lim=((-130, 130), (-20, 135)))
    axs[2].set_title("Top view: whip x=+70, patch x=-10, pole y=100")
    from matplotlib.lines import Line2D
    h = [Rectangle((0, 0), 1, 1, fc=COL["plastic"], alpha=0.5, label="plastic housing (eps 2.9) [assumed]"),
         Rectangle((0, 0), 1, 1, fc=COL["pec"], label="metal (PEC): panel, PCB ground, SMA, whip"),
         Rectangle((0, 0), 1, 1, fc=COL["cell"], label="LTO 18650 cans"),
         Rectangle((0, 0), 1, 1, fc=COL["pole"], label="48 mm steel pole"),
         Rectangle((0, 0), 1, 1, fc=COL["ceramic"], label="GNSS ceramic (eps 20) [assumed]"),
         Line2D([], [], color="#b5651d", label="pigtails / wires (thin wire)"),
         Line2D([], [], marker="*", color="red", ls="", label="excited port"),
         Line2D([], [], marker="*", color="orange", ls="", label="50-ohm terminated port")]
    fig.legend(handles=h, loc="lower center", ncol=4, fontsize=8)
    fig.suptitle("Simulated geometry, baseline (L_base): 1/2-wave sleeve whip on top at x=+70, pole per CAD")
    fig.tight_layout(rect=(0, 0.08, 1, 0.96))
    fig.savefig(os.path.join(PLOTS, "geometry_views.png"))
    plt.close(fig)

    fig, axs = plt.subplots(1, 2, figsize=(13, 7))
    draw_view(axs[0], m, "yz", lim=((-120, 240), (-110, 470)), mesh=True)
    axs[0].set_title(f"FDTD mesh, side view (y-z). {len(m.mesh_lines['y'])} x {len(m.mesh_lines['z'])} lines;"
                     f"\n{m.ncells/1e6:.2f} M cells total, fine 1 mm at feeds, max {327.6/30:.1f} mm (lambda/30)", fontsize=8)
    draw_view(axs[1], m, "xy", lim=((-30, 90), (0, 60)), mesh=True)
    axs[1].set_title("Mesh detail, top view: 1 mm at the whip (x=+70) and GNSS patch (x=-10)", fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(PLOTS, "geometry_mesh.png"))
    plt.close(fig)

    if have("g_full"):
        mg = model_for("g_full")
        fig, axs = plt.subplots(1, 2, figsize=(12, 5))
        draw_view(axs[0], mg, "xz", lim=((-45, 25), (140, 170)), mesh=True)
        axs[0].set_title("GNSS patch under the 3 mm lid (front view, mesh)")
        draw_view(axs[1], mg, "xy", lim=((-30, 10), (8, 48)), mesh=True)
        axs[1].set_title("Patch element: truncated corners, probe feed (top view)")
        fig.tight_layout()
        fig.savefig(os.path.join(PLOTS, "geometry_gnss_patch.png"))
        plt.close(fig)


# ------------------------------------------------------------------ LoRa plots
def polar_cuts(items, fname, title):
    """items: list of (label, G[nf,th,ph], theta, phi, style). Elevation cut in the y-z plane
    (phi=90/270, through the pole) and horizon azimuth cut, on polar axes."""
    fig = plt.figure(figsize=(12, 5.8))
    a1 = fig.add_subplot(1, 2, 1, projection="polar")
    a2 = fig.add_subplot(1, 2, 2, projection="polar")
    rmin, rmax = -20, 6
    rows = []
    for lab, G, th, ph, st in items:
        g = G[1]  # 915 MHz
        i90 = int(np.argmin(np.abs(ph - 90))); i270 = int(np.argmin(np.abs(ph - 270)))
        # elevation cut: angle measured from +z; north (+y, phi=90) on the right
        ang = np.concatenate([np.deg2rad(th), np.deg2rad(360 - th[::-1])])
        val = np.concatenate([db10(g[:, i90]), db10(g[::-1, i270])])
        a1.plot(ang, np.clip(val, rmin, None), st, label=lab)
        ih = int(np.argmin(np.abs(th - 90)))
        hv = db10(g[ih, :])
        a2.plot(np.deg2rad(np.r_[ph, ph[0]]), np.clip(np.r_[hv, hv[0]], rmin, None), st, label=lab)
        for k, t in enumerate(th):
            rows.append(dict(case=lab, cut="elevation_yz", angle_deg=float(t), side="north(+y)", gain_dbi=float(db10(g[k, i90]))))
            rows.append(dict(case=lab, cut="elevation_yz", angle_deg=float(t), side="south(-y)", gain_dbi=float(db10(g[k, i270]))))
        for k, p in enumerate(ph):
            rows.append(dict(case=lab, cut="horizon_az", angle_deg=float(p), side="", gain_dbi=float(hv[k])))
    for a in (a1, a2):
        a.set_rlim(rmin, rmax)
        a.set_rticks([-20, -10, -5, 0, 3, 6])
        a.set_rlabel_position(200)
    a1.set_theta_zero_location("N"); a1.set_theta_direction(-1)
    a1.set_title("Elevation cut, y-z plane (zenith up, north/pole right, south/panel left)\nrealized gain dBi, 915 MHz", fontsize=9)
    a2.set_theta_zero_location("E"); a2.set_theta_direction(1)
    a2.set_title("Horizon (theta=90 deg) azimuth cut, realized gain dBi, 915 MHz\n0 deg = east, 90 deg = north (pole), 270 deg = south (panel)", fontsize=9)
    a2.legend(loc="lower left", bbox_to_anchor=(-0.25, -0.18), fontsize=8)
    fig.suptitle(title)
    fig.tight_layout()
    fig.savefig(os.path.join(PLOTS, fname))
    plt.close(fig)
    return rows


def write_csv(fname, rows):
    if not rows:
        return
    with open(os.path.join(DATA, fname), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def plot_s11(names, labels, fname, title):
    fig, ax = plt.subplots(figsize=(7.5, 4.5))
    rows = []
    for n, lab in zip(names, labels):
        if not have(n):
            continue
        r = load(n)
        f, s = s11_db(r)
        ax.plot(f / 1e6, s, label=lab)
        rows += [dict(case=n, f_MHz=round(float(a) / 1e6, 2), s11_db=round(float(b), 3)) for a, b in zip(f, s)]
    ax.axvspan(902, 928, color="g", alpha=0.1, label="US915 band 902-928 MHz")
    ax.axhline(-10, color="k", lw=0.6, ls=":")
    ax.set_xlabel("frequency (MHz)"); ax.set_ylabel("|S11| (dB, 50 ohm)")
    ax.set_ylim(-35, 0); ax.legend(fontsize=7); ax.set_title(title)
    fig.tight_layout(); fig.savefig(os.path.join(PLOTS, fname)); plt.close(fig)
    write_csv(fname.replace(".png", ".csv"), rows)


def plot_efield(name="L_base", key="Ef_plane", vmin=-50):
    """|E| at 915 MHz on a dumped plane. Ef_plane = y-plane (x-z view), Ef_plane2 = z-plane (x-y view)."""
    import h5py
    p = os.path.join(RUNS, name, key + ".h5")
    if not os.path.exists(p):
        return None
    h = h5py.File(p, "r")
    x = np.array(h["Mesh/x"]); y = np.array(h["Mesh/y"]); z = np.array(h["Mesh/z"])
    E = np.array(h["FieldData/FD/f0_real"]) + 1j * np.array(h["FieldData/FD/f0_imag"])
    # openEMS hdf5 layout (component, z, y, x); checked: y-plane dump has shape (3, nz, 1, nx)
    Em = np.sqrt((np.abs(E) ** 2).sum(0))
    if x.max() < 5:  # metres -> mm
        x, y, z = x * 1e3, y * 1e3, z * 1e3
    if len(y) == 1:
        A, B, img, view, lab = x, z, Em[:, 0, :], "xz", ("x", "z", f"y = {y[0]:.0f} mm (through whip and case)")
    else:
        A, B, img, view, lab = x, y, Em[0, :, :], "xy", ("x", "y", f"z = {z[0]:.0f} mm (horizontal, through whip, above case)")
    # normalise away from the feed singularity: 99.5th percentile = 0 dB
    ref = np.percentile(img, 99.5)
    Edb = 20 * np.log10(np.maximum(img, 1e-30) / ref)
    m = model_for(name)
    fig, ax = plt.subplots(figsize=(7.5, 8 if view == "xz" else 6.5))
    pc = ax.pcolormesh(A, B, Edb, vmin=vmin, vmax=0, cmap="inferno", shading="auto")
    fig.colorbar(pc, ax=ax, label="|E| (dB rel. 99.5th percentile in plane)")
    ia, ib = "xyz".index(lab[0]), "xyz".index(lab[1])
    for kind, nm, a, b, ex in m.prims:
        if kind == "box" and nm in ("pec", "plastic"):
            x0, x1 = sorted([a[ia], b[ia]]); z0, z1 = sorted([a[ib], b[ib]])
            ax.add_patch(Rectangle((x0, z0), max(x1 - x0, 0.5), max(z1 - z0, 0.5), fill=False,
                                   ec="cyan" if nm == "pec" else "#88aacc", lw=0.5))
        if kind == "cylz" and view == "xy" and b[2] >= z[0]:
            ax.add_patch(Circle((a[0], a[1]), ex, fill=False, ec="cyan", lw=1.0))
        if kind == "cylz" and view == "xz":
            ax.add_patch(Rectangle((a[0] - ex, a[2]), 2 * ex, b[2] - a[2], fill=False, ec="cyan", lw=0.5, ls="--"))
    ax.set_aspect("equal"); ax.set_xlim(A.min(), A.max()); ax.set_ylim(B.min(), B.max())
    ax.set_xlabel(f"{lab[0]} (mm)"); ax.set_ylabel(f"{lab[1]} (mm)")
    ax.set_title(f"{name}: |E| at 915 MHz on the plane {lab[2]}\n"
                 "cyan = metal outlines (dashed: pole, out of plane), blue = plastic housing", fontsize=9)
    fig.tight_layout()
    fn = f"efield_915_{name}_{view}.png"
    fig.savefig(os.path.join(PLOTS, fn)); plt.close(fig)
    np.savez_compressed(os.path.join(DATA, f"efield_915_{name}_{view}.npz"), a_mm=A, b_mm=B, E_db=Edb, axes=np.array(lab[:2]))
    return "plots/" + fn


def export_3d(name, G, th, ph, fname, quantity="realized gain total (dBi)"):
    g = db10(G)
    js = dict(case=name, quantity=quantity, theta_deg=th.tolist(), phi_deg=ph.tolist(),
              note="gain[i][j] at theta_deg[i], phi_deg[j]; theta from +z (zenith); phi from +x (east), 90 = north",
              gain_dbi=np.round(np.maximum(g, -40), 2).tolist())
    with open(os.path.join(DATA, fname), "w") as fh:
        json.dump(js, fh)


# ------------------------------------------------------------------ GNSS
def gnss_metrics(name):
    r = load(name)
    s = antsim.summarize(r)
    s["name"] = name
    return s, r


def plot_gnss_shift(steps, fname="gnss_resonance_shift.png"):
    fig, axs = plt.subplots(1, 3, figsize=(15, 4.6))
    rows = []
    for n, lab in steps:
        if not have(n):
            continue
        r = load(n)
        f = r["f"] / 1e6
        s = 20 * np.log10(np.abs(r["s11"]))
        axs[0].plot(f, s, label=lab)
        fz = r["zen_f"] / 1e6
        R, L = r["zen_R"], r["zen_L"]
        ar = 20 * np.log10((np.sqrt(R) + np.sqrt(L)) / np.abs(np.sqrt(R) - np.sqrt(L)))
        axs[1].plot(fz, np.minimum(ar, 20), label=lab)
        axs[2].plot(fz, db10(R), label=lab)
        for a, b in zip(fz, range(len(fz))):
            rows.append(dict(case=n, f_MHz=round(float(a), 2), zenith_rhcp_dbic=round(float(db10(R[b])), 3),
                             zenith_lhcp_dbic=round(float(db10(L[b])), 3), zenith_ar_db=round(float(ar[b]), 3),
                             s11_db=round(float(np.interp(a, f, s)), 3)))
    for a in axs:
        a.axvline(1575.42, color="k", lw=0.7, ls="--")
        a.set_xlabel("frequency (MHz)")
        a.set_xlim(1540, 1620)
    axs[0].set_ylabel("|S11| (dB, 50 ohm)"); axs[0].set_title("Patch return loss")
    axs[1].set_ylabel("axial ratio at zenith (dB)"); axs[1].set_title("Zenith axial ratio (CP centre = AR minimum)")
    axs[1].axhline(3, color="g", lw=0.6, ls=":")
    axs[2].set_ylabel("zenith RHCP realized gain (dBic)"); axs[2].set_title("Zenith RHCP realized gain")
    axs[2].set_ylim(-15, 8)
    axs[0].legend(fontsize=7)
    fig.suptitle("GNSS patch detuning, one effect at a time (dashed = GPS L1 1575.42 MHz)")
    fig.tight_layout(); fig.savefig(os.path.join(PLOTS, fname)); plt.close(fig)
    write_csv(fname.replace(".png", ".csv"), rows)


def plot_gnss_patterns(items, fname="gnss_patterns.png"):
    fig = plt.figure(figsize=(12, 5.6))
    a1 = fig.add_subplot(1, 2, 1, projection="polar")
    a2 = fig.add_subplot(1, 2, 2, projection="polar")
    rows = []
    for n, lab, st in items:
        if not have(n):
            continue
        r = load(n)
        th, ph = r["theta"], r["phi"]
        gR = r["GR_0"]
        for a, (p1, p2, cut) in ((a1, (90, 270, "y-z (N-S)")), (a2, (0, 180, "x-z (E-W)"))):
            i1 = int(np.argmin(np.abs(ph - p1))); i2 = int(np.argmin(np.abs(ph - p2)))
            ang = np.concatenate([np.deg2rad(th), np.deg2rad(360 - th[::-1])])
            val = np.concatenate([db10(gR[:, i1]), db10(gR[::-1, i2])])
            a.plot(ang, np.clip(val, -25, None), st, label=lab)
            for k, t in enumerate(th):
                rows.append(dict(case=n, cut=cut, theta_deg=float(t), side=f"phi={p1}", rhcp_dbic=float(db10(gR[k, i1]))))
                rows.append(dict(case=n, cut=cut, theta_deg=float(t), side=f"phi={p2}", rhcp_dbic=float(db10(gR[k, i2]))))
    for a, t in ((a1, "N-S cut (y-z): north/pole right, south/panel left"), (a2, "E-W cut (x-z): east/whip right, west left")):
        a.set_theta_zero_location("N"); a.set_theta_direction(-1)
        a.set_rlim(-25, 8); a.set_rticks([-20, -10, -3, 0, 3, 6])
        a.set_title(t + "\nRHCP realized gain (dBic) at 1575.42 MHz", fontsize=9)
    a2.legend(loc="lower left", bbox_to_anchor=(-0.3, -0.18), fontsize=8)
    fig.suptitle("GNSS patch elevation patterns")
    fig.tight_layout(); fig.savefig(os.path.join(PLOTS, fname)); plt.close(fig)
    write_csv(fname.replace(".png", ".csv"), rows)


# ------------------------------------------------------------------ main
def main():
    out = {}
    lora_names = [n for n in CASES if n.startswith(("L_", "Lc_", "d_"))]
    LM = {}
    for n in lora_names:
        if have(n):
            try:
                m, r, G = lora_metrics(n)
                LM[n] = (m, r, G)
            except Exception as e:  # noqa
                print("lora metric fail", n, e)
    out["lora"] = {n: v[0] for n, v in LM.items()}
    GM = {}
    for n in CASES:
        if n.startswith("g_") and have(n):
            GM[n] = gnss_metrics(n)[0]
    out["gnss"] = GM
    with open(os.path.join(DATA, "all_metrics.json"), "w") as fh:
        json.dump(out, fh, indent=1)
    write_csv("lora_metrics.csv", [{k: v for k, v in m.items() if not isinstance(v, (dict, list))} for m in out["lora"].values()])
    write_csv("gnss_metrics.csv", list(GM.values()))
    try:
        plot_geometry()
    except Exception as e:  # noqa
        import traceback; traceback.print_exc()
    if "L_base" in LM:
        it = [("baseline: sleeve top x=+70, pole CAD", LM["L_base"][2], LM["L_base"][1]["theta"], LM["L_base"][1]["phi"], "k-")]
        for n, lab, st in (("L_nopole", "same, no pole", "c--"), ("L_quarter", "1/4-wave, case as ground", "r-"),
                           ("L_side", "sleeve side-mounted (east wall)", "m-."), ("L_x95", "sleeve top x=+95 (corner)", "b-"),
                           (os.environ.get("BEST", "L_x95_poletop160"), "proposed", "g-")):
            if n in LM:
                it.append((f"{lab} [{n}]", LM[n][2], LM[n][1]["theta"], LM[n][1]["phi"], st))
        rows = polar_cuts(it, "lora_patterns.png", "915 MHz whip on the node: before / after (realized gain, dBi)")
        write_csv("lora_patterns.csv", rows)
        th, ph = LM["L_base"][1]["theta"], LM["L_base"][1]["phi"]
        export_3d("L_base", LM["L_base"][2][1], th, ph, "pattern3d_lora_L_base.json")
        best = os.environ.get("BEST", "L_x95_poletop160")
        if best in LM:
            export_3d(best, LM[best][2][1], th, ph, f"pattern3d_lora_{best}.json")
        for n in ("L_base", "L_quarter", "L_x95_poletop160"):
            plot_efield(n, "Ef_plane")
        for n in ("L_base_e3", "L_nopole", "L_x95_poletop160"):
            plot_efield(n, "Ef_plane2", vmin=-50)
    plot_s11(["L_base", "L_quarter", "L_efhw", "L_side", "L_x95", "L_nopole", "tune_sleeve_72"],
             ["sleeve top x=+70 (baseline)", "1/4-wave top (case as ground)", "end-fed 1/2-wave + L-match [assumed Q]",
              "sleeve side mount", "sleeve top x=+95", "sleeve, no pole", "sleeve alone, free space (tuning ref.)"],
             "lora_s11.png", "915 MHz whip return loss on the node")
    # pole sweep
    rows = []
    for n, d in (("L_base", 100), ("L_pole150", 150), ("L_pole200", 200), ("L_pole300", 300), ("L_nopole", np.inf)):
        if n in LM:
            m = LM[n][0]
            rows.append(dict(case=n, pole_axis_y_mm=d, whip_pole_dist_mm=float(np.hypot(70, d - 28)) if np.isfinite(d) else "inf",
                             horizon_mean_dbi=m["horizon_mean_dbi"], horizon_min_dbi=m["horizon_min_dbi"], horizon_max_dbi=m["horizon_max_dbi"]))
    write_csv("lora_pole_sweep.csv", rows)
    if rows:
        fig, ax = plt.subplots(figsize=(6.5, 4.2))
        fin = [r for r in rows if r["whip_pole_dist_mm"] != "inf"]
        d = [r["whip_pole_dist_mm"] for r in fin]
        for k, st, lab in (("horizon_mean_dbi", "ko-", "azimuth mean"), ("horizon_min_dbi", "rv-", "azimuth min (worst hub direction)"),
                           ("horizon_max_dbi", "b^-", "azimuth max")):
            ax.plot(d, [r[k] for r in fin], st, label=lab)
            nop = [r for r in rows if r["whip_pole_dist_mm"] == "inf"]
            if nop:
                ax.axhline(nop[0][k], color=st[0], ls=":", lw=0.8)
        ax.set_xlabel("whip axis to pole axis distance (mm); lambda = 328 mm")
        ax.set_ylabel("horizon realized gain (dBi), 902-928 MHz avg")
        ax.set_title("Steel pole distance (dotted = no pole)")
        ax.legend(fontsize=8); fig.tight_layout(); fig.savefig(os.path.join(PLOTS, "lora_pole_distance.png")); plt.close(fig)
    # convergence
    conv = []
    for n, lab in (("L_base_e3", "pole CAD, lambda/30, stop -30 dB"), ("L_base", "pole CAD, lambda/30, stop -40 dB"),
                   ("L_conv_fine", "pole CAD, lambda/45 + lambda/2 air"),
                   ("L_polefinite", "finite pole, lambda/30"), ("Lc_polefinite_fine", "finite pole, lambda/45"),
                   ("L_nopole", "no pole, lambda/30"), ("Lc_nopole_fine", "no pole, lambda/45"),
                   ("L_poletop160", "pole flush, lambda/30"), ("L_poletop160_fine", "pole flush, lambda/45"),
                   ("L_efhw", "end-fed, lambda/30"), ("L_efhw_fine", "end-fed, lambda/45")):
        if n in LM:
            m = LM[n][0]
            conv.append(dict(case=n, label=lab, ncells_M=m["ncells_M"], horizon_mean_dbi=m["horizon_mean_dbi"],
                             horizon_min_dbi=m["horizon_min_dbi"], s11_915_db=m["s11_915_db"],
                             s21_915_db=m.get("whip_to_gnss_s21_915_db")))
    gconv = []
    for n, lab in (("g_ref", "GNSS ref 0.5 mm"), ("g_ref_fine", "GNSS ref 0.4 mm")):
        if n in GM:
            gconv.append(dict(case=n, label=lab, ncells_M=GM[n]["ncells_M"], f_ar_min_MHz=GM[n]["f_ar_min_MHz"],
                              f_s11_min_MHz=GM[n]["f_s11_min_MHz"], zen_rhcp_1575_dbic=GM[n]["zen_rhcp_1575_dbic"]))
    write_csv("convergence_lora.csv", conv)
    write_csv("convergence_gnss.csv", gconv)
    if conv:
        fig, axs = plt.subplots(1, 2 if gconv else 1, figsize=(12 if gconv else 6.5, 4.4), squeeze=False)
        ax = axs[0, 0]
        x = np.arange(len(conv))
        ax.plot(x, [c["horizon_mean_dbi"] for c in conv], "ko-", label="horizon mean (dBi)")
        ax.plot(x, [c["horizon_min_dbi"] for c in conv], "rv-", label="horizon min (dBi)")
        ax2 = ax.twinx(); ax2.grid(False)
        ax2.plot(x, [c["s11_915_db"] for c in conv], "bs--", label="S11 at 915 (dB, right)")
        ax2.set_ylabel("S11 at 915 MHz (dB)")
        ax.set_xticks(x); ax.set_xticklabels([f"{c['label']}\n{c['ncells_M']} M cells" for c in conv], rotation=20, ha="right", fontsize=7)
        ax.set_ylabel("horizon realized gain (dBi)")
        ax.set_title("LoRa mesh / truncation / pole-model convergence")
        h1, l1 = ax.get_legend_handles_labels(); h2, l2 = ax2.get_legend_handles_labels()
        ax.legend(h1 + h2, l1 + l2, fontsize=7)
        if gconv:
            ax = axs[0, 1]
            x = np.arange(len(gconv))
            ax.plot(x, [c["f_ar_min_MHz"] for c in gconv], "ko-", label="AR-minimum frequency")
            ax.plot(x, [c["f_s11_min_MHz"] for c in gconv], "bs-", label="S11-minimum frequency")
            ax.set_xticks(x); ax.set_xticklabels([f"{c['label']}\n{c['ncells_M']} M cells" for c in gconv], fontsize=8)
            ax.set_ylabel("frequency (MHz)"); ax.set_title("GNSS patch mesh convergence"); ax.legend(fontsize=8)
        fig.tight_layout(); fig.savefig(os.path.join(PLOTS, "convergence.png")); plt.close(fig)
    # GNSS
    steps = [(n, lab) for n, lab in (
        ("g_ref", "1 reference: 70x70 ground, no cover"),
        ("g_gnd25", "2 + CAD 25x25 ground"),
        ("g_gnd25_wall0", "3 + 3 mm lid in contact"),
        ("g_gnd25_wall1", "4 + 1 mm gap"),
        ("g_gnd25_wall2", "4 + 2 mm gap"),
        ("g_full", "5 full case + whip + pole (CAD)"),
    )]
    plot_gnss_shift(steps)
    plot_gnss_shift([(n, lab) for n, lab in (
        ("g_ref", "reference: 70x70 ground, no cover"),
        ("g_full", "full case, as CAD (25 mm gnd, standard patch)"),
        ("g_gnd25_wall0_pt", "lid model: 25 mm gnd, pre-tuned patch"),
        ("g_gnd50_wall0", "lid model: 50 mm plate, standard patch"),
        ("g_gnd50_wall0_pt", "lid model: 50 mm plate, overshot pre-tune (L 19.29)"),
        ("g_full_best", "full case, proposed: 50 mm plate + pre-tuned (L 19.45)"),
    )], fname="gnss_mitigations.png")
    plot_gnss_patterns([("g_ref", "reference (70x70, free)", "k--"), ("g_full", "in case, as CAD", "r-"),
                        ("g_full_best", "in case, proposed", "g-")])
    for n in ("g_full", "g_full_best"):
        if have(n):
            r = load(n)
            export_3d(n, r["GR_0"], r["theta"], r["phi"], f"pattern3d_gnss_{n}.json", quantity="RHCP realized gain (dBic)")
    write_results(out)
    print(json.dumps(out, indent=1)[:6000])


def write_results(out):
    """results.json for the web simulator / report. Proposed case chosen via env BEST / GBEST."""
    L = out["lora"]; G = out["gnss"]
    best = os.environ.get("BEST", "L_x95_poletop160")
    gbest = os.environ.get("GBEST", "g_full_best")
    res = {"_notes": [
        "LoRa gains are realized gains (mismatch included) at theta = 90 deg (horizon), mean over azimuth and 902/915/928 MHz, free space (ground reflection is in the link model's extra loss).",
        "sim/engine.js uses 2*antDbi for node AND hub. Use node_gain_dbi for the node only; antDbi_equiv_if_hub_2dbi = (node + 2)/2 keeps the hub at the 2 dBi DESIGN.md assumes.",
        "Metals are PEC; real whip/coax/rubber-duck losses (~0.5-1 dB [assumed]) are not in these numbers.",
    ]}
    def lora_block(n):
        m = L.get(n)
        if not m:
            return None
        return {"case": n, "node_gain_dbi": m["horizon_mean_dbi"], "horizon_min_dbi": m["horizon_min_dbi"],
                "horizon_min_az_deg_from_east": m["horizon_min_az_deg"], "horizon_max_dbi": m["horizon_max_dbi"],
                "delta_vs_2dbi_assumption_db": round(m["horizon_mean_dbi"] - 2.0, 2),
                "antDbi_equiv_if_hub_2dbi": round((m["horizon_mean_dbi"] + 2.0) / 2, 2)}
    res["lora_horizon_gain_dbi"] = {"current": lora_block("L_base"), "proposed": lora_block(best),
                                     "current_fine_mesh": lora_block("L_conv_fine"),
                                     "proposed_fine_mesh": lora_block(os.environ.get("BEST_FINE", "L_poletop160_fine")),
                                     "mesh_note": "lambda/45 + lambda/2 air box reads +0.6..0.9 dB above lambda/30 on the mean; pole-shadow minimum agrees within 0.3 dB. Use the fine-mesh mean as the best estimate."}
    if "L_base" in L:
        res["lora_s11_db"] = {"current_band_max": L["L_base"]["s11_band_max_db"], "current_915": L["L_base"]["s11_915_db"]}
        if best in L:
            res["lora_s11_db"].update(proposed_band_max=L[best]["s11_band_max_db"], proposed_915=L[best]["s11_915_db"])
        res["whip_to_gnss_isolation_db"] = -L["L_base"].get("whip_to_gnss_s21_915_db", float("nan"))
        iso = res["whip_to_gnss_isolation_db"]
        res["gnss_lna_input_at_lora_tx_dbm"] = {"tx_22dbm": round(22 - iso, 1), "tx_20dbm": round(20 - iso, 1)}
    if "g_ref" in G and "g_full" in G:
        K = "f_rhcp_peak_MHz"  # resonance = frequency of peak zenith RHCP gain (AR minimum is ill-defined once AR > 9 dB)
        fr = G["g_ref"][K]
        res["gnss_resonance_shift_mhz"] = {"metric": "zenith RHCP peak frequency", "ref_MHz": fr, "in_case_MHz": G["g_full"][K],
                                           "shift_MHz": round(G["g_full"][K] - fr, 1)}
        for n in ("g_gnd25", "g_gnd25_wall0", "g_gnd25_wall2", "g_gnd50_wall0", "g_gnd50_wall0_pt", "g_gnd25_wall0_pt"):
            if n in G:
                res["gnss_resonance_shift_mhz"][f"shift_{n}_MHz"] = round(G[n][K] - fr, 1)
        res["gnss_zenith_gain_dbic"] = {"reference": G["g_ref"]["zen_rhcp_1575_dbic"], "current": G["g_full"]["zen_rhcp_1575_dbic"]}
        res["gnss_axial_ratio_zenith_1575_db"] = {"reference": G["g_ref"]["ar_1575_db"], "current": G["g_full"]["ar_1575_db"]}
        if gbest in G:
            res["gnss_zenith_gain_dbic"]["proposed"] = G[gbest]["zen_rhcp_1575_dbic"]
            res["gnss_axial_ratio_zenith_1575_db"]["proposed"] = G[gbest]["ar_1575_db"]
            res["gnss_resonance_shift_mhz"]["proposed_in_case_MHz"] = G[gbest]["f_rhcp_peak_MHz"]
            res["gnss_resonance_shift_mhz"]["proposed_ar_min_MHz"] = G[gbest]["f_ar_min_MHz"]
    with open(os.path.join(HERE, "results.json"), "w") as fh:
        json.dump(res, fh, indent=1)


if __name__ == "__main__":
    main()

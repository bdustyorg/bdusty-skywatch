"""Sim 1d: channel-to-channel phase / group-delay matching, Monte Carlo.

Analytic nodal model of the chain (validated against the ngspice/TLV9002 AC run at 200 Hz),
TLV9002 as a 1 MHz single-pole op-amp. Tolerances: resistors 1 %, capacitors 10 % (C102/C103 20 %: BOM part C15525 is 10 uF X5R +/-20 %), uniform
distribution over the tolerance band (conservative vs. Gaussian tol/3) [assumed distribution].
Mic low-frequency roll-off: datasheet Table 4 mask at 20 Hz is -1.5..-4.5 dB -> first-order corner
12.1..26.6 Hz; modelled uniform over that range [assumed: datasheet gives a mask, not a distribution].
"""
import numpy as np, json
from common import *

N = 20000
rng = np.random.default_rng(1)
GBW = 1e6
NOM = dict(R101=2.2e3, R102=2.2e3, R103=22e3, R104=22e3, C102=10e-6, C103=10e-6,
           R105=10e3, R106=100e3, C105=820e-12, R10=1e3, C10=47e-9, ZM=125.0, LFRO=20.0)


def H(f, p):
    s = 2j * np.pi * np.asarray(f)[..., None] if np.ndim(p["R101"]) else 2j * np.pi * np.asarray(f)
    A = GBW * 2 * np.pi / s
    hm = s / (s + 2 * np.pi * p["LFRO"])
    vp, vn = SENS / 2 * hm, -SENS / 2 * hm
    Zp = p["ZM"] + 1 / (s * p["C102"]) + p["R101"]
    Zn = p["ZM"] + 1 / (s * p["C103"]) + p["R102"]
    vplus = vp * p["R103"] / (Zp + p["R103"])
    ng1 = 1 + p["R104"] / Zn
    oa = (vplus * ng1 - vn * p["R104"] / Zn) / (1 + ng1 / A)
    Zf = p["R106"] / (1 + s * p["R106"] * p["C105"])
    ng2 = 1 + Zf / p["R105"]
    amp = (-oa * Zf / p["R105"]) / (1 + ng2 / A)
    return amp / (1 + s * p["R10"] * p["C10"])


def draw(include_mic, ctol=0.10, caps_c0g=()):
    p = {}
    for k, v in NOM.items():
        if k == "ZM":
            p[k] = np.full(N, v)
        elif k == "LFRO":
            p[k] = rng.uniform(12.1, 26.6, N) if include_mic else np.full(N, v)
        elif k.startswith("R"):
            p[k] = v * (1 + rng.uniform(-0.01, 0.01, N))
        else:
            t = 0.05 if k in caps_c0g else (0.20 if k in ("C102", "C103") else ctol)
            p[k] = v * (1 + rng.uniform(-t, t, N))
    return p


def stats(label, include_mic, **kw):
    fs = np.array([100.0, 200.0, 500.0])
    p1, p2 = draw(include_mic, **kw), draw(include_mic, **kw)
    h1, h2 = H(fs, p1), H(fs, p2)          # shape (3, N)
    dphi = np.degrees(np.angle(h1 / h2))
    dgain = 20 * np.log10(np.abs(h1 / h2))
    # group delay difference at 200 Hz by finite difference
    df = 0.5
    def gd(p):
        a = np.unwrap(np.angle(np.stack([H(np.array([200 - df]), p)[0], H(np.array([200 + df]), p)[0]])), axis=0)
        return -(a[1] - a[0]) / (2 * np.pi * 2 * df)
    dgd = (gd(p1) - gd(p2)) * 1e6
    r = dict(label=label,
             phase_sigma_deg={str(int(f)): float(np.std(dphi[i])) for i, f in enumerate(fs)},
             phase_p95_abs_deg={str(int(f)): float(np.percentile(np.abs(dphi[i]), 95)) for i, f in enumerate(fs)},
             gain_sigma_db={str(int(f)): float(np.std(dgain[i])) for i, f in enumerate(fs)},
             group_delay_diff_sigma_us_200=float(np.std(dgd)),
             time_equiv_sigma_us_200=float(np.std(dphi[1]) / 360 / 200 * 1e6))
    return r, dphi[1], dgd


if __name__ == "__main__":
    plt = plot_style()
    # nominal absolute phase / group delay
    fgrid = np.logspace(0, 4, 400)
    hn = H(fgrid, NOM)
    nom = dict(phase_200=float(np.degrees(np.angle(H(np.array([200.]), NOM)[0]))),
               gd_200_us=float(-np.gradient(np.unwrap(np.angle(hn)), 2 * np.pi * fgrid)[np.argmin(abs(fgrid - 200))] * 1e6))
    runs = {}
    samples = {}
    for label, inc, kw in [("circuit only (1% R, 10% C)", False, {}),
                           ("circuit + mic LF roll-off spread", True, {}),
                           ("circuit only, C105 C0G 5%", False, dict(caps_c0g=("C105",))),
                           ("circuit only, C105/C10 C0G 5%", False, dict(caps_c0g=("C105", "C10"))),
                           ("circuit + mic, C105/C10 C0G 5%", True, dict(caps_c0g=("C105", "C10")))]:
        r, dphi200, dgd = stats(label, inc, **kw)
        runs[label] = r; samples[label] = dphi200
        print(json.dumps(r))
    # contribution breakdown at 200 Hz: vary one part group at a time
    contrib = {}
    for grp in [("C102", "C103"), ("R101", "R102", "R103", "R104"), ("R105", "R106"), ("C105",), ("R10",), ("C10",), ("LFRO",)]:
        def one():
            p = {k: np.full(N, v) for k, v in NOM.items()}
            for k in grp:
                if k == "LFRO": p[k] = rng.uniform(12.1, 26.6, N)
                elif k.startswith("R"): p[k] = NOM[k] * (1 + rng.uniform(-0.01, 0.01, N))
                else:
                    t = 0.2 if k in ("C102", "C103") else 0.1
                    p[k] = NOM[k] * (1 + rng.uniform(-t, t, N))
            return p
        d = np.degrees(np.angle(H(np.array([200.]), one())[0] / H(np.array([200.]), one())[0]))
        contrib["+".join(grp)] = float(np.std(d))
    print("contrib", contrib)
    save_json("montecarlo_results.json", dict(nominal=nom, runs=runs, contrib_sigma_deg_200=contrib, N=N))
    save_json("montecarlo_samples_200Hz.json", {k: v[:5000] for k, v in samples.items()})

    fig, ax = plt.subplots(1, 2, figsize=(11, 4.2))
    bins = np.linspace(-8, 8, 161)
    for (k, v), c in zip(samples.items(), ["#1f77b4", "#d62728", "#9467bd", "#2ca02c", "#ff7f0e"]):
        ax[0].hist(v, bins=bins, histtype="step", lw=1.6, color=c, label=f"{k}: σ={np.std(v):.2f}°")
    ax[0].set_xlabel("MIC1 − MIC2 phase at 200 Hz (degrees)"); ax[0].set_ylabel(f"count (N={N})")
    ax[0].set_title("Monte Carlo channel phase mismatch at 200 Hz"); ax[0].legend(fontsize=7.5)
    ks = list(contrib.keys())
    ax[1].barh(ks, [contrib[k] for k in ks], color=["#888"] * (len(ks) - 1) + ["#d62728"])
    ax[1].set_xlabel("σ of phase mismatch at 200 Hz (degrees)"); ax[1].set_title("Contribution by part group (one group varied at a time)")
    fig.tight_layout(); fig.savefig("fig_mc_phase.png"); print("saved")

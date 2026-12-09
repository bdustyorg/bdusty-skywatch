"""Shared helpers and datasheet-digitised curves for the skywatch node sims.

All curves read by eye from the PDFs in ../models (see REPORT.md for figure numbers).
"""
import os, subprocess, re, json
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
P0 = 20e-6                       # Pa, SPL reference
SENS_DBV = -38.0                 # IM73A135 sensitivity, dBV/Pa (datasheet Table 3, typ)
SENS = 10 ** (SENS_DBV / 20)     # V/Pa, differential

# IM73A135 Figure 5 "typical noise floor (unweighted)", normal mode, dBV/sqrt(Hz) (differential output)
MIC_NOISE_PTS = [(20, -124), (50, -129), (100, -132), (200, -137), (500, -143), (1000, -147),
                 (2000, -150), (5000, -153), (10000, -154), (20000, -151)]
# IM73A135 Figure 9 PSRR (normal mode), dB
MIC_PSRR_PTS = [(35, 73), (100, 83), (300, 100), (1000, 104), (5000, 103), (10000, 100), (20000, 92)]
# TLV9002 Figure 7-13 PSRR vs f (both rails, worst of +/-), dB; -20 dB/dec
OPA_PSRR_PTS = [(100, 85), (1000, 66), (10000, 46), (100000, 27), (1e6, 8)]
# TLV9002 Figure 7-18 input noise density (datasheet; the PSpice model is ~25 % lower at 100 Hz)
OPA_EN_PTS = [(10, 120e-9), (30, 75e-9), (100, 55e-9), (300, 38e-9), (1000, 31e-9), (10000, 27e-9), (100000, 19e-9)]
# TPS7A20 PSRR. Fig 5-61 (Iout 20 mA, Vin = Vout + 0.3 V) and Fig 5-63 (Iout 0.01 mA).
# The VA load is ~0.6 mA, between the two; we use the LOWER of the two curves at each f [assumed].
LDO_PSRR_20MA = [(10, 78), (100, 88), (500, 104), (1000, 95), (3000, 86), (10000, 77), (100000, 62), (1e6, 43), (1e7, 55)]
LDO_PSRR_10UA = [(10, 70), (100, 69), (1000, 63), (10000, 70), (100000, 80), (1e6, 83), (3e6, 60), (1e7, 50)]


def a_weight_db(f):
    f = np.asarray(f, float); f2 = f * f
    ra = (12194 ** 2 * f2 ** 2) / ((f2 + 20.6 ** 2) * np.sqrt((f2 + 107.7 ** 2) * (f2 + 737.9 ** 2)) * (f2 + 12194 ** 2))
    return 20 * np.log10(ra) + 2.00


def interp_log(pts, f):
    x = np.log10([p[0] for p in pts]); y = np.array([p[1] for p in pts], float)
    return np.interp(np.log10(np.asarray(f, float)), x, y)


def _mic_raw(f):
    return 10 ** (interp_log(MIC_NOISE_PTS, f) / 20)


def mic_noise_v(f):
    """IM73A135 self-noise, V/sqrt(Hz) at the differential output.
    Shape from Figure 5, scaled so the A-weighted 20 Hz-20 kHz total equals the Table 3 noise floor
    of -111 dBV(A) (SNR 73 dB(A)); the eye-read curve integrates 0.8 dB high."""
    return _mic_raw(f) * MIC_NOISE_SCALE


def opa_en(f):
    x = np.log10([p[0] for p in OPA_EN_PTS]); y = np.log10([p[1] for p in OPA_EN_PTS])
    return 10 ** np.interp(np.log10(f), x, y)


_ff = np.logspace(np.log10(20), np.log10(20000), 4000)
MIC_NOISE_SCALE = 10 ** (-111 / 20) / np.sqrt(np.sum(_mic_raw(_ff) ** 2 * 10 ** (a_weight_db(_ff) / 10) * np.gradient(_ff)))


def ldo_psrr_db(f):
    return np.minimum(interp_log(LDO_PSRR_20MA, f), interp_log(LDO_PSRR_10UA, f))


def pa_to_dbspl(p):
    return 20 * np.log10(np.asarray(p) / P0)


def ngspice(cir_text, name):
    """Write a netlist and run ngspice (PSpice compat via .spiceinit). Returns stdout."""
    path = os.path.join(HERE, name)
    with open(path, "w") as fh:
        fh.write(cir_text)
    r = subprocess.run(["ngspice", "-b", name], cwd=HERE, capture_output=True, text=True)
    # ngspice -b returns 1 when a .control-only deck has no .plot/.print lines; check for real errors instead
    if re.search(r"^Error|Unable to find|fatal", r.stdout + r.stderr, re.M | re.I):
        raise RuntimeError(r.stdout[-3000:] + r.stderr[-3000:])
    return r.stdout


def read_wrdata(path):
    """ngspice wrdata: columns x1 y1 x2 y2 ... (complex as re im)."""
    return np.loadtxt(os.path.join(HERE, path))


def save_json(name, obj):
    with open(os.path.join(HERE, name), "w") as fh:
        json.dump(obj, fh, indent=1, default=lambda o: o.tolist() if hasattr(o, "tolist") else float(o))


def plot_style():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    # Mid-grey-friendly style: white figure with an opaque background so it reads on dark or light pages.
    plt.rcParams.update({"figure.facecolor": "white", "axes.facecolor": "white", "savefig.facecolor": "white",
                         "axes.grid": True, "grid.alpha": 0.35, "font.size": 10, "axes.titlesize": 11,
                         "legend.framealpha": 0.9, "figure.dpi": 110})
    return plt

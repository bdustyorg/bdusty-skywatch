"""Sim 2: TPS63802 power-save burst ripple -> ADC, in dB SPL equivalent.

Burst model (datasheet-derived): each PFM burst delivers Q = 0.6 uC (Fig 10-16: 40 mA x 14.5 us burst
period; Fig 10-4: ~1.5 kHz per mA at light load), as a ~1.2 us pulse (two ~1 A inductor pulses,
Fig 10-15/16). Burst rate f_b = I_load / Q. The V3V3 network response comes from ngspice (ripple_ac.py).

Paths into the audio:
  1. ADC reference: RAK3172 ADC VREF+ = module VDD = V3V3 (UFQFPN48 has no VREF+ pin; RAK staff on the
     RAK forum). The mic signal sits on VREF = 1.5 V, so a V3V3 ripple d gives an input-equivalent error
     of -1.5/3.3 * d.
  2. LDO: V3V3 -> TPS7A2030 PSRR -> VA -> (a) VREF divider (50 k / ~7 uF eff), (b) TLV9002 PSRR x noise
     gains, (c) IM73A135 PSRR x chain gain.
ADC: STM32WL hardware oversampling 64x at 256 kS/s, decimated to 4 kS/s (README section 2), or plain
4 kS/s sampling for comparison. Spectrum: 1 s, Hann, 1 Hz bins.
"""
import numpy as np, json
from common import *

Q = 0.6e-6
TAU = 1.2e-6
VMID, VDD = 1.5, 3.3
FOS, NOS = 256000, 64
T = 1.0
ENOB = 10.5   # STM32WL ADC effective bits at full rate [assumed; datasheet ENOB is ~10-11]

Z = json.load(open("zac.json"))
MC = json.load(open("micchain_curves.json"))["baseline"]
FCH, GCH = np.array(MC["f"]), 10 ** (np.array(MC["gain_db"]) / 20)   # V/Pa at ADC


def zc(case, node, f):
    d = Z[case]; ff = np.array(d["f"])
    mag = np.exp(np.interp(np.log(f), np.log(ff), np.log(np.array(d[node]))))
    ph = np.interp(np.log(f), np.log(ff), np.unwrap(np.array(d[node + "_ph"])))
    return mag * np.exp(1j * ph)


def ldo_path_gain(f, va_psrr_db=None):
    """|ADC error| per volt of ripple at the LDO input, via VA (magnitudes added, worst case)."""
    psrr = ldo_psrr_db(f) if va_psrr_db is None else va_psrr_db
    dva = 10 ** (-psrr / 20)
    hrc = 1 / np.abs(1 + 2j * np.pi * f * 1e3 * 47e-9)
    hlp2 = 1 / np.abs(1 + 1j * f / 1940)
    vref = 0.5 / np.abs(1 + 2j * np.pi * f * 50e3 * 7e-6) * hrc
    opa = 10 ** (-interp_log(OPA_PSRR_PTS, f) / 20) * (11 * 10 * hlp2 + 11) * hrc
    mic = 10 ** (-interp_log(MIC_PSRR_PTS, np.clip(f, 35, 20000)) / 20) * 95 * hlp2 * hrc
    return dva * (vref + opa + mic), dict(vref=dva * vref, opamp=dva * opa, mic=dva * mic)


FS_SIM = 8.192e6        # time-domain grid (s^-1); 1 s -> 8.19 M points
JITTER = 0.05           # burst-charge jitter, 1 sigma [assumed]. The skip comparator restarts each burst at the
                        # same threshold, so the next burst comes when the load has drawn that charge:
                        # interval_k = Q_k / I_load (charge-balanced; no random walk of V3V3).


def load_profile(kind, t):
    """V3V3 load current vs time (A)."""
    if isinstance(kind, float):
        return np.full_like(t, kind)
    if kind == "duty":   # 1.6 mA audio/idle + MCU FFT burst 8 mA for 75 ms every 0.5 s (15 % duty) [assumed]
        return np.where((t % 0.5) < 0.075, 8e-3, 1.6e-3)
    raise ValueError(kind)


def burst_times(kind, rng):
    """Burst k fires when the load has drawn q_{k-1} since burst k-1 (exact charge balance: the skip
    comparator brings V3V3 back to the same threshold every time)."""
    tg = np.arange(0, T + 1e-3, 0.25e-6)
    qc = np.cumsum(load_profile(kind, tg)) * 0.25e-6
    tb, qb = [], []
    t = rng.uniform(0, 1e-4); q0 = np.interp(t, tg, qc)
    while t < T:
        q = Q * (1 + JITTER * rng.standard_normal())
        tb.append(t); qb.append(q)
        q0 += q
        t = float(np.interp(q0, qc, tg))
    return np.array(tb), np.array(qb)


LOADREG = 0.001   # PFM load regulation between 1.6 mA and 8 mA: V3V3 sits 0.1 % (3.3 mV) higher at the
                  # lighter load [assumed; Fig 10-12 shows +0.5..1.5 % near zero load but cannot resolve mA]


def ripple_wave(kind="2mA", case="base", rak_psrr=False, pwm=False, seed=0):
    """delta V at the RAK VDD node and at the U4 input (V, on the FS_SIM grid), plus burst rate."""
    rng = np.random.default_rng(seed)
    n = int(T * FS_SIM)
    i_src = np.zeros(n)
    if pwm:
        fsw = 2.137e6                         # boost-mode PWM, Fig 10-3 (~2.1 MHz at Vin 2.3-2.5 V)
        tt = np.arange(n) / FS_SIM
        # 0.6 App triangle inductor ripple; fundamental only (0.3 A * 8/pi^2), harmonics are 1/9, 1/25 ...
        i_src = 0.3 * 8 / np.pi ** 2 * np.sin(2 * np.pi * fsw * tt)
        nb = fsw
    else:
        tb, qb = burst_times(kind, rng)
        w = int(round(TAU * FS_SIM))
        idx = (tb * FS_SIM).astype(int)
        for j in range(w):
            np.add.at(i_src, np.clip(idx + j, 0, n - 1), qb / TAU)
        i_src -= load_profile(kind, np.arange(n) / FS_SIM)   # the load draws its own current profile
        i_src -= i_src.mean()
        nb = len(tb) / T
    I = np.fft.rfft(i_src)
    f = np.fft.rfftfreq(n, 1 / FS_SIM); f[0] = 1.0
    zr = zc(case, "rak", f); zl = zc(case, "ldoin", f)
    if rak_psrr:
        zr = zr * 10 ** (-ldo_psrr_db(f) / 20)
    g_ldo, _ = ldo_path_gain(f)
    d_rak = np.fft.irfft(I * zr, n)
    if kind == "duty" and not pwm:
        il = load_profile(kind, np.arange(n) / FS_SIM)
        dc = np.where(il > 5e-3, -LOADREG * 3.3, 0.0); dc -= dc.mean()
        # smooth the step over ~5 bursts at the light-load rate (loop recovery) [assumed]
        k = int(5 * Q / 1.6e-3 * FS_SIM); dc = np.convolve(dc, np.ones(k) / k, mode="same")
        d_rak = d_rak + (dc * (10 ** (-ldo_psrr_db(100.0) / 20)) if rak_psrr else dc)
    e_ldo = np.fft.irfft(I * zl * g_ldo, n)   # LDO-path error at the ADC (magnitude-worst-case gain)
    return d_rak, e_ldo, nb


def adc_error_series(kind="2mA", case="base", mode="ref+ldo", skew=0.0, rak_psrr=False, fos=FOS, nos=NOS,
                     pwm=False, seed=0, waves=None):
    d_rak, e_ldo, nb = waves if waves is not None else ripple_wave(kind, case, rak_psrr, pwm, seed)
    step = int(round(FS_SIM / fos))
    off = 3                                   # sample instant offset in the grid
    sidx = np.arange(off, len(d_rak), step)[: int(T * fos)]
    err = -VMID / VDD * d_rak[sidx] + e_ldo[sidx]
    if "sub" in mode:
        k = int(round(skew * FS_SIM))
        err = err + VMID / VDD * d_rak[np.clip(sidx + k, 0, len(d_rak) - 1)]
    m = len(err) // nos * nos
    return err[:m].reshape(-1, nos).mean(axis=1)


GAIN_CURVES = {k: (np.array(v["f"]), 10 ** (np.array(v["gain_db"]) / 20)) for k, v in json.load(open("micchain_curves.json")).items()}


def spectrum_dbspl(x, fs, chain="baseline"):
    n = len(x); w = np.hanning(n)
    X = np.fft.rfft(x * w) / (np.sum(w) / 2) / np.sqrt(2)      # tone rms
    f = np.fft.rfftfreq(n, 1 / fs)
    fc, gc = GAIN_CURVES[chain]
    g = np.interp(f, fc, gc)
    return f, pa_to_dbspl(np.abs(X) / np.maximum(g, 1e-9) + 1e-20)


def summarise(f, db, lo=30, hi=1900):
    m = (f >= lo) & (f <= hi)
    pk = int(np.argmax(np.where(m, db, -999)))
    tot = 10 * np.log10(np.sum(10 ** (db[m] / 10)))
    m5 = (f >= lo) & (f <= 500)
    return dict(worst_spur_dbspl=float(db[pk]), worst_spur_hz=float(f[pk]), band_total_dbspl=float(tot),
                worst_spur_30_500_dbspl=float(np.max(db[m5])))


def adc_noise_1hz_dbspl(f, fs_conv, nos):
    sigma = VDD / 2 ** ENOB / np.sqrt(12)
    dens = sigma / np.sqrt(fs_conv / 2) / np.sqrt(1)      # V/rtHz (white to fs_conv/2), unchanged by averaging in band
    return pa_to_dbspl(dens / np.interp(f, FCH, GCH))


if __name__ == "__main__":
    plt = plot_style()
    fsd = FOS / NOS
    mic1 = lambda f: pa_to_dbspl(mic_noise_v(f) / SENS)
    res = {"assumptions": dict(Q_uC=Q * 1e6, tau_us=TAU * 1e6, enob=ENOB, fos=FOS, nos=NOS,
                               ref_path="RAK3172 ADC ref = VDD (forum, RAK staff)")}
    spectra = {}
    # 1) load sweep, baseline board
    sweep = {}
    res["jitter_sigma"] = JITTER
    for il in [0.4e-3, 1e-3, 2e-3, 3e-3, 6e-3]:
        e = adc_error_series(il)
        f, db = spectrum_dbspl(e, fsd)
        sweep[f"{il*1e3:.1f}mA"] = dict(burst_hz=il / Q, **summarise(f, db))
        if il == 2e-3: pass
        spectra[f"base_{il*1e3:.1f}mA"] = db
        print("load", il, sweep[f"{il*1e3:.1f}mA"])
    res["load_sweep_baseline"] = sweep
    # V3V3 ripple amplitude at RAK (time domain, 2 mA)
    W2 = ripple_wave(2e-3)
    fb = W2[2]
    n0 = int(0.2 * FS_SIM); seg = W2[0][n0:n0 + int(1.5e-3 * FS_SIM)]
    tt = np.arange(len(seg)) / FS_SIM
    res["v3v3_ripple_mvpp_2mA"] = float(np.ptp(W2[0]) * 1e3)
    res["burst_rate_2mA_hz"] = float(fb)
    save_json("ripple_v3v3_wave_2mA.json", dict(t_us=tt[::8] * 1e6, v_mV=seg[::8] * 1e3))
    # path split at the 2 mA burst fundamental
    g_ldo, parts = ldo_path_gain(np.array([fb]))  # at the mean burst rate
    res["path_split_at_fb_2mA"] = dict(ref_path_V_per_V=VMID / VDD, ldo_path_V_per_V=float(g_ldo[0]),
                                       **{k: float(v[0]) for k, v in parts.items()},
                                       ref_over_ldo_db=float(20 * np.log10(VMID / VDD / g_ldo[0])))
    # 2) variants at 2 mA
    var = {
        "baseline (PFM, as built)": dict(waves=W2),
        "+100 uF on V3V3": dict(case="plus100u"),
        "no oversampling (4 kS/s direct)": dict(fos=4000, nos=1, waves=W2),
        "VREF on PA10, subtract (interleaved, 2 us skew)": dict(mode="ref+ldo+sub", skew=2e-6, waves=W2),
        "VREF on PA10, subtract (64x block, 33 us skew)": dict(mode="ref+ldo+sub", skew=33e-6, waves=W2),
        "realistic load (1.6 mA + 8 mA MCU bursts, 15 %)": dict(kind="duty"),
        "LDO (TPS7A2033) feeding RAK VDD, U6 at 3.6 V": dict(rak_psrr=True),
        "forced PWM (MODE high)": dict(pwm=True),
        "P1 LDO at 1 mA load": dict(kind=1e-3, rak_psrr=True),
        "P1 LDO at 0.4 mA load": dict(kind=0.4e-3, rak_psrr=True),
        "P1 LDO, realistic load": dict(kind="duty", rak_psrr=True),
    }
    vres = {}
    for name, kw in var.items():
        fos = kw.pop("fos", FOS); nos = kw.pop("nos", NOS)
        kw.setdefault("kind", 2e-3)
        e = adc_error_series(fos=fos, nos=nos, **kw)
        f, db = spectrum_dbspl(e, fos / nos)
        vres[name] = summarise(f, db); spectra[name] = db
        print(name, vres[name])
    res["variants_2mA"] = vres
    # drone band: 150 pF / 15 nF, 64x -> decimate by 16 to 16 kS/s, band 30-6000 Hz
    dr = {}
    for name, kw in [("drone band, as built", dict(waves=W2)), ("drone band + LDO for RAK", dict(rak_psrr=True))]:
        e = adc_error_series(kind=2e-3, fos=FOS, nos=16, **kw)
        f16, db16 = spectrum_dbspl(e, FOS / 16, chain="drone_band")
        dr[name] = summarise(f16, db16, 30, 6000); spectra16 = spectra.setdefault("_drone", {}); spectra16[name] = db16
        print(name, dr[name])
    m = (f16 >= 30) & (f16 <= 6000)
    dr["mic_noise_band_30_6000_dbspl"] = float(pa_to_dbspl(np.sqrt(np.sum((mic_noise_v(f16[m]) / SENS) ** 2))))
    res["drone_band_2mA"] = dr
    save_json("ripple_spectra_drone.json", dict(f=f16, **spectra.pop("_drone")))
    fN = f
    res["mic_noise_1hz_dbspl"] = {str(x): float(mic1(x)) for x in (100, 200, 500, 1000)}
    m = (fN >= 30) & (fN <= 1900)
    res["mic_noise_band_30_1900_dbspl"] = float(pa_to_dbspl(np.sqrt(np.sum((mic_noise_v(fN[m]) / SENS) ** 2))))
    res["adc_noise_1hz_dbspl_200Hz"] = dict(oversampled_64x=float(adc_noise_1hz_dbspl(200, FOS, NOS)),
                                            direct_4ksps=float(adc_noise_1hz_dbspl(200, 4000, 1)))
    save_json("ripple_results.json", res)
    save_json("ripple_spectra.json", dict(f=fN, **spectra))

    # plots
    fig, ax = plt.subplots(figsize=(10, 4.8))
    for name, c in [("baseline (PFM, as built)", "#d62728"), ("+100 uF on V3V3", "#ff7f0e"),
                    ("VREF on PA10, subtract (interleaved, 2 us skew)", "#9467bd"),
                    ("LDO (TPS7A2033) feeding RAK VDD, U6 at 3.6 V", "#2ca02c"), ("forced PWM (MODE high)", "#17becf")]:
        ax.plot(fN[1:], spectra[name][1:], lw=0.9, color=c, label=name)
    ax.plot(fN[1:], mic1(fN[1:]), "k--", lw=1.6, label="IM73A135 self-noise (1 Hz bin)")
    ax.plot(fN[1:], adc_noise_1hz_dbspl(fN[1:], FOS, NOS), ":", color="grey", lw=1.4, label="ADC noise, 64x oversampled [assumed ENOB 10.5]")
    ax.axvspan(30, 500, color="#2ca02c", alpha=0.06, label="30-500 Hz band of interest")
    ax.set_xscale("log"); ax.set_xlim(20, 2000); ax.set_ylim(-110, 50)
    ax.set_xlabel("frequency at the decimated output (Hz)"); ax.set_ylabel("dB SPL equivalent, per 1 Hz bin")
    ax.set_title("TPS63802 power-save ripple at the ADC (2 mA load, bursts ~3.3 kHz, aliased by sampling)")
    ax.legend(fontsize=7.5, loc="upper left", ncol=2); fig.tight_layout(); fig.savefig("fig_ripple_spectra.png")

    fig, ax = plt.subplots(1, 2, figsize=(11, 4))
    ld = [float(k[:-2]) for k in sweep]; ax[0].plot(ld, [sweep[k]["worst_spur_dbspl"] for k in sweep], "o-", color="#d62728", label="worst spur, 30-1900 Hz")
    ax[0].plot(ld, [sweep[k]["band_total_dbspl"] for k in sweep], "s-", color="#ff7f0e", label="total ripple power, 30-1900 Hz")
    ax[0].axhline(res["mic_noise_band_30_1900_dbspl"], color="k", ls="--", label="mic self-noise, 30-1900 Hz total")
    ax[0].axhline(float(mic1(200)), color="grey", ls=":", label="mic self-noise, 1 Hz bin at 200 Hz")
    ax[0].set_xlabel("V3V3 load current (mA)"); ax[0].set_ylabel("dB SPL equivalent"); ax[0].set_title("Ripple vs load (baseline board)")
    ax[0].legend(fontsize=7.5)
    wv = json.load(open("ripple_v3v3_wave_2mA.json")); ax[1].plot(wv["t_us"], wv["v_mV"], color="#1f77b4")
    ax[1].set_xlabel("time (µs)"); ax[1].set_ylabel("V3V3 ripple at RAK3172 VDD (mV)")
    ax[1].set_title(f"V3V3 ripple, 2 mA load: {res['v3v3_ripple_mvpp_2mA']:.1f} mVpp")
    fig.tight_layout(); fig.savefig("fig_ripple_vs_load.png")
    print(json.dumps({k: v for k, v in res.items() if k not in ("load_sweep_baseline", "variants_2mA")}, indent=1))

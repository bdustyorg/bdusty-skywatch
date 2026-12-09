"""Sim 3: GNSS supply.
 (a) TPS63802 burst ripple at GPS_VCC (ATGM336H wants <= 50 mVpp), GNSS on (~31 mA V3V3 load).
 (b) Turn-on transient of Q8 (AO3401A) with R40/R42/C46: inrush and V3V3 droop at the RAK3172.

AO3401A level-1 model built from its datasheet: Vth -0.9 V typ (-0.5/-1.3 corners), gFS 17 S at 4 A
-> beta 36 A/V^2, Rds(on) padded with 40 mOhm series so Rds(-2.5 V) ~ 60 mOhm (datasheet <85 mOhm),
Ciss 645 pF, Crss 55 pF (Cgd = 55 pF, Cgs = 590 pF), Rg 7.8 Ohm.
TPS63802 large-signal model [assumed]: transconductance current source toward 3.3 V, clamped 0..2 A
(Fig 10-2 output-current capability at Vin 2.0-2.5 V), 10 us lag (burst/loop reaction).
ATGM336H start-up load: 110 Ohm (30 mA at 3.3 V) once VCC > 2.4 V [assumed; datasheet gives 25 mA
tracking, 100 mA peak, no start-up profile].
"""
import numpy as np, json
from common import *
from v3v3_net import network, caps
import ripple

MOS = ".model AO3401A PMOS (LEVEL=1 VTO={vto} KP=36 LAMBDA=0.01)"


def turnon(name, vto=-0.9, c46=47e-9, miller=False, r42=10e3, gps_r=110):
    gate_cap = (f"C46 gps gate {c46}" if miller else f"C46 rak_s gate {c46}")
    cir = f"""* GNSS rail turn-on {name}
{MOS.format(vto=vto)}
.model SWQ9 SW (VT=1.5 VH=0.1 RON=2 ROFF=1e9)
* TPS63802 behavioural output
VSET set 0 3.3
BSRC 0 u6x I = max(0, min(2.0, 20*(v(set)-v(u6o))))
RLAG u6x 0 1
CLAG u6x 0 10u
GOUT 0 u6o u6x 0 1
{network(gps_on=False)}
* Q8 source tap (q8s node from the network) -> MOSFET
RSRC q8s rak_s 0.001
M8 dd gate rak_s rak_s AO3401A L=1 W=1
RD8 dd di 0.04
VI8 di gps 0
CGS rak_s gate 590p
CGD dd gate 55p
RG gate gate_i 7.8
R40 rak_s gate_i 100k
{gate_cap}
R42 gate_i drv {r42}
SQ9 drv 0 en 0 SWQ9
VEN en 0 PWL(0 0 1m 0 1.001m 3.3)
{caps("gp", "gps", [(5.5e-6, 0.005, 0.4e-9), (0.09e-6, 0.03, 0.3e-9), (0.09e-6, 0.03, 0.3e-9), (100e-12, 0.1, 0.3e-9)])}
BGPS gps 0 I = v(gps) > 2.4 ? v(gps)/{gps_r} : 0
RLOAD rak 0 1650
.ic v(u6o)=3.3 v(rak)=3.3 v(ldoin)=3.3 v(q8s)=3.3 v(rak_s)=3.3 v(gate_i)=3.3 v(gate)=3.3 v(gps)=0 v(dd)=0 v(u6x)=0.002
.control
tran 0.2u 40m 0 0.2u uic
wrdata gnss_on_{name}.dat v(rak) v(gps) i(VI8) v(gate) v(rak_s)
.endc
.end
"""
    ngspice(cir, f"gnss_on_{name}.cir")
    d = read_wrdata(f"gnss_on_{name}.dat")
    import os; os.remove(os.path.join(HERE, f"gnss_on_{name}.dat"))   # ~33 MB each; decimated copy kept in gnss_turnon_waves.json
    t = d[:, 0]; vr = d[:, 1]; vg = d[:, 3]; i = d[:, 5]; vgate = d[:, 7]
    m = t > 1e-3
    r = dict(vth=vto, c46_nF=c46 * 1e9, miller=miller,
             inrush_peak_A=float(np.max(np.abs(i[m]))), v3v3_min_V=float(np.min(vr[m])),
             v3v3_droop_mV=float((3.3 - np.min(vr[m])) * 1e3),
             gps_10_90_us=float((t[np.argmax(vg > 0.9 * 3.3)] - t[np.argmax(vg > 0.1 * 3.3)]) * 1e6) if vg.max() > 3.0 else None,
             gps_ready_ms=float((t[np.argmax(vg > 3.2)] - 1e-3) * 1e3) if vg.max() > 3.2 else None)
    return r, dict(t_ms=t[::10] * 1e3, v3v3=vr[::10], gps_vcc=vg[::10], i_drain=i[::10], v_gate=vgate[::10])


if __name__ == "__main__":
    plt = plot_style()
    res = {}
    # (a) ripple at GPS_VCC with GNSS on: 2 mA node + 29.4 mA GNSS = 31.4 mA
    import ripple as R
    for il, lab in [(31.4e-3, "gnss_on"), (31.4e-3 + 120e-3, "gnss_on_plus_lora_tx")]:
        rng = np.random.default_rng(3)
        n = int(0.05 * R.FS_SIM)
        R.T = 0.05
        tb, qb = R.burst_times(il, rng)
        i_src = np.zeros(n); w = int(round(R.TAU * R.FS_SIM)); idx = (tb * R.FS_SIM).astype(int)
        for j in range(w): np.add.at(i_src, np.clip(idx + j, 0, n - 1), qb / R.TAU)
        i_src -= il; i_src -= i_src.mean()
        I = np.fft.rfft(i_src); f = np.fft.rfftfreq(n, 1 / R.FS_SIM); f[0] = 1
        vg = np.fft.irfft(I * R.zc("gps_on", "gps", f), n)
        vg_bw = np.fft.irfft(I * R.zc("gps_on", "gps", f) / (1 + 1j * f / 20e6), n)
        vg_p1 = np.fft.irfft(I * R.zc("gps_on", "gps", f) * 10 ** (-R.ldo_psrr_db(f) / 20), n)   # P1: GPS rail behind the LDO (PSRR approx.)
        res[f"ripple_{lab}"] = dict(load_mA=il * 1e3, burst_khz=il / R.Q / 1e3, vpp_mV=float(np.ptp(vg[n // 10:]) * 1e3),
                                    vpp_20MHz_mV=float(np.ptp(vg_bw[n // 10:]) * 1e3),
                                    vpp_with_P1_mV=float(np.ptp(vg_p1[n // 10:]) * 1e3))
        if lab == "gnss_on":
            seg = vg[n // 2:n // 2 + int(200e-6 * R.FS_SIM)]
            save_json("gnss_ripple_wave.json", dict(t_us=np.arange(len(seg)) / R.FS_SIM * 1e6, v_mV=seg * 1e3))
        print(lab, res[f"ripple_{lab}"])
    # (b) turn-on
    waves = {}
    runs = [("base_vth0.9", dict()), ("base_vth0.5", dict(vto=-0.5)), ("base_vth1.3", dict(vto=-1.3)),
            ("C46_470n", dict(c46=470e-9)), ("C46_470n_vth0.5", dict(c46=470e-9, vto=-0.5)),
            ("C46_miller_10n", dict(c46=10e-9, miller=True)), ("C46_miller_10n_vth0.5", dict(c46=10e-9, miller=True, vto=-0.5))]
    for name, kw in runs:
        r, w = turnon(name, **kw); res[f"turnon_{name}"] = r; waves[name] = w
        print(name, r)
    save_json("gnss_results.json", res)
    save_json("gnss_turnon_waves.json", waves)
    fig, ax = plt.subplots(1, 3, figsize=(13, 4))
    for name, c in [("base_vth0.9", "#d62728"), ("base_vth0.5", "#ff9896"), ("C46_470n", "#1f77b4"), ("C46_miller_10n", "#2ca02c")]:
        w = waves[name]
        ax[0].plot(w["t_ms"], w["i_drain"], color=c, label=name)
        ax[1].plot(w["t_ms"], w["v3v3"], color=c, label=name)
        ax[2].plot(w["t_ms"], w["gps_vcc"], color=c, label=name)
    ax[0].set_ylabel("Q8 drain current (A)"); ax[1].set_ylabel("V3V3 at RAK3172 VDD (V)"); ax[2].set_ylabel("GPS_VCC (V)")
    for a in ax: a.set_xlabel("time (ms), GPS_EN rises at 1 ms"); a.set_xlim(0.9, 6); a.legend(fontsize=7.5)
    ax[0].set_title("Inrush into C43 (10 µF)"); ax[1].set_title("V3V3 droop seen by the RAK3172"); ax[2].set_title("GNSS rail rise")
    fig.tight_layout(); fig.savefig("fig_gnss_turnon.png")
    wv = json.load(open("gnss_ripple_wave.json"))
    fig, ax = plt.subplots(figsize=(7, 3.6))
    ax.plot(wv["t_us"], wv["v_mV"], color="#1f77b4", label=f"GPS_VCC ripple, {res['ripple_gnss_on']['vpp_mV']:.1f} mVpp")
    ax.axhline(25, color="r", ls="--"); ax.axhline(-25, color="r", ls="--", label="ATGM336H limit 50 mVpp")
    ax.set_xlabel("time (µs)"); ax.set_ylabel("ripple (mV)"); ax.set_title("GPS_VCC ripple, GNSS on (31 mA, ~52 kHz bursts)"); ax.legend(fontsize=8)
    fig.tight_layout(); fig.savefig("fig_gnss_ripple.png")

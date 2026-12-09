"""Sim 1: mic chain AC response, noise, clipping (ngspice + TI TLV9002 PSpice model).

Variants are value-only edits of the board's channel 1 (MK1/U1, R101..R106, C102..C105, R10/C10).
"""
import numpy as np, json
from common import *

BASE = dict(R101=2.2e3, R103=22e3, C102=10e-6, R105=10e3, R106=100e3, C105=820e-12,
            R10=1e3, C10=47e-9, VA=3.0, ZOUT=250.0, LFRO=20.0)

VARIANTS = {
    "baseline": {},
    # P3: TPS7A2030 -> TPS7A20285 (VA 2.85 V, LCSC C2866495; mic abs max is 3.0 V)
    "VA_2V85": dict(VA=2.85),
    # P5: drone band, value swaps only
    "drone_band": dict(C105=150e-12, C10=15e-9),
    # P6 candidate: meet the IM73A135 Rload >= 25 k spec: 27k/270k, 1 uF coupling (5.9 Hz HP)
    "mic_load_27k": dict(R101=27e3, R103=270e3, C102=1e-6),
    "mic_load_10k": dict(R101=10e3, R103=100e3, C102=2.2e-6),
    # P4 + P6 together
    "drone_band_27k": dict(R101=27e3, R103=270e3, C102=1e-6, C105=150e-12, C10=15e-9),
    "drone_band_10k": dict(R101=10e3, R103=100e3, C102=2.2e-6, C105=150e-12, C10=15e-9),
    # What is now on the board (2026-11-23): P3 + P4 (27k) + P6 together
    "board_v2": dict(VA=2.85, R101=27e3, R103=270e3, C102=1e-6, C105=150e-12, C10=15e-9),
}


def netlist(p, analysis):
    hp_r = 1 / (2 * np.pi * p["LFRO"] * 1e-6)
    vref = p["VA"] / 2
    return f"""* IM73A135 + TLV9002 two-stage chain, one channel (skywatch node MK1/U1)
.include TLV9002_ng.lib
VA va 0 {p['VA']}
VREF vref 0 {vref}
* acoustic input in Pa; mic LF roll-off {p['LFRO']} Hz (datasheet: -3 dB at 20 Hz)
VPA pa 0 dc 0 ac 1 {analysis.get('tran_src','')}
CLF pa hp 1u
RLF hp 0 {hp_r:.1f} noisy=0
EP mp 0 value={{1.35 + {SENS/2:.6e}*v(hp)}}
EN mn 0 value={{1.35 - {SENS/2:.6e}*v(hp)}}
ROP mp op {p['ZOUT']/2:.1f} noisy=0
RON mn on {p['ZOUT']/2:.1f} noisy=0
* stage 1: differential x10
C102 op a {p['C102']}
C103 on b {p['C102']}
R101 a inp {p['R101']}
R102 b inn {p['R101']}
R103 inp vref {p['R103']}
R104 inn oa {p['R103']}
XU1A inp inn va 0 oa TLV9002
* stage 2: inverting x10 with pole
R105 oa inb {p['R105']}
R106 inb amp {p['R106']}
C105 inb amp {p['C105']}
XU1B vref inb va 0 amp TLV9002
* ADC RC
R10 amp adc {p['R10']}
C10 adc 0 {p['C10']}
.control
{analysis['ctrl']}
.endc
.end
"""


def run_ac_noise(name, p):
    ctrl = f"""op
ac dec 40 1 100k
wrdata ac_{name}.dat v(adc) v(oa)
noise v(adc) VPA dec 40 10 20k
setplot noise1
wrdata noise_{name}.dat onoise_spectrum inoise_spectrum"""
    ngspice(netlist(p, dict(ctrl=ctrl)), f"mic_{name}.cir")
    ac = read_wrdata(f"ac_{name}.dat")
    f = ac[:, 0]; h = ac[:, 1] + 1j * ac[:, 2]; hoa = ac[:, 4] + 1j * ac[:, 5]
    nz = read_wrdata(f"noise_{name}.dat")
    return f, h, hoa, nz[:, 0], nz[:, 1], nz[:, 3]


def clip_tran(name, p, f0=200.0):
    """Transient: find SPL where output THD crosses 1 % (TLV9002 model rails)."""
    res = []
    for spl in [86, 88, 90, 91, 92, 93, 94, 96]:
        a = P0 * 10 ** (spl / 20) * np.sqrt(2)
        ctrl = f"""tran 20u 60m 40m
linearize v(adc)
fourier {f0} v(adc)"""
        out = ngspice(netlist(p, dict(ctrl=ctrl, tran_src=f"sin(0 {a:.5g} {f0})")), f"clip_{name}.cir")
        m = re.search(r"THD:\s*([0-9.eE+-]+)\s*%", out)
        res.append((spl, float(m.group(1)) if m else float("nan")))
    return res


def analyse(name, p, f, h, nf, onoise, inoise):
    g = np.abs(h)
    # input-referred circuit noise (Pa/rtHz), from ngspice inoise (source is in Pa)
    circ = inoise
    micn = mic_noise_v(nf) / SENS            # Pa/rtHz
    # the mic's own response (20 Hz HP) shapes its noise too; datasheet noise is at the output, so
    # refer it through the chain's 1 kHz gain *including* the mic HP: use |H| directly.
    hn = np.interp(nf, f, g)
    h1k = np.interp(1000, f, g)
    tot_in = np.sqrt(circ ** 2 + micn ** 2)
    def bin_db(x, f0):
        return float(pa_to_dbspl(np.interp(f0, nf, x)))
    # A-weighted equivalent noise: output noise PSD (mic + circuit) / |H(1k)|^2, 20 Hz-20 kHz
    out_psd = (micn ** 2 * hn ** 2 / (1.0) + onoise ** 2)  # mic noise passes through chain; circuit from onoise
    # onoise already includes circuit only (mic is a noiseless source in SPICE)
    wA = 10 ** (a_weight_db(nf) / 10)
    df = np.gradient(nf)
    def dbA(psd):
        return float(pa_to_dbspl(np.sqrt(np.sum(psd * wA * df)) / h1k))
    r = dict(
        gain_1k_db=float(20 * np.log10(h1k)), gain_1k_V_per_Pa=float(h1k),
        f3db_low=float(f[np.argmax(g > h1k / np.sqrt(2))]),
        f3db_high=float(f[len(g) - np.argmax(g[::-1] > h1k / np.sqrt(2)) - 1]),
        noise_1hz_dbspl={str(k): dict(mic=bin_db(micn, k), circuit=bin_db(circ, k), total=bin_db(tot_in, k)) for k in (100, 200, 500, 1000, 2000, 3000, 5000)},
        noise_dbA_total=dbA(out_psd), noise_dbA_mic_only=dbA(micn ** 2 * hn ** 2), noise_dbA_circuit_only=dbA(onoise ** 2),
    )
    # clip: stage-2 output swings to ~20 mV from each rail (TLV9002 VO spec); clip SPL from gain at 200 Hz
    swing = p["VA"] / 2 - 0.02
    for f0 in (100, 200, 500, 1000):
        r[f"clip_dbspl_{f0}"] = float(pa_to_dbspl(swing / np.sqrt(2) / np.interp(f0, f, g)))
    return r


if __name__ == "__main__":
    out = {}
    curves = {}
    for name, d in VARIANTS.items():
        p = dict(BASE, **d)
        f, h, hoa, nf, on, inn = run_ac_noise(name, p)
        r = analyse(name, p, f, h, nf, on, inn)
        if name in ("baseline", "VA_2V85", "board_v2"):
            r["clip_tran_thd_200Hz"] = clip_tran(name, p)
        out[name] = r
        gd = -np.gradient(np.unwrap(np.angle(h)), 2 * np.pi * f)
        curves[name] = dict(f=f, gain_db=20 * np.log10(np.abs(h)), phase_deg=np.degrees(np.angle(h)), group_delay_us=gd * 1e6,
                            nf=nf, inoise_circuit_pa=inn, mic_noise_pa=mic_noise_v(nf) / SENS)
        print(name, json.dumps(r, indent=1))
    save_json("micchain_results.json", out)
    save_json("micchain_curves.json", curves)

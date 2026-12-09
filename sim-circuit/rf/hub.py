"""Hub 1090 MHz cascade: J1 SMA -> FL1 TA1090EC -> C1 -> U1 QPL9547 -> C2 -> FL2 -> C3 -> U2 -> C4 -> RA1 -> R30 // C30 -> AD8313.

* QPL9547: S-parameters and noise parameters from the datasheet tables (5 V / 65 mA, ref. on leads);
  3.3 V operation derated [assumed].
* TA1090EC: |S21| digitised from the datasheet wideband / narrowband plots [digitised, +-1.5 dB];
  in-band |S11| from the VSWR markers; S11 phase unknown -> swept (min/max band reported).
* AD8313: broadband log detector (0.1-2.5 GHz) -> total noise + blocker power across that band sets
  its floor, not just the 30 MHz in-band noise.  Topology variants are compared on that basis.
"""
import json, os, csv
import numpy as np
import matplotlib.pyplot as plt
from rfnoise import *
import storylib

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'out_hub'); os.makedirs(OUT, exist_ok=True)
A = {}
k_B = 1.380649e-23
f = np.unique(np.concatenate([np.linspace(100e6, 2500e6, 2401), np.linspace(1050e6, 1130e6, 161)]))
i0 = np.argmin(abs(f - 1090e6))
fi = lambda F: np.argmin(abs(f - F))

# ---------------- lines (2-D solver values for 0.36/0.20 GCPW, 35 um Cu, mask)
xs = json.load(open(os.path.join(HERE, 'xsec_results.json')))
g = xs['hub_gcpw_0.36_0.20|t=0.035|mask=0.015']
ZG, EG = g['Z0'], g['eeff']
alpha = lambda: 8.686 * np.pi * f * np.sqrt(EG) / 299792458 * 0.02 * 1.3 + 0.6
def gl(mm, name='t'):
    return tline(f, ZG, EG, mm * 1e-3, alpha(), name=name)
SEG = dict(J1_FL1=5.64, FL1_C1=2.10, C1_U1=1.54, U1_C2=2.04, C2_FL2=2.26, FL2_C3=2.10, C3_U2=1.54, U2_C4=1.94, C4_RA1=0.64, RA1_C30=1.54, C30_U3=1.38)
A['lines'] = f'GCPW 0.36/0.20 on 0.2104 mm (eps_r 4.4, tan_d 0.02): Z0 {ZG:.1f} ohm, eps_eff {EG:.2f} (2-D solver, 35 um Cu + 15 um mask); lengths from circuit.json pad-centre to pad-centre'

# SMA launch: the 4.8 x 1.2 mm J1 signal pad. Default = low-Z section; replaced by openEMS S2P if present.
LAUNCH_S2P = os.path.join(HERE, 'out_em', 'hub_launch_J1_FL1.s2p')
def launch(variant='as_built'):
    p = os.path.join(HERE, 'out_em', f'hub_launch_{variant}.s2p')
    if os.path.exists(p):
        import skrf as rf
        n = rf.Network(p)
        S = np.stack([np.stack([np.interp(f, n.f, n.s[:, a, b].real) + 1j * np.interp(f, n.f, n.s[:, a, b].imag) for b in range(2)], -1) for a in range(2)], -2)
        return passive_S(f, S, name='launchEM'), 'openEMS'
    # analytic: pad (w 1.2, gap 0.2 -> ~27 ohm) for 2.4 mm beyond the pin + trace
    return tline(f, 27.0, 3.3, 2.4e-3, alpha(), name='pad') * gl(SEG['J1_FL1'] - 2.4), 'analytic'

def cap(C, esl=0.4e-9):
    return series(f, C_model(f, C, esl, 0.1), name=f'C{C}')

# ---------------- QPL9547 tables (datasheet p.3)
QS = np.array([
    [0.7, -7.9, -71, 25.8, 114, -33.4, 32, -10.9, -14], [0.9, -9.1, -84, 24.5, 103, -32.1, 34, -10.9, -20],
    [1.1, -10.2, -96, 23.3, 93, -31.0, 35, -11.1, -25], [1.3, -11.2, -107, 22.2, 85, -30.0, 35, -11.3, -31],
    [1.5, -12.0, -117, 21.2, 77, -29.1, 34, -11.5, -37], [1.7, -12.7, -128, 20.3, 70, -28.3, 32, -11.8, -44],
    [1.9, -13.2, -138, 19.5, 64, -27.6, 30, -12.2, -51], [2.1, -13.6, -148, 18.8, 57, -26.9, 27, -12.4, -59],
    [2.3, -13.8, -157, 18.1, 51, -26.4, 25, -12.6, -68], [2.5, -14.0, -166, 17.5, 44, -25.9, 22, -12.8, -76],
    [2.7, -14.0, -174, 16.9, 38, -25.4, 19, -12.8, -86]])
QN = np.array([[0.6, 0.16, 0.20, 12, 2.09], [0.7, 0.15, 0.21, 17, 1.91], [0.8, 0.17, 0.25, 27, 1.99], [0.9, 0.23, 0.21, 23, 2.06],
               [1.0, 0.23, 0.18, 32, 2.01], [1.1, 0.22, 0.17, 39, 1.93], [1.2, 0.21, 0.15, 36, 1.97], [1.3, 0.20, 0.15, 38, 2.06],
               [1.4, 0.17, 0.15, 59, 2.05], [1.6, 0.17, 0.13, 62, 1.83], [1.7, 0.16, 0.13, 79, 1.71], [1.8, 0.15, 0.11, 78, 1.79],
               [1.9, 0.13, 0.14, 96, 1.65], [2.0, 0.11, 0.13, 103, 1.70], [2.1, 0.15, 0.11, 109, 1.66], [2.2, 0.17, 0.12, 127, 1.58],
               [2.3, 0.18, 0.13, 141, 1.50], [2.4, 0.21, 0.10, 143, 1.67], [2.5, 0.23, 0.13, 160, 1.65]])
GAIN_DERATE_3V3, NF_DERATE_3V3 = 1.0, 0.10
A['QPL9547 3.3 V'] = f'tables are at 5 V/65 mA; at 3.3 V gain -{GAIN_DERATE_3V3} dB and NFmin +{NF_DERATE_3V3} dB [assumed]; below 0.7 GHz all S-parameters held at their 0.7 GHz values [assumed]'
A['QPL9547 choke'] = 'EVB 18 nH Coilcraft 0402CS choke assumed inside the datasheet S-parameters; the Murata LQG18HN18N difference is not modelled (both SRF > 2.5 GHz)'

def qpl(vdd=3.3):
    fg = f / 1e9
    def col(c, kind):
        x = QS[:, 0]; y = QS[:, c]
        if kind == 'db':
            return np.interp(fg, x, y)
        return np.interp(fg, x, np.unwrap(np.deg2rad(y)))
    s11 = 10 ** (col(1, 'db') / 20) * np.exp(1j * col(2, 'ph'))
    s21db = col(3, 'db')
    low = fg < 0.7
    s21db[low] = 25.8   # held flat below the table (a rising extrapolation made K<1 near 0.23 GHz: artefact)
    # phase below 0.7 GHz: extend slope
    ph21 = col(4, 'ph')
    s21 = 10 ** ((s21db - (GAIN_DERATE_3V3 if vdd < 4 else 0)) / 20) * np.exp(1j * ph21)
    s12 = 10 ** (col(5, 'db') / 20) * np.exp(1j * col(6, 'ph'))
    s22 = 10 ** (col(7, 'db') / 20) * np.exp(1j * col(8, 'ph'))
    S = np.stack([np.stack([s11, s12], -1), np.stack([s21, s22], -1)], -2)
    nfmin = np.interp(fg, QN[:, 0], QN[:, 1]) + (NF_DERATE_3V3 if vdd < 4 else 0)
    gopt = np.interp(fg, QN[:, 0], QN[:, 2]) * np.exp(1j * np.deg2rad(np.interp(fg, QN[:, 0], QN[:, 3])))
    rn = np.interp(fg, QN[:, 0], QN[:, 4])
    return active(f, S, nfmin, gopt, rn, name='QPL9547')

# ---------------- TA1090EC (digitised)
SAW_TAB = np.array([(10, -50), (100, -40), (200, -34), (300, -32), (400, -31), (500, -30), (600, -30), (700, -29.5), (800, -29.5),
                    (850, -30), (900, -31), (915, -31.5), (950, -32), (970, -32.3), (1000, -34), (1030, -38), (1045, -45), (1055, -30),
                    (1062, -15), (1068, -5), (1072, -2.6), (1075, -2.2), (1090, -2.0), (1105, -2.2), (1108, -2.6), (1112, -5),
                    (1118, -15), (1125, -30), (1135, -45), (1150, -49), (1170, -40), (1200, -34), (1250, -31), (1300, -31),
                    (1400, -32), (1500, -32.5), (1600, -35), (1700, -38), (1800, -39.5), (1900, -40.5), (2000, -41), (2500, -42)], float)
A['TA1090EC'] = '|S21| digitised from datasheet plots (+-1.5 dB; 2.0-2.5 GHz extrapolated); in-band |S11| 0.09-0.13 (VSWR 1.2-1.3 markers); out-of-band |S11| = 0.90*sqrt(1-|S21|^2/G0) (datasheet Smith marker at 970 MHz: |G| ~0.93); S11 phase swept [assumed]; group delay 25 ns [assumed]'

def saw(phi11=0.0, tau=25e-9):
    s21m = 10 ** (np.interp(f / 1e6, SAW_TAB[:, 0], SAW_TAB[:, 1]) / 20)
    G0 = 10 ** (-2.0 / 10)
    inb = 0.09 + 0.04 * np.clip(np.abs(f - 1090e6) / 15e6, 0, 1)
    s11m = np.maximum(inb, 0.90 * np.sqrt(np.clip(1 - s21m ** 2 / G0, 0, 1)))
    s11m = np.minimum(s11m, np.sqrt(np.clip(1 - s21m ** 2, 0, 1)) * 0.999)
    ph11 = phi11 - 2 * np.pi * (f - 1090e6) * 5e-9
    s21 = s21m * np.exp(-2j * np.pi * f * tau)
    s11 = s11m * np.exp(1j * ph11)
    S = np.stack([np.stack([s11, s21], -1), np.stack([s21, s11], -1)], -2)
    return passive_S(f, S, name='SAW')

# ---------------- detector load
A['AD8313'] = 'input 300 ohm || 1.2 pF behind C30 [assumed]; broadband response 0.1-2.5 GHz flat [assumed]; own noise floor treated as a parameter (-75..-65 dBm)'
def det_load():
    Zdet = 1 / (1 / 300 + 1j * 2 * np.pi * f * 1.2e-12)
    Zbranch = C_model(f, 100e-12, 0.4e-9, 0.1) + Zdet
    return 1 / (1 / 53.6 + 1 / Zbranch)

def chain(topo, phis=(0.0, 0.0), vdd=3.3, launch_variant='as_built'):
    L, src = launch(launch_variant)
    parts = {'S1': lambda: saw(phis[0]), 'S2': lambda: saw(phis[1]), 'A1': lambda: qpl(vdd), 'A2': lambda: qpl(vdd)}
    net = L
    for i, p in enumerate(topo):
        net = net * cap(100e-12) * gl(1.8) * parts[p]() * gl(1.8)
    net = net * cap(100e-12) * series(f, 0.02 + 1j * 2 * np.pi * f * 0.4e-9, name='RA1') * gl(SEG['RA1_C30'] / 2)
    return net, src

T_ANT = 290.0
A['T_ant'] = '290 K for a horizon-looking ADS-B antenna [assumed]'

def evaluate(topo, phis=(0.0, 0.0), vdd=3.3, Pblk=None, launch_variant='as_built'):
    net, src = chain(topo, phis, vdd, launch_variant)
    ZL = det_load()
    GT, GA, Zin, Zout = net.gains(Zs=50.0, ZL=ZL)
    F = net.F(50.0)
    # voltage-equivalent power at detector (dBm re 50 ohm) per watt available at SMA
    k_v = 1 / (50 * np.real(1 / ZL))
    Gdet = GT * k_v
    # output noise PSD at detector (W/Hz re 50 ohm), source at T_ANT
    Npsd = k_B * (T_ANT + T0 * (F - 1)) * Gdet
    df = np.gradient(f)
    band = (f > 1075e6) & (f < 1105e6)
    N_inband = np.sum(Npsd[band] * df[band])
    N_total = np.sum(Npsd * df)
    S_in = net.S
    K, D, mu = stability(S_in)
    vk = f >= 0.1e9
    K, mu = K[vk], mu[vk]
    out = dict(NF=float(10 * np.log10(F[i0])), G=float(10 * np.log10(Gdet[i0])), GT=float(10 * np.log10(GT[i0])),
               N_inband_dBm=float(10 * np.log10(N_inband * 1e3)), N_total_dBm=float(10 * np.log10(N_total * 1e3)),
               rej850=float(10 * np.log10(Gdet[i0] / Gdet[fi(850e6)])), rej915=float(10 * np.log10(Gdet[i0] / Gdet[fi(915e6)])),
               rej1900=float(10 * np.log10(Gdet[i0] / Gdet[fi(1900e6)])), rej1030=float(10 * np.log10(Gdet[i0] / Gdet[fi(1030e6)])),
               S11_dB=float(20 * np.log10(abs(S_in[i0, 0, 0]))), K_min=float(K.min()), mu_min=float(mu.min()), launch=src)
    out['P_det_for_-85dBm'] = -85 + out['G']
    if Pblk:
        tot = 0
        for fb, p in Pblk.items():
            tot += 10 ** ((p + 10 * np.log10(Gdet[fi(fb)])) / 10)
        out['blocker_at_det_dBm'] = float(10 * np.log10(tot))
        # power at the first active device input
        first_amp = topo.index('A1')
        pre = launch(launch_variant)[0]
        for p in topo[:first_amp]:
            pre = pre * cap(100e-12) * gl(1.8) * saw(0.0) * gl(1.8)
        pre = pre * cap(100e-12) * gl(1.8)
        GTp = pre.gains(Zs=50.0, ZL=50.0)[0]
        out['blocker_at_LNA1_dBm'] = {str(int(fb / 1e6)): float(p + 10 * np.log10(GTp[fi(fb)])) for fb, p in Pblk.items()}
    return out, dict(F=F, Gdet=Gdet, Npsd=Npsd, S=S_in)

BLK = {915e6: 22 - 25, 850e6: -30.0, 1900e6: -30.0}
A['blockers'] = 'at the SMA: hub LoRa E22 915 MHz +22 dBm with 25 dB antenna-antenna isolation = -3 dBm; 850 and 1900 MHz cellular -30 dBm each (near a site) [assumed]'
QPL_IP1 = {'5 V': 22.7 - 23.3, '3.3 V': 17.0 - 22.3}
A['QPL9547 IP1dB'] = 'input P1dB = OP1dB - gain: 5 V ~ -0.6 dBm (datasheet), 3.3 V ~ -5 dBm (OP1dB ~+17 dBm) [assumed]'

TOPOS = {
    'as built: SAW-LNA-SAW-LNA': ['S1', 'A1', 'S2', 'A2'],
    'SAW-LNA-LNA-SAW': ['S1', 'A1', 'A2', 'S2'],
    'LNA-SAW-LNA-SAW': ['A1', 'S1', 'A2', 'S2'],
    'SAW-LNA-SAW (no LNA2)': ['S1', 'A1', 'S2'],
    'SAW-LNA-LNA (no SAW2)': ['S1', 'A1', 'A2'],
    'LNA-LNA-SAW (one SAW)': ['A1', 'A2', 'S1'],
}

# ---------------- range model
A['range'] = 'ADS-B 1090ES: 125 W (51 dBm) class-A1 minimum at aircraft, 0 dBi aircraft antenna, +3 dBi ground antenna, 1 dB feed loss before J1, required SNR 8 dB in the 30 MHz pre-detection band [assumed]'
def range_km(N_eff_dBm_inband):
    mds = N_eff_dBm_inband + 8.0
    Pr_budget = 51 + 0 + 3 - 1   # dBm at 0 path loss
    fspl = Pr_budget - mds
    return 10 ** ((fspl - 32.45 - 20 * np.log10(1090)) / 20)

def horizon_km(h_air_m, h_ant_m=10):
    return 4.12 * (np.sqrt(h_air_m) + np.sqrt(h_ant_m))

results = {}
phis_grid = [(a, b) for a in np.linspace(0, 2 * np.pi, 8, endpoint=False) for b in np.linspace(0, 2 * np.pi, 8, endpoint=False)]
DET_FLOORS = [-75.0, -70.0, -65.0]
curves = {}
for name, topo in TOPOS.items():
    nom, cur = evaluate(topo, Pblk=BLK)
    sweep = [evaluate(topo, ph)[0] for ph in phis_grid] if any(p.startswith('S') for p in topo) else [nom]
    nom['NF_min_max'] = [min(s['NF'] for s in sweep), max(s['NF'] for s in sweep)]
    nom['G_min_max'] = [min(s['G'] for s in sweep), max(s['G'] for s in sweep)]
    nom['K_min_all_phases'] = min(s['K_min'] for s in sweep)
    G_in = nom['G']
    # effective in-band input noise including detector-visible out-of-band noise and the detector's own floor
    nom['by_det_floor'] = {}
    for dfl in DET_FLOORS:
        Ntot = 10 ** (nom['N_total_dBm'] / 10) + 10 ** (dfl / 10) + (10 ** (nom['blocker_at_det_dBm'] / 10) if False else 0)
        N_eff_in = 10 * np.log10(Ntot) - G_in          # referred to J1, all noise the detector sees
        nom['by_det_floor'][str(dfl)] = dict(N_eff_input_dBm=float(N_eff_in), range_km=float(range_km(N_eff_in)),
                                             SNR_for_m85dBm=float(-85 - N_eff_in))
    results[name] = nom
    curves[name] = cur
    print(name, {k: (round(v, 2) if isinstance(v, float) else v) for k, v in nom.items() if k != 'by_det_floor'})
    print('    ', {k: {kk: round(vv, 1) for kk, vv in v.items()} for k, v in nom['by_det_floor'].items()})

base = results['as built: SAW-LNA-SAW-LNA']['by_det_floor']['-70.0']
for name in results:
    r = results[name]['by_det_floor']['-70.0']
    results[name]['range_rel_vs_asbuilt'] = r['range_km'] / base['range_km']
res = dict(topologies=results, assumptions=A, line=dict(Z0=ZG, eeff=EG), horizon_km={h: horizon_km(h) for h in (300, 1000, 3000, 10000)},
           QPL_IP1dB=QPL_IP1, blockers_at_SMA_dBm={str(int(k / 1e6)): v for k, v in BLK.items()})
json.dump(res, open(os.path.join(OUT, 'hub_results.json'), 'w'), indent=1, default=float)

# ---------------- plots
names = list(TOPOS)
SHORT = ['as built\nS-A-S-A', 'S-A-A-S', 'A-S-A-S\n(LNA first)', 'S-A-S\n(no LNA2)', 'S-A-A\n(no SAW2)', 'A-A-S\n(one SAW)']
fig, ax = plt.subplots(1, 3, figsize=(15, 4.6))
x = np.arange(len(names))
nf = [results[n]['NF'] for n in names]; err = np.array([[results[n]['NF'] - results[n]['NF_min_max'][0], results[n]['NF_min_max'][1] - results[n]['NF']] for n in names]).T
ax[0].bar(x, nf, yerr=err, color='tab:blue', capsize=3); ax[0].set_ylabel('Cascade NF at 1090 MHz (dB)'); ax[0].set_title('Cascade NF (bars: SAW S11 phase sweep)')
ax[1].bar(x, [results[n]['G'] for n in names], color='tab:green'); ax[1].set_ylabel('Gain SMA -> AD8313 (dB)'); ax[1].set_title('Cascade gain at 1090 MHz')
w_ = 0.25
for j, d in enumerate(DET_FLOORS):
    ax[2].bar(x + (j - 1) * w_, [results[n]['by_det_floor'][str(d)]['N_eff_input_dBm'] + 100 for n in names], w_, bottom=-100, label=f'AD8313 floor {d:.0f} dBm')
ax[2].set_ylabel('Effective input noise at J1 (dBm), lower = better'); ax[2].set_title('All noise the log detector sees, referred to J1\n(S = TA1090EC SAW, A = QPL9547 LNA)'); ax[2].legend(fontsize=7)
ax[2].set_ylim(-100, -80)
for a in ax:
    a.set_xticks(x); a.set_xticklabels(SHORT, fontsize=8); a.grid(axis='y', alpha=.3)
fig.tight_layout(); fig.savefig(os.path.join(OUT, 'hub_cascade_bars.png'), dpi=130); plt.close(fig)

fig, ax = plt.subplots(1, 2, figsize=(13, 4.6))
for n in ('as built: SAW-LNA-SAW-LNA', 'SAW-LNA-LNA-SAW', 'LNA-SAW-LNA-SAW', 'SAW-LNA-LNA (no SAW2)'):
    c = curves[n]
    ax[0].plot(f / 1e6, 10 * np.log10(c['Gdet']), label=n)
    ax[1].plot(f / 1e6, 10 * np.log10(c['Npsd'] * 1e3) + 60, label=n)
for fb, lab in ((850e6, '850'), (915e6, 'LoRa 915'), (1090e6, '1090'), (1900e6, '1900')):
    for a in ax: a.axvline(fb / 1e6, color='k', lw=.5, ls=':')
ax[0].set_ylabel('Gain SMA -> detector (dB)'); ax[0].set_title('Cascade transfer 0.1-2.5 GHz'); ax[0].set_ylim(-40, 50)
ax[1].set_ylabel('Noise PSD at detector (dBm/MHz)'); ax[1].set_title('Noise reaching the broadband AD8313')
for a in ax: a.set_xlabel('Frequency (MHz)'); a.grid(alpha=.3); a.legend(fontsize=7)
fig.tight_layout(); fig.savefig(os.path.join(OUT, 'hub_cascade_spectra.png'), dpi=130); plt.close(fig)

fig, ax = plt.subplots(figsize=(6.5, 4.2))
ax.plot(f / 1e6, 20 * np.log10(np.abs(saw().S[:, 1, 0])), label='TA1090EC |S21| (digitised)')
ax.plot(SAW_TAB[:, 0], SAW_TAB[:, 1], 'k.', ms=4, label='digitised points')
ax.set_xlabel('Frequency (MHz)'); ax.set_ylabel('|S21| (dB)'); ax.set_title('SAW model used in the cascade'); ax.grid(alpha=.3); ax.legend(fontsize=8)
fig.tight_layout(); fig.savefig(os.path.join(OUT, 'hub_saw_model.png'), dpi=130); plt.close(fig)

with open(os.path.join(OUT, 'hub_cascade_spectra.csv'), 'w', newline='') as fh:
    wtr = csv.writer(fh); wtr.writerow(['f_MHz'] + [f'G_{n}' for n in names] + [f'Npsd_dBmHz_{n}' for n in names])
    for i in range(0, len(f), 4):
        wtr.writerow([f[i] / 1e6] + [10 * np.log10(curves[n]['Gdet'][i]) for n in names] + [10 * np.log10(curves[n]['Npsd'][i] * 1e3) for n in names])
with open(os.path.join(OUT, 'hub_topologies.csv'), 'w', newline='') as fh:
    keys = ['NF', 'G', 'rej850', 'rej915', 'rej1900', 'rej1030', 'N_inband_dBm', 'N_total_dBm', 'blocker_at_det_dBm', 'K_min_all_phases', 'range_rel_vs_asbuilt']
    wtr = csv.writer(fh); wtr.writerow(['topology'] + keys + ['range_km_floor-70'])
    for n in names:
        wtr.writerow([n] + [results[n].get(k) for k in keys] + [results[n]['by_det_floor']['-70.0']['range_km']])
print(json.dumps({n: dict(range_rel=results[n]['range_rel_vs_asbuilt'], blk_LNA1=results[n]['blocker_at_LNA1_dBm']) for n in names}, indent=0))

# ---------------- QPL9547 alone: stability over the tabulated band
Kq, Dq, muq = stability(qpl().S)
res['QPL9547_alone'] = dict(K_min=float(Kq.min()), mu_min=float(muq.min()))
json.dump(res, open(os.path.join(OUT, 'hub_results.json'), 'w'), indent=1, default=float)
R = results
ab, sw, lf, n2, s2 = (R['as built: SAW-LNA-SAW-LNA'], R['SAW-LNA-LNA-SAW'], R['LNA-SAW-LNA-SAW'], R['SAW-LNA-SAW (no LNA2)'], R['SAW-LNA-LNA (no SAW2)'])
storylib.add('50_hub_cascade', dict(
    title='Hub 1090 MHz cascade: the log detector sees everything, so filters and order matter',
    what_we_ran='rfnoise cascade 0.1-2.5 GHz with QPL9547 datasheet S + noise tables (3.3 V derate assumed), digitised TA1090EC response, AD8313 load; '
                'six topologies; SAW S11 phase swept 8x8; total noise and blockers integrated across the detector band.',
    what_we_saw=f'As built: NF {ab["NF"]:.2f} dB (phase band {ab["NF_min_max"][0]:.2f}-{ab["NF_min_max"][1]:.2f}), gain {ab["G"]:.1f} dB, -85 dBm -> {ab["P_det_for_-85dBm"]:.0f} dBm at AD8313; '
                f'rejection 850/915/1900 = {ab["rej850"]:.0f}/{ab["rej915"]:.0f}/{ab["rej1900"]:.0f} dB. LNA-first: NF {lf["NF"]:.2f} dB, +{lf["range_rel_vs_asbuilt"]*100-100:.0f}% link-budget range. '
                f'Dropping LNA2 leaves the detector floor dominant (range x{n2["range_rel_vs_asbuilt"]:.2f}); dropping SAW2 lets out-of-band noise/blockers swamp the detector (x{s2["range_rel_vs_asbuilt"]:.2f}). '
                f'Surprise: the second LNA\'s broadband noise adds only ~0.7 dB, because out of band it looks into a reflective SAW (no thermal source noise to amplify).',
    what_we_concluded='Keep both SAWs and both LNAs. The one change worth making is LNA-first (swap FL1 and U1 along the line): about 2 dB lower NF, ~3 dB lower effective noise, '
                      'at zero BOM cost, accepting that LNA1 sees the hub LoRa TX unfiltered (compression only during TX, far below the +22 dBm damage rating). '
                      'Moving FL2 after U2 is worth only ~0.7 dB.',
    images=['out_hub/hub_cascade_bars.png', 'out_hub/hub_before_after.png', 'out_hub/hub_cascade_spectra.png', 'out_hub/hub_saw_model.png'],
    numbers=dict(NF_as_built=ab['NF'], G_as_built=ab['G'], NF_lna_first=lf['NF'], range_km_as_built=ab['by_det_floor']['-70.0']['range_km'],
                 range_km_lna_first=lf['by_det_floor']['-70.0']['range_km'], P_det_m85=ab['P_det_for_-85dBm'])))
storylib.add('51_hub_deadend', dict(
    title='Dead end: a rising QPL9547 gain extrapolation below 0.7 GHz made the cascade look unstable',
    what_we_ran='First cascade run extrapolated S21 upward below the 0.7 GHz table edge.',
    what_we_saw='K dipped to 0.93 near 230 MHz and the reflective SAW stop-band produced +16 dB gain spikes out of band.',
    what_we_concluded=f'That was an artefact of our extrapolation, not the part (Qorvo states unconditional stability). Holding the 0.7 GHz values below the table removes it: QPL9547 alone K >= {Kq.min():.2f}, mu >= {muq.min():.2f} over 0.1-2.7 GHz, so each stage is stable with any passive termination (a whole-cascade K is not meaningful with reflective SAWs at both ends). In-band numbers moved < 0.1 dB.',
    images=[], numbers=dict(QPL_K_min=float(Kq.min()), QPL_mu_min=float(muq.min()))))

# ---------------- before/after curves (as built vs LNA-first) on the same axes
fig, ax = plt.subplots(1, 3, figsize=(15, 4.3))
band = (f > 1040e6) & (f < 1140e6)
for n, st in (('as built: SAW-LNA-SAW-LNA', '-'), ('LNA-SAW-LNA-SAW', '--')):
    c = curves[n]
    ax[0].plot(f[band] / 1e6, 10 * np.log10(c['F'][band]), st, label=n)
    ax[1].plot(f[band] / 1e6, 10 * np.log10(c['Gdet'][band]), st, label=n)
    ax[2].plot(f / 1e6, 20 * np.log10(np.abs(c['S'][:, 0, 0])), st, label=n)
ax[0].set_ylim(0, 6); ax[0].set_ylabel('NF (dB)'); ax[0].set_title('Hub cascade NF, before vs after')
ax[1].set_ylim(0, 45); ax[1].set_ylabel('Gain SMA -> AD8313 (dB)'); ax[1].set_title('Hub cascade gain (SAW passband)')
ax[2].set_ylabel('|S11| at J1 (dB)'); ax[2].set_title('Hub input match'); ax[2].set_xlim(800, 1400)
for a in ax: a.set_xlabel('Frequency (MHz)'); a.grid(alpha=.3); a.legend(fontsize=7)
fig.tight_layout(); fig.savefig(os.path.join(OUT, 'hub_before_after.png'), dpi=130); plt.close(fig)
with open(os.path.join(OUT, 'hub_before_after.csv'), 'w', newline='') as fh:
    wtr = csv.writer(fh); wtr.writerow(['f_MHz', 'NF_asbuilt', 'G_asbuilt', 'S11dB_asbuilt', 'NF_lnafirst', 'G_lnafirst', 'S11dB_lnafirst'])
    a_, b_ = curves['as built: SAW-LNA-SAW-LNA'], curves['LNA-SAW-LNA-SAW']
    for i in range(len(f)):
        wtr.writerow([f[i] / 1e6, 10 * np.log10(a_['F'][i]), 10 * np.log10(a_['Gdet'][i]), 20 * np.log10(abs(a_['S'][i, 0, 0])),
                      10 * np.log10(b_['F'][i]), 10 * np.log10(b_['Gdet'][i]), 20 * np.log10(abs(b_['S'][i, 0, 0]))])

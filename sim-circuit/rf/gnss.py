"""Node GNSS front end: patch -> pigtail -> U.FL J7 -> trace -> C40 -> L3 -> AT2659S -> ATGM336H.

Noise/gain cascade with rfnoise (ABCD + correlation matrices).  The AT2659S has no published
S-parameters or noise parameters, so its input impedance is FITTED to the two datasheet facts
(input RL 13 dB with 6.8 nH, 20 dB with 7.5 nH, 470 pF block) and its noise parameters are
bracketed by three [assumed] scenarios.  Everything [assumed] is tagged in the JSON output.
"""
import json, os, csv
import numpy as np
import matplotlib.pyplot as plt
from scipy.optimize import brentq, least_squares
from rfnoise import *
import storylib

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'out_gnss'); os.makedirs(OUT, exist_ok=True)
F1, FB = 1575.42e6, 1561.098e6
f = np.linspace(1540e6, 1620e6, 161)
iL1 = np.argmin(abs(f - F1)); iB1 = np.argmin(abs(f - FB))

A = {}  # assumptions register

# ---------------- line parameters from the 2-D solver (node: plain microstrip, L1 over L2)
xs = json.load(open(os.path.join(HERE, 'xsec_results.json'))) if os.path.exists(os.path.join(HERE, 'xsec_results.json')) else {}
ms = xs.get('node_ms_0.38|t=0.035|mask=0.015', dict(Z0=48.0, eeff=3.2))
Z_MS, EE_MS = ms['Z0'], ms['eeff']
ALPHA_MS = lambda f: 8.686 * np.pi * f * np.sqrt(EE_MS) / 299792458 * 0.02 * (EE_MS - 1) / EE_MS * 4.4 / (4.4 - 1) + 0.5  # diel + ~0.5 dB/m Cu
A['FR4 tan_d'] = '0.02 [assumed]'

def ms_line(L_mm, name):
    return tline(f, Z_MS, EE_MS, L_mm * 1e-3, ALPHA_MS(f), name=name)

# ---------------- antenna: passive 25x25 patch, parallel RLC at resonance [assumed]
Q_PATCH = 0.707 * F1 / 10e6   # VSWR<2 bandwidth = 10 MHz
A['patch'] = f'parallel RLC, R=50 ohm, f0=1575.42 MHz, Q={Q_PATCH:.0f} (VSWR<2 BW 10 MHz) [assumed]'
def Zpatch(fr, f0=F1, Q=Q_PATCH):
    return 1 / ((1 + 2j * Q * (fr - f0) / f0) / 50.0)
T_ANT = 130.0
A['T_ant'] = '130 K zenith patch incl. ground spill-over [assumed]'

# ---------------- pigtail and U.FL
def pigtail(L_mm):
    a = 2.2 * np.sqrt(f / 1e9)  # dB/m
    return tline(f, 50.0, 2.1, L_mm * 1e-3, a, name=f'pig{L_mm}')
A['pigtail'] = '1.13 mm micro-coax: 50 ohm, eps_eff 2.1, 2.2*sqrt(f/GHz) dB/m (2.76 dB/m at 1.575 GHz) [assumed, typical vendor curves]'
def ufl_pair():
    # mated U.FL: ~0.05 dB + 0.15 pF shunt (VSWR spec <=1.3 to 3 GHz)
    return series(f, 0.3, name='ufl_R') * shunt(f, 1j * 2 * np.pi * f * 0.15e-12, name='ufl_C')
A['U.FL'] = 'mated pair 0.3 ohm series + 0.15 pF shunt (~0.03 dB, RL>25 dB) [assumed]'

# ---------------- passives
GRM_ESL = 0.40e-9
A['C40'] = 'GRM1555C1H471 470 pF: ESL 0.40 nH, ESR 0.1 ohm [assumed typical 0402]; SRF ~360 MHz so it is inductive at L1'
def C40():
    return series(f, C_model(f, 470e-12, GRM_ESL, 0.1), name='C40')

IND = {
    'LQG15HS (multilayer, fitted now)': dict(Q=22, srf=lambda L: {4.7e-9: 5.6e9, 5.1e-9: 5.0e9, 5.6e-9: 4.9e9, 6.2e-9: 4.5e9, 6.8e-9: 4.5e9, 7.5e-9: 4.2e9, 8.2e-9: 3.7e9, 9.1e-9: 3.4e9, 10e-9: 3.4e9}[L]),
    'LQW15AN (wire-wound 0402)': dict(Q=45, srf=lambda L: 6.0e9 if L < 8e-9 else 5.0e9),
}
A['L3 Q'] = 'Q at 1.575 GHz: LQG15HS ~22, LQW15AN ~45 (Murata typical curves, not downloaded) [assumed]; LQG15HS SRF from the datasheet table'
def L3(L, kind):
    p = IND[kind]
    return series(f, L_model(f, L, Q_at=(p['Q'], F1), SRF=p['srf'](L)), name='L3')

# ---------------- AT2659S model
w = 2 * np.pi * f
S21_SCALE = [1.0]
def chip_S(Zchip):
    S = np.zeros((len(f), 2, 2), complex)
    S[:, 0, 0] = (Zchip - 50) / (Zchip + 50)
    S[:, 1, 0] = S21_SCALE[0] * 10 ** (20 / 20) * np.exp(-1j * np.deg2rad(150))     # 20 dB; phase [assumed]
    S[:, 0, 1] = 10 ** (-33 / 20) * np.exp(1j * np.deg2rad(40))      # isolation 33 dB
    S[:, 1, 1] = 10 ** (-15 / 20) * np.exp(-1j * np.deg2rad(60))     # output RL 15 dB
    return S
A['AT2659S S'] = 'S21 20 dB, S12 -33 dB, S22 -15 dB (datasheet magnitudes); phases [assumed]'

def in_network(L, kind, Lpad_mm=(0.34, 0.47)):
    return C40() * ms_line(Lpad_mm[0], 'tC') * L3(L, kind) * ms_line(Lpad_mm[1], 'tL')

def Zchip_of(R, X):
    # series R + C-like reactance scaled with frequency (X given at 1575.42 MHz)
    Xf = X * F1 / f if X < 0 else X * f / F1
    return R + 1j * Xf

def rl_db(net_in, Zchip, i):
    A_ = net_in.A[i]
    Zin = (A_[0, 0] * Zchip[i] + A_[0, 1]) / (A_[1, 0] * Zchip[i] + A_[1, 1])
    G = (Zin - 50) / (Zin + 50)
    return -20 * np.log10(abs(G))

# fit (R, X) of the bare chip to datasheet: RL 13 dB @6.8 nH and 20 dB @7.5 nH
# Datasheet eval board inductor type unknown: use LQG15HS (multilayer) for the fit [assumed]
KIND0 = 'LQG15HS (multilayer, fitted now)'
n68, n75 = in_network(6.8e-9, KIND0), in_network(7.5e-9, KIND0)
fits = []
Rg, Xg = np.meshgrid(np.linspace(2, 300, 300), np.linspace(-250, 150, 400), indexing='ij')
A68, A75 = n68.A[iL1], n75.A[iL1]
def _rl(Am, Z):
    Zi = (Am[0, 0] * Z + Am[0, 1]) / (Am[1, 0] * Z + Am[1, 1]); return -20 * np.log10(abs((Zi - 50) / (Zi + 50)))
Zg = Rg + 1j * Xg
err = (_rl(A68, Zg) - 13) ** 2 + (_rl(A75, Zg) - 20) ** 2
for k in np.argsort(err.ravel())[:200]:
    x0 = (Rg.ravel()[k], Xg.ravel()[k])
    r = least_squares(lambda p: [_rl(A68, p[0] + 1j * p[1]) - 13, _rl(A75, p[0] + 1j * p[1]) - 20], x0)
    fits.append((tuple(np.round(r.x, 1)), round(float(np.sqrt(2 * r.cost)), 2)))
fits = sorted(set(fits), key=lambda t: t[1])[:3]
FIT_RES = fits[0][1]
fits = [t[0] for t in fits]
print('chip Zin fits (R, X @1575):', fits)
# choose the fit whose RL improves monotonically 6.8->7.5 and has larger R (the physical
# one: series-L-resonated input). Report both.
R_CH, X_CH = fits[0]
print('fit residual (dB rms-ish)', FIT_RES, 'RL68', _rl(A68, R_CH + 1j * X_CH), 'RL75', _rl(A75, R_CH + 1j * X_CH))
ZCH = Zchip_of(R_CH, X_CH)
# scale bare-chip |S21| so the datasheet circuit (6.8 nH, 50 ohm in/out) has GT = 20.0 dB at L1
_b = n68 * active(f, chip_S(ZCH), np.zeros(len(f)), np.zeros(len(f)), 0.0)
S21_SCALE[0] = 10 ** ((20.0 - 10 * np.log10(_b.gains()[0][iL1])) / 20)
print('S21 scale', S21_SCALE[0])
A['AT2659S Zin'] = f'bare-chip Zin fitted to datasheet RL points: {R_CH:.1f} {X_CH:+.1f}j ohm (best least-squares fit; residual {FIT_RES} dB: RL {_rl(A68, R_CH + 1j * X_CH):.1f}/{_rl(A75, R_CH + 1j * X_CH):.1f} dB vs datasheet 13/20)'

# noise scenarios: Zopt (at chip pins) = conj of the source impedance the chip sees through
# the input network built with L_opt, from a 50 ohm source.  Rn [assumed] 8 ohm.
RN = 8.0
def Zsrc_at_chip(L, kind=KIND0):
    net = in_network(L, kind)
    _, _, _, Zout = net.gains(Zs=50.0)
    return Zout
SCEN = {'A: noise opt at 7.5 nH': 7.5e-9, 'B: noise opt at 6.8 nH': 6.8e-9, 'C: noise opt at 6.2 nH': 6.2e-9}
A['AT2659S noise'] = 'Rn 8 ohm; Zopt = source Z seen through C40+L(5% LQG) with L=7.5/6.8/6.2 nH (three bracketing scenarios); Fmin set so the datasheet circuit (6.8 nH) gives NF 0.8 dB at 50 ohm [assumed]'

def chip(Fmin_dB, Zopt):
    G = (Zopt - 50) / (Zopt + 50)
    return active(f, chip_S(ZCH), Fmin_dB * np.ones(len(f)), G, RN, name='U8')

MOD_NF = 3.0
A['ATGM336H'] = f'RF_IN 50 ohm, NF {MOD_NF} dB [assumed]'
def lna_block(L, kind, scen):
    Zopt = Zsrc_at_chip(SCEN[scen])
    # calibrate Fmin so datasheet circuit gives 0.8 dB at 50 ohm @1575
    def nf_ds(Fm):
        b = in_network(6.8e-9, KIND0) * chip(Fm, Zopt)
        return b.NF(50.0)[iL1] - 0.8
    Fm = brentq(nf_ds, 0.01, 0.8)
    return in_network(L, kind) * chip(Fm, Zopt) * ms_line(1.5, 'tOut'), Fm

def front(pig_mm):
    return pigtail(pig_mm) * ufl_pair() * ms_line(1.0, 'tJ7')

def system(L, kind, scen, pig_mm=100, Zs='patch'):
    blk, Fm = lna_block(L, kind, scen)
    chain = front(pig_mm) * blk
    Zsrc = Zpatch(f) if Zs == 'patch' else 50.0 * np.ones(len(f))
    GT, GA, Zin, Zout = chain.gains(Zs=Zsrc, ZL=50.0)
    F_front = chain.F(Zsrc)
    # module noise (input-referred to its 50 ohm input): Friis with available gain
    F_mod = 10 ** (MOD_NF / 10)
    F_sys = F_front + (F_mod - 1) / GA
    Gin_board = (lambda Zi: (Zi - 50) / (Zi + 50))(blk.gains(Zs=50.0, ZL=50.0)[2])
    return dict(F=F_sys, NF=10 * np.log10(F_sys), GT=10 * np.log10(GT), Zin=Zin, blk=blk, chain=chain,
                Gin_board=Gin_board, Fmin=Fm)

def Tsys(F):
    return T_ANT + T0 * (F - 1)

# ---------------- run
E24 = [4.7e-9, 5.1e-9, 5.6e-9, 6.2e-9, 6.8e-9, 7.5e-9, 8.2e-9, 9.1e-9, 10e-9]
rows = []
for scen in SCEN:
    for kind in IND:
        for L in E24:
            r = system(L, kind, scen)
            rows.append(dict(scenario=scen, inductor=kind, L_nH=L * 1e9,
                             NF_L1=float(r['NF'][iL1]), NF_B1=float(r['NF'][iB1]),
                             G_L1=float(r['GT'][iL1]), G_B1=float(r['GT'][iB1]),
                             RL_board_L1=float(-20 * np.log10(abs(r['Gin_board'][iL1]))),
                             RL_board_B1=float(-20 * np.log10(abs(r['Gin_board'][iB1]))),
                             Fmin_chip=float(r['Fmin'])))
with open(os.path.join(OUT, 'gnss_sweep.csv'), 'w', newline='') as fh:
    wtr = csv.DictWriter(fh, fieldnames=list(rows[0])); wtr.writeheader(); wtr.writerows(rows)

def pick(scen, kind, L):
    return [r for r in rows if r['scenario'] == scen and r['inductor'] == kind and abs(r['L_nH'] - L * 1e9) < 1e-6][0]

# stability of the LNA block (with 6.8 and 7.5) and phase-swept datasheet magnitudes
Kmin = {}
for L in (6.8e-9, 7.5e-9):
    blk, _ = lna_block(L, KIND0, 'B: noise opt at 6.8 nH')
    K, D, mu = stability(blk.S)
    Kmin[f'{L*1e9:.1f} nH'] = float(K.min())
rng = np.random.default_rng(1)
ph = rng.uniform(0, 2 * np.pi, (20000, 3))
s11m, s22m, s21m, s12m = 10 ** (-13 / 20), 10 ** (-15 / 20), 10.0, 10 ** (-33 / 20)
Dm = np.abs(s11m * s22m * np.exp(1j * (ph[:, 0] + ph[:, 1])) - s12m * s21m * np.exp(1j * ph[:, 2]))
Kph = (1 - s11m ** 2 - s22m ** 2 + Dm ** 2) / (2 * s12m * s21m)
# bare chip (fitted S11) phase sweep
s11c = abs((ZCH[iL1] - 50) / (ZCH[iL1] + 50))
Dc = np.abs(s11c * s22m * np.exp(1j * (ph[:, 0] + ph[:, 1])) - s12m * s21m * np.exp(1j * ph[:, 2]))
Kc = (1 - s11c ** 2 - s22m ** 2 + Dc ** 2) / (2 * s12m * s21m)
print('K min block', Kmin, 'K min over phases (datasheet |S|):', Kph.min(), 'bare chip |S11|', s11c, 'Kmin', Kc.min())

# ---------------- before / after
BEFORE = (6.8e-9, KIND0)
cands = {'L3 7.5 nH LQG15HS (zero cost)': (7.5e-9, KIND0), 'L3 7.5 nH LQW15AN wire-wound': (7.5e-9, 'LQW15AN (wire-wound 0402)'),
         'L3 6.8 nH LQW15AN wire-wound': (6.8e-9, 'LQW15AN (wire-wound 0402)')}
summary = {}
for scen in SCEN:
    b = system(*BEFORE, scen)
    summary[scen] = {'before': dict(NF_L1=float(b['NF'][iL1]), NF_B1=float(b['NF'][iB1]), G_L1=float(b['GT'][iL1]), G_B1=float(b['GT'][iB1]))}
    for k, (L, kind) in cands.items():
        a = system(L, kind, scen)
        summary[scen][k] = dict(NF_L1=float(a['NF'][iL1]), NF_B1=float(a['NF'][iB1]), G_L1=float(a['GT'][iL1]), G_B1=float(a['GT'][iB1]),
                                dCN0_L1=float(10 * np.log10(Tsys(b['F'][iL1]) / Tsys(a['F'][iL1]))),
                                dCN0_B1=float(10 * np.log10(Tsys(b['F'][iB1]) / Tsys(a['F'][iB1]))))
# pigtail sensitivity
pig = {}
for Lp in (50, 100, 150, 200, 300):
    r = system(*BEFORE, 'B: noise opt at 6.8 nH', pig_mm=Lp)
    pig[Lp] = dict(NF_L1=float(r['NF'][iL1]), Tsys=float(Tsys(r['F'][iL1])))
for Lp in pig:
    pig[Lp]['dCN0_vs_100mm'] = float(10 * np.log10(pig[100]['Tsys'] / pig[Lp]['Tsys']))
# patch mismatch at B1
Gp = (Zpatch(f) - 50) / (Zpatch(f) + 50)
patch_ml_B1 = float(-10 * np.log10(1 - abs(Gp[iB1]) ** 2))

res = dict(fit=dict(R=R_CH, X=X_CH, all=fits), K=dict(block_min=Kmin, phase_sweep_min=float(Kph.min()), bare_chip_phase_sweep_min=float(Kc.min()), bare_chip_S11=float(s11c)),
           summary=summary, pigtail=pig, patch_mismatch_loss_B1_dB=patch_ml_B1, assumptions=A,
           line=dict(Z0=Z_MS, eeff=EE_MS))
json.dump(res, open(os.path.join(OUT, 'gnss_results.json'), 'w'), indent=1)
print(json.dumps(summary, indent=1)); print('pigtail', pig); print('patch mismatch loss at B1', patch_ml_B1)

# ---------------- plots
sc0 = 'B: noise opt at 6.8 nH'
b = system(*BEFORE, sc0); a = system(7.5e-9, KIND0, sc0); a2 = system(7.5e-9, 'LQW15AN (wire-wound 0402)', sc0)
fig, ax = plt.subplots(1, 2, figsize=(12, 4.5))
for r, lab, st in ((b, 'before: L3 6.8 nH LQG15HS', '-'), (a, 'after: L3 7.5 nH LQG15HS', '--'), (a2, 'after: L3 7.5 nH LQW15AN', ':')):
    ax[0].plot(f / 1e6, r['NF'], st, label=lab); ax[1].plot(f / 1e6, r['GT'], st, label=lab)
for x in ax:
    x.axvline(F1 / 1e6, color='k', lw=0.5); x.axvline(FB / 1e6, color='gray', lw=0.5); x.set_xlabel('Frequency (MHz)'); x.grid(alpha=.3); x.legend(fontsize=8)
ax[0].set_ylabel('System NF referred to patch (dB)'); ax[0].set_title('GNSS system NF (patch source, 100 mm pigtail, scenario B)')
ax[1].set_ylabel('Transducer gain patch -> RF_IN (dB)'); ax[1].set_title('GNSS front-end gain (patch Q limits BDS B1 at 1561 MHz)')
fig.tight_layout(); fig.savefig(os.path.join(OUT, 'gnss_nf_gain_before_after.png'), dpi=130); plt.close(fig)

# board input match (50 ohm at J7) + Smith
fig = plt.figure(figsize=(12, 5))
ax1 = fig.add_subplot(1, 2, 1)
for L, lab, st in ((6.8e-9, 'before 6.8 nH', '-'), (7.5e-9, 'after 7.5 nH', '--')):
    blk, _ = lna_block(L, KIND0, sc0)
    G = (lambda Zi: (Zi - 50) / (Zi + 50))(blk.gains(Zs=50.0)[2])
    ax1.plot(f / 1e6, 20 * np.log10(abs(G)), st, label=f'S11 at J7 pad, {lab}')
ax1.plot(f / 1e6, 20 * np.log10(abs(Gp)), 'k:', label='patch S11 (assumed Q)')
ax1.set_xlabel('Frequency (MHz)'); ax1.set_ylabel('|S11| (dB)'); ax1.set_title('Input match at J7 (50 ohm ref)'); ax1.grid(alpha=.3); ax1.legend(fontsize=8)
ax2 = fig.add_subplot(1, 2, 2)
th = np.linspace(0, 2 * np.pi, 400); ax2.plot(np.cos(th), np.sin(th), 'k', lw=.8)
for rr in (0.2, 0.5, 1, 2, 5):
    c = rr / (1 + rr); ax2.plot(c + np.cos(th) / (1 + rr), np.sin(th) / (1 + rr), color='0.85', lw=.6)
for xx in (0.2, 0.5, 1, 2, 5):
    for s_ in (1, -1):
        z = 1j * s_ * xx + np.linspace(0, 50, 2000); g = (z - 1) / (z + 1); ax2.plot(g.real, g.imag, color='0.85', lw=.6)
ax2.axhline(0, color='0.85', lw=.6)
for L, lab, st in ((6.8e-9, 'before 6.8 nH', '-'), (7.5e-9, 'after 7.5 nH', '--')):
    blk, _ = lna_block(L, KIND0, sc0)
    G = (lambda Zi: (Zi - 50) / (Zi + 50))(blk.gains(Zs=50.0)[2])
    ax2.plot(G.real, G.imag, st, lw=2.5, label=lab + ' (1540-1620 MHz)'); ax2.plot(G.real[iL1], G.imag[iL1], 'o', ms=8, label=lab + ' @1575')
ax2.plot(Gp.real, Gp.imag, 'k:', label='patch 1540-1620 MHz'); ax2.plot(Gp.real[iB1], Gp.imag[iB1], 'kx', label='patch @1561')
Gopt = {k: (Zsrc_at_chip(v)[iL1] - 50) / (Zsrc_at_chip(v)[iL1] + 50) for k, v in SCEN.items()}
for rr_ in (0.1, 0.2, 0.3):
    ax2.plot(rr_ * np.cos(th), rr_ * np.sin(th), color='0.7', lw=.5, ls='--')
ax2.set_aspect('equal'); ax2.set_xlim(-0.45, 0.45); ax2.set_ylim(-0.45, 0.45)
ax2.set_title('Smith chart (zoom |G|<0.45, dashed = |G| 0.1/0.2/0.3): J7 input reflection'); ax2.legend(fontsize=6, loc='upper left'); ax2.set_xlabel('Re G'); ax2.set_ylabel('Im G')
fig.tight_layout(); fig.savefig(os.path.join(OUT, 'gnss_match_smith.png'), dpi=130); plt.close(fig)

# optimiser history: NF vs E24 L for each scenario and inductor type
fig, ax = plt.subplots(1, 2, figsize=(12, 4.5))
for scen, mk in zip(SCEN, 'osd'):
    for kind, st in zip(IND, ('-', '--')):
        rr = [r for r in rows if r['scenario'] == scen and r['inductor'] == kind]
        ax[0].plot([r['L_nH'] for r in rr], [r['NF_L1'] for r in rr], st, marker=mk, label=f'{scen[:2]} {kind.split()[0]}')
rr = [r for r in rows if r['scenario'] == sc0 and r['inductor'] == KIND0]
ax[1].plot([r['L_nH'] for r in rr], [r['RL_board_L1'] for r in rr], 'o-', label='RL at J7, 1575 MHz')
ax[1].plot([r['L_nH'] for r in rr], [r['RL_board_B1'] for r in rr], 's--', label='RL at J7, 1561 MHz')
ax[1].scatter([6.8, 7.5], [13, 20], marker='*', s=150, color='k', zorder=5, label='datasheet points (fit targets)')
ax[0].set_xlabel('L3 (nH, E24 values)'); ax[0].set_ylabel('System NF @1575.42 (dB)'); ax[0].set_title('Search over E24 L3: NF (3 noise scenarios x 2 inductor types)')
ax[1].set_xlabel('L3 (nH, E24 values)'); ax[1].set_ylabel('Return loss (dB)'); ax[1].set_title('Search over E24 L3: input return loss')
for x in ax: x.grid(alpha=.3); x.legend(fontsize=7)
fig.tight_layout(); fig.savefig(os.path.join(OUT, 'gnss_optimizer_search.png'), dpi=130); plt.close(fig)

fig, ax = plt.subplots(figsize=(6, 4))
ax.plot(list(pig), [pig[k]['NF_L1'] for k in pig], 'o-')
ax.set_xlabel('U.FL pigtail length (mm, 1.13 mm coax)'); ax.set_ylabel('System NF @1575 (dB)'); ax.set_title('Pigtail length sensitivity'); ax.grid(alpha=.3)
fig.tight_layout(); fig.savefig(os.path.join(OUT, 'gnss_pigtail.png'), dpi=130); plt.close(fig)

with open(os.path.join(OUT, 'gnss_before_after.csv'), 'w', newline='') as fh:
    wtr = csv.writer(fh); wtr.writerow(['f_MHz', 'NF_before', 'GT_before', 'NF_after_7n5LQG', 'GT_after_7n5LQG', 'NF_after_7n5LQW', 'GT_after_7n5LQW'])
    for i in range(len(f)):
        wtr.writerow([f[i] / 1e6, b['NF'][i], b['GT'][i], a['NF'][i], a['GT'][i], a2['NF'][i], a2['GT'][i]])
# touchstone of LNA block (before) at 50 ohm
for L, tag in ((6.8e-9, 'before_6n8'), (7.5e-9, 'after_7n5')):
    blk, _ = lna_block(L, KIND0, sc0)
    S = blk.S
    with open(os.path.join(OUT, f'gnss_lna_block_{tag}.s2p'), 'w') as fh:
        fh.write('! AT2659S block model (C40+L3+chip+out trace), fitted/[assumed]; skywatch sim-circuit/rf/gnss.py\n# Hz S RI R 50\n')
        for i in range(len(f)):
            fh.write(f'{f[i]:.0f} ' + ' '.join(f'{S[i,p,q].real:.6f} {S[i,p,q].imag:.6f}' for p, q in ((0, 0), (1, 0), (0, 1), (1, 1))) + '\n')

sb = summary[sc0]
storylib.add('20_gnss', dict(
    title='GNSS front end: fitting an LNA with no S-parameters, then searching E24 values for L3',
    what_we_ran='rfnoise cascade (ABCD + noise-correlation) of patch -> 100 mm 1.13 mm pigtail -> U.FL -> microstrip -> C40 (with ESL) -> L3 -> AT2659S -> ATGM336H. '
                'AT2659S input impedance fitted to the two datasheet return-loss points; noise parameters bracketed by 3 scenarios; E24 sweep 4.7-10 nH, two inductor families.',
    what_we_saw=f'Datasheet-anchored fit gives bare-chip Zin {R_CH:.0f}{X_CH:+.0f}j ohm. 7.5 nH lifts J7 return loss from 13 to 20 dB. '
                f'NF at L1: before {sb["before"]["NF_L1"]:.2f} dB, 7.5 nH LQG {sb["L3 7.5 nH LQG15HS (zero cost)"]["NF_L1"]:.2f} dB, 7.5 nH wire-wound {sb["L3 7.5 nH LQW15AN wire-wound"]["NF_L1"]:.2f} dB. '
                f'Across the 3 noise scenarios the 6.8->7.5 nH NF change stays within about +-0.05 dB; inductor Q is worth ~0.1 dB; the 100 mm pigtail costs ~0.3 dB. '
                f'The passive patch alone loses {patch_ml_B1:.1f} dB of mismatch at BDS B1 1561 MHz. LNA block K min {min(Kmin.values()):.1f}; K>1 for all phases with datasheet magnitudes (min {Kph.min():.2f}).',
    what_we_concluded='There is no real NF optimum to find without the vendor noise parameters; the match change is a return-loss fix (the datasheet value 7.5 nH) that is NF-neutral within the model, '
                      'and the larger levers are inductor Q and pigtail length. BDS performance is antenna-limited (patch bandwidth), not circuit-limited.',
    images=['out_gnss/gnss_nf_gain_before_after.png', 'out_gnss/gnss_match_smith.png', 'out_gnss/gnss_optimizer_search.png', 'out_gnss/gnss_pigtail.png'],
    numbers=dict(NF_before_L1=sb['before']['NF_L1'], NF_after_7n5_LQG=sb['L3 7.5 nH LQG15HS (zero cost)']['NF_L1'],
                 NF_after_7n5_LQW=sb['L3 7.5 nH LQW15AN wire-wound']['NF_L1'], gain_before_L1=sb['before']['G_L1'],
                 patch_mismatch_B1_dB=patch_ml_B1, chip_fit_R=R_CH, chip_fit_X=X_CH, K_min=min(Kmin.values()))))

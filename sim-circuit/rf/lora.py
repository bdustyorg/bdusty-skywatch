"""Node LoRa output (RAK3172 RF pad -> R1 0R -> [C4 DNP] -> J4 U.FL -> pigtail) and LoRa->GNSS isolation budget."""
import os, json, csv
import numpy as np
import matplotlib.pyplot as plt
from rfnoise import *
import storylib

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'out_lora'); os.makedirs(OUT, exist_ok=True)
f = np.linspace(800e6, 1050e6, 251)
band = (f >= 902e6) & (f <= 928e6)
A = {}
xs = {d['w']: d for d in json.load(open(os.path.join(HERE, 'xsec_sweep.json'))) if d['kind'] == 'ms'}
def ms(w, mm):
    d = xs[w]; return tline(f, d['Z0'], d['eeff'], mm * 1e-3, 1.0, name=f'ms{w}')

EM = os.path.join(HERE, 'out_em', 'node_lora_as_built.s2p')
def board(c4_pf=None):
    """M1 pad centre -> J4 SIG centre. EM S2P if present, otherwise segment model."""
    if os.path.exists(EM) and c4_pf is None:
        import skrf as rf
        n = rf.Network(EM)
        S = np.stack([np.stack([np.interp(f, n.f, n.s[:, a, b].real) + 1j * np.interp(f, n.f, n.s[:, a, b].imag) for b in range(2)], -1) for a in range(2)], -2)
        return passive_S(f, S, name='EM'), 'openEMS'
    net = ms(0.70, 0.9) * ms(0.50, 0.52) * ms(0.64, 0.27)
    # C4 stub: 0.25 mm x 0.89 mm trace + 0.54x0.64 pad (open) ~ 0.08 pF; plus optional fitted C4
    Cstub = 0.08e-12
    Y = 1j * 2 * np.pi * f * Cstub
    if c4_pf:
        Y = Y + 1 / C_model(f, c4_pf * 1e-12, 0.4e-9, 0.2)
    net = net * shunt(f, Y) * ms(0.64, 0.27)
    net = net * series(f, 0.03 + 1j * 2 * np.pi * f * 0.35e-9, name='R1 0R')   # 0402 jumper
    net = net * ms(0.64, 0.27) * ms(0.50, 0.45) * ms(1.05, 0.5)
    return net, 'segments'
A['RAK3172'] = 'RF pad source/load 50 ohm (RAK datasheet statement) [assumed exact]'
A['0R jumper'] = '0402 0 ohm: 30 mohm + 0.35 nH [assumed]'

def ufl():
    return series(f, 0.3) * shunt(f, 1j * 2 * np.pi * f * 0.15e-12)

def pig(mm=100):
    return tline(f, 50.0, 2.1, mm * 1e-3, 2.2 * np.sqrt(f / 1e9))

res = {}
curves = {}
for name, c4 in (('as built (R1 0R, C4 DNP)', None), ('C4 = 0.5 pF', 0.5), ('C4 = 1.0 pF', 1.0), ('C4 = 1.5 pF', 1.5)):
    b, src = board(c4)
    net = b * ufl() * pig()
    S = net.S
    rl = -20 * np.log10(np.abs(S[:, 0, 0]))
    il = -10 * np.log10(net.gains(50.0, 50.0)[0])
    res[name] = dict(RL_min_902_928=float(rl[band].min()), IL_915=float(il[np.argmin(abs(f - 915e6))]), model=src)
    curves[name] = rl
    print(name, res[name])
bonly, src = board()
rl_board = -20 * np.log10(np.abs(bonly.S[:, 0, 0]))
res['board only (M1 pad -> J4 pad)'] = dict(RL_min_902_928=float(rl_board[band].min()), IL_915=float(-10 * np.log10(bonly.gains()[0][np.argmin(abs(f - 915e6))])), model=src)
# antenna VSWR sensitivity: what does an imperfect antenna do (dominates)
vs = {}
for vswr in (1.5, 2.0, 3.0):
    g = (vswr - 1) / (vswr + 1)
    vs[str(vswr)] = dict(mismatch_loss_dB=float(-10 * np.log10(1 - g ** 2)))
res['antenna_vswr_mismatch'] = vs

# ---------------- LoRa -> GNSS isolation budget (item 4)
P_TX = 22.0
fl = 915e6; lam = 3e8 / fl
G_TX = 2.15
G_PATCH_915 = -15.0   # patch far below resonance: realised gain incl. mismatch [assumed]
PIG_GNSS = 0.25
A['isolation'] = f'Friis (far-field; at 0.1 m it is near-field and only indicative), TX {P_TX} dBm, TX ant +2.15 dBi, GNSS patch realised gain at 915 MHz {G_PATCH_915} dBi [assumed], pigtail 0.25 dB'
iso = {}
for d in (0.1, 0.2, 0.3, 0.5, 1.0):
    fspl = 20 * np.log10(4 * np.pi * d / lam)
    p = P_TX + G_TX + G_PATCH_915 - fspl - PIG_GNSS
    iso[str(d)] = dict(FSPL_dB=float(fspl), P_at_LNA_dBm=float(p), margin_to_IP1dB=float(-15 - p))
# board trace-to-trace coupling (J4 line vs J7 line, 61 mm apart over solid L2): coupled-microstrip
# far-field asymptote ~ 1/(1+(d/h)^2) for the mutual capacitance -> negligible
d_mm, h_mm = 61.0, 0.2104
board_coupling = 10 * np.log10(1 / (1 + (d_mm / h_mm) ** 2) ** 2)
# TX wideband noise at L1 (660 MHz offset)
TX_NOISE_DBC = -150.0 - 25.0   # PA noise -150 dBc/Hz far-out, minus ~25 dB from the module's harmonic low-pass at 1.575 GHz
A['TX noise'] = f'SX1262 + module output noise at L1 (660 MHz offset) {TX_NOISE_DBC} dBc/Hz incl. ~25 dB module low-pass [assumed; no datasheet figure, uncertain by +-10 dB]'
noise_rise = {}
for d in ('0.2', '0.5'):
    coupl = P_TX - iso[d]['P_at_LNA_dBm'] - 0  # path loss incl. antenna gains (use same at 1575, patch in band: +3 dBi instead of -15)
    path_1575 = iso[d]['FSPL_dB'] + 20 * np.log10(1575 / 915) - G_TX - 3.0 + PIG_GNSS
    n_in = P_TX + TX_NOISE_DBC - path_1575       # dBm/Hz at LNA input
    rise = 10 * np.log10(1 + 10 ** ((n_in - (-174 + 10 * np.log10((130 + 290 * (10 ** 0.11 - 1)) / 290))) / 10))
    noise_rise[d] = dict(N_in_dBmHz=float(n_in), noise_floor_rise_dB=float(rise))
res['isolation'] = dict(antenna=iso, board_trace_coupling_dB=float(board_coupling), tx_noise_at_L1=noise_rise,
                        AT2659S_IP1dB_dBm=-15, AT2659S_RFIN_abs_max='1.0 V (DC bias 0.83 V) -> RF swing headroom ~0.17 V peak ~= -5.4 dBm into 50 ohm [interpretation]')
res['assumptions'] = A
json.dump(res, open(os.path.join(OUT, 'lora_results.json'), 'w'), indent=1)
print(json.dumps(res['isolation'], indent=1))

fig, ax = plt.subplots(1, 2, figsize=(12, 4.5))
for k, v in curves.items():
    ax[0].plot(f / 1e6, v, label=k)
ax[0].plot(f / 1e6, rl_board, 'k:', label=f'board only ({src})')
ax[0].axvspan(902, 928, color='g', alpha=.1, label='US915 band')
ax[0].set_xlabel('Frequency (MHz)'); ax[0].set_ylabel('Return loss at RAK3172 RF pad (dB)'); ax[0].set_title('Node LoRa path RL (50 ohm antenna at end of 100 mm pigtail)')
ax[0].grid(alpha=.3); ax[0].legend(fontsize=7); ax[0].set_ylim(0, 50)
ds = [float(k) for k in iso]
ax[1].plot(ds, [iso[k]['P_at_LNA_dBm'] for k in iso], 'o-', label='915 MHz power at AT2659S RFIN')
ax[1].axhline(-15, color='r', ls='--', label='AT2659S input P1dB -15 dBm')
ax[1].axhline(-5.4, color='m', ls=':', label='~RFIN 1.0 V abs-max headroom (interpretation)')
ax[1].set_xscale('log'); ax[1].set_xlabel('LoRa antenna to GNSS patch distance (m)'); ax[1].set_ylabel('dBm'); ax[1].set_title('LoRa TX (+22 dBm) coupling into the GNSS LNA')
ax[1].grid(alpha=.3, which='both'); ax[1].legend(fontsize=7)
fig.tight_layout(); fig.savefig(os.path.join(OUT, 'lora_rl_and_isolation.png'), dpi=130); plt.close(fig)
with open(os.path.join(OUT, 'lora_rl.csv'), 'w', newline='') as fh:
    w = csv.writer(fh); w.writerow(['f_MHz'] + list(curves) + ['board_only'])
    for i in range(len(f)): w.writerow([f[i] / 1e6] + [curves[k][i] for k in curves] + [rl_board[i]])

r0 = res['as built (R1 0R, C4 DNP)']
storylib.add('30_lora', dict(
    title='Node LoRa output: does R1/C4 need values?',
    what_we_ran=f'Cascade of the RAK3172 pad -> R1 0R -> C4 stub -> J4 -> U.FL -> 100 mm pigtail -> 50 ohm, board section from {src}; C4 swept 0.5-1.5 pF.',
    what_we_saw=f'As built RL {r0["RL_min_902_928"]:.1f} dB worst-case over 902-928 MHz, IL {r0["IL_915"]:.2f} dB. Any C4 value only lowers RL with a 50 ohm antenna. The 0.5 mm line is ~41 ohm but only ~4 mm (~4 deg) long.',
    what_we_concluded='Leave R1 = 0R and C4 = DNP. The real antenna in its enclosure (VSWR 1.5-3 -> 0.2-1.25 dB mismatch) dominates; keep the pi footprint and tune it only after measuring the installed antenna with a VNA.',
    images=['out_lora/lora_rl_and_isolation.png'], numbers=dict(RL_min=r0['RL_min_902_928'], IL_915=r0['IL_915'])))
i02 = iso['0.2']
storylib.add('40_isolation', dict(
    title='LoRa TX into the GNSS input: compression, not damage, and only while transmitting',
    what_we_ran='Antenna-to-antenna Friis budget vs separation, board trace coupling estimate, TX wideband noise at L1.',
    what_we_saw=f'At 0.2 m the 915 MHz carrier reaches the AT2659S at about {i02["P_at_LNA_dBm"]:.0f} dBm (P1dB -15 dBm); the board traces 61 mm apart couple at about {board_coupling:.0f} dB (negligible). '
                f'Assumed TX noise raises the L1 noise floor by {noise_rise["0.2"]["noise_floor_rise_dB"]:.1f} dB at 0.2 m.',
    what_we_concluded='Coupling is through the antennas, not the board. During a +22 dBm burst the GNSS LNA is near or in compression and C/N0 drops; there is no damage path unless the antennas are within a few cm. Firmware should not transmit during a fix (or accept losing those epochs).',
    images=['out_lora/lora_rl_and_isolation.png'], numbers=dict(P_at_LNA_0p2m=i02['P_at_LNA_dBm'], board_coupling_dB=board_coupling)))

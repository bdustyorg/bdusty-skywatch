"""Post-process openEMS runs: Z0/eps_eff table, convergence plots, S-parameter plots, E-field snapshots, story steps."""
import os, json, glob
import numpy as np
import matplotlib.pyplot as plt
import storylib

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'out_em')
SIMS = os.path.join(HERE, 'em_sims')
xs = json.load(open(os.path.join(HERE, 'xsec_results.json')))
xsw = json.load(open(os.path.join(HERE, 'xsec_sweep.json')))
summary = {}

def load(n):
    p = os.path.join(OUT, n)
    return json.load(open(p)) if os.path.exists(p) else None

# ---------- straight lines
lines = {os.path.basename(p)[5:-5]: json.load(open(p)) for p in sorted(glob.glob(os.path.join(OUT, 'line_*.json')))}
two_d = {'gcpw': xs['hub_gcpw_0.36_0.20|t=0.0|mask=0.0'], 'gcpw_fence': xs['hub_gcpw_0.36_0.20|t=0.0|mask=0.0'], 'ms038': xs['node_ms_0.38|t=0.0|mask=0.0']}
two_d_full = {'gcpw': xs['hub_gcpw_0.36_0.20|t=0.035|mask=0.015'], 'gcpw_fence': xs['hub_gcpw_0.36_0.20|t=0.035|mask=0.015'], 'ms038': xs['node_ms_0.38|t=0.035|mask=0.015']}
if lines:
    fig, ax = plt.subplots(1, 2, figsize=(12, 4.5))
    for k, r in lines.items():
        f = np.array(r['f']) / 1e9
        ax[0].plot(f, r['Z0_re'], label=f'{k} ({r["ncell"]/1e3:.0f}k cells)')
        ax[1].plot(f, r['eeff'], label=k)
        case = r['case']
        summary.setdefault('lines', {})[k] = dict(Z0_1090_3D_t0=r['Z0_1090'], Z0_1575_3D_t0=r['Z0_1575'], eeff_1090=r['eeff_1090'],
                                                   Z0_2D_t0=two_d.get(case, {}).get('Z0'), Z0_2D_with_Cu_and_mask=two_d_full.get(case, {}).get('Z0'),
                                                   loss_dB_per_mm_1090=r['s21_dB_per_mm_1090'], runtime_s=r['runtime_s'])
    for case, v in two_d.items():
        ax[0].axhline(v['Z0'], ls=':', lw=1, color='k')
    ax[0].set_xlabel('Frequency (GHz)'); ax[0].set_ylabel('Line impedance Re(Z0) (ohm)'); ax[0].set_title('openEMS MSL-port Z0 (zero-thickness Cu); dotted = 2-D solver t=0')
    ax[1].set_xlabel('Frequency (GHz)'); ax[1].set_ylabel('eps_eff'); ax[1].set_title('Effective permittivity from port beta')
    for a in ax: a.grid(alpha=.3); a.legend(fontsize=7)
    ax[0].set_ylim(40, 60)
    fig.tight_layout(); fig.savefig(os.path.join(OUT, 'em_line_z0.png'), dpi=130); plt.close(fig)

    # convergence: mesh refinement + time-domain decay
    fig, ax = plt.subplots(1, 3, figsize=(15, 4.2))
    conv = [(r['fine'], r['Z0_1090'], r['ncell']) for k, r in lines.items() if r['case'] == 'gcpw']
    conv.sort()
    if conv:
        ax[0].plot([c[0] for c in conv], [c[1] for c in conv], 'o-', label='openEMS 3-D, Z0 @1.09 GHz')
        ax[0].axhline(two_d['gcpw']['Z0'], color='k', ls=':', label='2-D solver (t=0)')
        ax[0].invert_xaxis(); ax[0].set_xlabel('edge mesh step (mm)'); ax[0].set_ylabel('Z0 (ohm)'); ax[0].set_title('Mesh convergence, GCPW 0.36/0.20'); ax[0].legend(fontsize=7)
        summary['mesh_convergence'] = conv
    for k, r in lines.items():
        t = np.array(r['t']) * 1e9; u = np.abs(np.array(r['u']))
        ax[1].semilogy(t, u / u.max() + 1e-9, label=k)
    ax[1].set_xlabel('time (ns)'); ax[1].set_ylabel('|port-1 voltage| (normalised)'); ax[1].set_title('Time-domain decay (end criterion 1e-5 energy)'); ax[1].legend(fontsize=7)
    # 2-D solver domain/grid convergence
    d2 = [('halfwidth 2, top 1.5', next(d['Z0'] for d in xsw if d['kind'] == 'gcpw' and d['w'] == 0.36 and d['gap'] == 0.2)),
          ('halfwidth 3, top 2.5', xs['hub_gcpw_0.36_0.20|t=0.035|mask=0.015']['Z0'])]
    ax[2].bar([a for a, _ in d2], [b for _, b in d2]); ax[2].set_ylim(45, 47); ax[2].set_ylabel('Z0 (ohm)'); ax[2].set_title('2-D solver domain-size check (GCPW, Cu+mask)')
    summary['xsec_domain_check'] = d2
    for a in ax: a.grid(alpha=.3)
    fig.tight_layout(); fig.savefig(os.path.join(OUT, 'em_convergence.png'), dpi=130); plt.close(fig)

# ---------- board runs
boards = {os.path.basename(p)[:-5]: json.load(open(p)) for p in glob.glob(os.path.join(OUT, '*_as_built.json')) + glob.glob(os.path.join(OUT, '*_l2void.json'))}
if boards:
    fig, ax = plt.subplots(1, 2, figsize=(12, 4.5))
    for k, r in sorted(boards.items()):
        f = np.array(r['f']) / 1e9
        ax[0].plot(f, r['s11_dB'], label=k); ax[1].plot(f, r['s21_dB'], label=k)
        i = {fq: int(np.argmin(abs(f - fq))) for fq in (0.915, 1.09, 1.575)}
        summary.setdefault('boards', {})[k] = {f'S11_dB_{fq}': r['s11_dB'][j] for fq, j in i.items()} | {f'S21_dB_{fq}': r['s21_dB'][j] for fq, j in i.items()} | dict(runtime_s=r['runtime_s'], ncell=r['ncell'])
    for fq in (0.915, 1.09, 1.575):
        for a in ax: a.axvline(fq, color='k', lw=.5, ls=':')
    ax[0].set_ylabel('|S11| (dB)'); ax[1].set_ylabel('|S21| (dB)'); ax[0].set_title('Real-copper EM: input reflection (50 ohm ports)'); ax[1].set_title('Real-copper EM: transmission')
    ax[1].set_ylim(-1.5, 0.1)
    for a in ax: a.set_xlabel('Frequency (GHz)'); a.grid(alpha=.3); a.legend(fontsize=7)
    fig.tight_layout(); fig.savefig(os.path.join(OUT, 'em_board_sparams.png'), dpi=130); plt.close(fig)

# ---------- E-field snapshots
def efield(job):
    import h5py
    p = os.path.join(SIMS, job, 'Ef.h5')
    if not os.path.exists(p):
        return None
    with h5py.File(p, 'r') as h:
        x = np.array(h['Mesh/x']); y = np.array(h['Mesh/y'])
        fd = h['FieldData/FD']
        re = np.array(fd['f0_real']); im = np.array(fd['f0_imag'])
    E = re + 1j * im
    # shape: (component, ...) or (..., component); find the axis of length 3
    ax3 = [i for i, s in enumerate(E.shape) if s == 3][0]
    E = np.moveaxis(E, ax3, 0)
    mag = np.sqrt(np.sum(np.abs(E) ** 2, axis=0)).squeeze()
    if mag.shape != (len(x), len(y)):
        mag = mag.T
    return x * 1e3 if x.max() < 1 else x, y * 1e3 if y.max() < 1 else y, mag
for job in sorted(os.listdir(SIMS)) if os.path.isdir(SIMS) else []:
    r = efield(job)
    if r is None:
        continue
    x, y, mag = r
    fig, ax = plt.subplots(figsize=(10, 5.5))
    pc = ax.pcolormesh(x, y, 20 * np.log10(mag.T / mag.max() + 1e-6), shading='auto', cmap='inferno', vmin=-40, vmax=0)
    fig.colorbar(pc, label='|E| (dB re max)')
    ax.set_aspect('equal'); ax.set_xlabel('x (mm)'); ax.set_ylabel('y (mm)')
    ax.set_title(f'{job}: |E| in the prepreg (z = h/2) at the band frequency')
    fig.tight_layout(); fig.savefig(os.path.join(OUT, f'efield_{job}.png'), dpi=130); plt.close(fig)
    summary.setdefault('efield_images', []).append(f'out_em/efield_{job}.png')

json.dump(summary, open(os.path.join(OUT, 'em_summary.json'), 'w'), indent=1, default=float)
print(json.dumps(summary, indent=1, default=float))

# ---------- story steps (EM)
L = summary.get('lines', {})
B = summary.get('boards', {})
def gl(k, f='Z0_1090_3D_t0'):
    return L.get(k, {}).get(f, float('nan'))
if L:
    storylib.add('60_em_lines', dict(
        title='openEMS straight lines: Z0/eps_eff from the MSL-port probes, and the via-fence A/B',
        what_we_ran='em_line.py: 24 mm lines, PML ends, MSL ports (line impedance from the 3-probe voltage/current method), zero-thickness copper; '
                    'GCPW 0.36/0.20 without and with 2 mm-pitch stitching rows at +-1.5 mm; node 0.38 mm microstrip; mesh refinement 0.02 -> 0.01 mm core.',
        what_we_saw=f'GCPW: {gl("gcpw_r0.03"):.1f} ohm 3-D vs {two_d["gcpw"]["Z0"]:.1f} ohm 2-D (t=0); eps_eff {gl("gcpw_r0.03","eeff_1090"):.2f} vs {two_d["gcpw"]["eeff"]:.2f}. '
                    f'With the stitching rows: {gl("gcpw_fence_r0.03"):.1f} ohm, loss {L.get("gcpw_fence_r0.03",{}).get("loss_dB_per_mm_1090",float("nan")):.4f} vs {L.get("gcpw_r0.03",{}).get("loss_dB_per_mm_1090",float("nan")):.4f} dB/mm. '
                    f'Microstrip 0.38: {gl("ms038_r0.03"):.1f} ohm vs {two_d["ms038"]["Z0"]:.1f} 2-D. Refined mesh: {gl("gcpw_r0.01"):.1f} ohm.',
        what_we_concluded='3-D and 2-D agree to ~2% once the gap is meshed properly, so the 2-D numbers with copper and mask (46.2 / 48.3 / 41.3 ohm) are trustworthy. '
                          'Stitching vias beside the line change nothing measurable at 1.09 GHz (2 mm pitch is ~lambda/75; even the as-built sparse vias are far below lambda/20 = 7 mm).',
        images=['out_em/em_line_z0.png', 'out_em/em_convergence.png', 'out_em/geom_line_gcpw_fence_r0.03.png'],
        numbers=dict(Z0_gcpw_3D=gl('gcpw_r0.03'), Z0_gcpw_fence_3D=gl('gcpw_fence_r0.03'), Z0_ms038_3D=gl('ms038_r0.03'), Z0_gcpw_fine=gl('gcpw_r0.01'))))
    storylib.add('61_em_deadend', dict(
        title='Dead ends in the EM setup: thick-copper MSL ports and an under-meshed gap',
        what_we_ran='First line runs used 35 um copper boxes with the stock MSL port, then a smoothing routine that left only 1-2 cells across the 0.2 mm gap.',
        what_we_saw='Thick copper: 80 ohm (the port current probe is a line at z=h and misses the current on the strip top). Coarse gap: Z0 50.0 ohm but eps_eff 3.56 vs 3.18 expected; '
                    'our own grading routine then over-refined to 387 lines. ',
        what_we_concluded='Use zero-thickness copper for port-based Z0 extraction and take the thickness/mask correction from the 2-D solver; mesh the gap with an edge-aligned uniform core '
                          '(0.02 mm = gap/10) and CSXCAD SmoothMeshLines outside. A right Z0 with a wrong eps_eff was the tell.',
        images=[], numbers={}))
if B:
    lb, lv = B.get('hub_launch_as_built', {}), B.get('hub_launch_l2void', {})
    nl = B.get('node_lora_as_built', {})
    storylib.add('62_em_launch', dict(
        title='Real copper: the hub SMA launch and the node LoRa path',
        what_we_ran='em_board.py on circuit.json copper (35 um pads/traces, L1 pour with openings, GND vias), lumped 50 ohm ports at the SMA pad end and at FL1.IN; '
                    'variant with L2 voided under the 4.8 x 1.2 mm SMA signal pad (reference drops to L4). Node: RAK3172 RF pad -> R1 (0R bridged) -> J4 pad with the open C4 stub.',
        what_we_saw=f'Hub launch S11 at 1.09 GHz: {lb.get("S11_dB_1.09", float("nan")):.1f} dB as built, {lv.get("S11_dB_1.09", float("nan")):.1f} dB with the L2 void; '
                    f'S21 {lb.get("S21_dB_1.09", float("nan")):.2f} / {lv.get("S21_dB_1.09", float("nan")):.2f} dB. Node LoRa path S11 at 915 MHz {nl.get("S11_dB_0.915", float("nan")):.1f} dB, S21 {nl.get("S21_dB_0.915", float("nan")):.2f} dB.',
        what_we_concluded='The 4.8 x 1.2 mm SMA pad is a ~21 ohm capacitive section (Zin ~38-j17 ohm at 1.09 GHz): the largest reflection in the hub chain. '
                          'Voiding L2 under it fixes the match (S11 -32 dB) but in the cascade it buys no NF (2.59 -> 2.68 dB as-built order; the extra core/radiation loss offsets the 0.23 dB mismatch), so it is reported, not proposed. '
                          'Dead end on the way: the first void run left port 1 returning to the voided L2 (S11 = 0 dB); the port now returns to L4. Earlier, MUR boundaries let the launch model diverge (port voltage grew to 1e6 V); PML side walls fixed it. '
                          'The node LoRa copper is slightly capacitive (46-j10 ohm, S11 -19 dB, |S21| -0.10 dB): transparent at 915 MHz; a shunt C4 would only add capacitance.',
        images=['out_em/geom_hub_launch_as_built.png', 'out_em/em_board_sparams.png'] + summary.get('efield_images', []),
        numbers=dict(launch_S11_asbuilt=lb.get('S11_dB_1.09'), launch_S11_l2void=lv.get('S11_dB_1.09'), lora_S11=nl.get('S11_dB_0.915'))))
json.dump(summary, open(os.path.join(OUT, 'em_summary.json'), 'w'), indent=1, default=float)

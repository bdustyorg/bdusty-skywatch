"""openEMS straight-line runs: Z0 and eps_eff from MSL-port probes (line impedance ZL, beta).

usage: python3 em_line.py <case> [fine]
cases: gcpw (0.36/0.20 as built, no stitching), gcpw_fence (with the 2 mm-pitch rows at +-1.5 mm),
       gcpw_030 (proposal 0.30/0.20), ms038 (node 0.38 microstrip), ms034 (proposal)
"""
import sys, os, json
import numpy as np
import em_lib as E

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, 'em_sims')
OUT = os.path.join(HERE, 'out_em'); os.makedirs(OUT, exist_ok=True)
case = sys.argv[1]
fine = float(sys.argv[2]) if len(sys.argv) > 2 else 0.03
CASES = {
    'gcpw': dict(w=0.36, gap=0.20, fence=False), 'gcpw_fence': dict(w=0.36, gap=0.20, fence=True),
    'gcpw_030': dict(w=0.30, gap=0.20, fence=True), 'ms038': dict(w=0.38, gap=None, fence=False),
    'ms034': dict(w=0.34, gap=None, fence=False),
}
c = CASES[case]
w, gap = c['w'], c['gap']
L = 24.0
W = 6.0
tag = f'{case}_r{fine:g}'
m = E.Model('line_' + tag, ROOT, (0, L, -W / 2, W / 2), bc_x=('PML_8', 'PML_8'), endcrit=1e-5, t=0.0)  # zero-thickness: MSL-port current probe is a line at z=H
m.substrate(0, L, -W / 2, W / 2)
m.rect(0, -w / 2, L, w / 2, 'trace', mesh=False)
yl = [-w / 2, w / 2]
if gap is not None:
    g0 = w / 2 + gap
    m.rect(0, g0, L, W / 2, 'gnd', mesh=False); m.rect(0, -W / 2, L, -g0, 'gnd', mesh=False)
    yl += [g0, -g0]
    if c['fence']:
        for x in np.arange(1.0, L, 2.0):
            for y in (1.5, -1.5):
                m.via(x, y, 0.3)
        yl += [1.35, 1.5, 1.65, -1.35, -1.5, -1.65]
m.yl += yl
# uniform core grid aligned with the strip and gap edges (no 1/3-rule slivers)
edges = [w / 2] + ([w / 2 + gap] if gap is not None else [])
core = next(c for c in (0.02, 0.025, 0.019, 0.0175, 0.015) if all(abs(e / c - round(e / c)) < 1e-6 for e in edges))
if fine < 0.03:
    core /= 2
m.yl += list(np.round(np.arange(-round(0.6 / core) * core, 0.6 + 1e-9, core), 6))
print('core step', core)
m.build_mesh(fine, maxres_xy=0.2)
# x mesh: uniform
m.xs = np.round(np.arange(0, L + 1e-9, 0.1 if fine >= 0.03 else 0.05), 5)
if c['fence']:
    m.xs = np.unique(np.concatenate([m.xs, np.arange(1.0, L, 2.0) - 0.15, np.arange(1.0, L, 2.0) + 0.15]))
freqs = np.linspace(0.5e9, 3e9, 101)
ncell = m.apply_mesh()
p1 = m.msl_port(0, 6, w, 0, excite=1, feed_shift=1.0, meas_shift=4.0)
p2 = m.msl_port(L, L - 6, w, 0, excite=0, meas_shift=4.0)
E.plot_geometry(m, os.path.join(OUT, f'geom_line_{tag}.png'), f'openEMS straight line: {case} (w={w}, gap={gap})', zoom=(0, 8, -3, 3))
import time
t0 = time.time()
os.makedirs(m.path, exist_ok=True)
if 'post' not in sys.argv:
    m.FDTD.Run(m.path, cleanup=True, numThreads=E.NTHREADS, verbose=0)
dt = time.time() - t0
for p in (p1, p2):
    p.CalcPort(m.path, freqs)
ZL = p1.Z_ref
beta = p1.beta
eeff = (np.real(beta) * E.C0 / (2 * np.pi * freqs)) ** 2
for p in (p1, p2):
    p.CalcPort(m.path, freqs, ref_impedance=50.0 * np.ones(len(freqs)))
s11 = p1.uf_ref / p1.uf_inc; s21 = p2.uf_ref / p1.uf_inc
i109 = np.argmin(abs(freqs - 1.09e9)); i157 = np.argmin(abs(freqs - 1.575e9))
# time-domain convergence trace of port 1 voltage (energy decay)
ut = p1.u_data.ui_time[0], p1.u_data.ui_val[0]
res = dict(case=case, fine=fine, ncell=ncell, runtime_s=dt, f=freqs.tolist(), Z0_re=np.real(ZL).tolist(), Z0_im=np.imag(ZL).tolist(), eeff=eeff.tolist(),
           s11=[[float(v.real), float(v.imag)] for v in s11], s21=[[float(v.real), float(v.imag)] for v in s21],
           Z0_1090=float(np.real(ZL[i109])), Z0_1575=float(np.real(ZL[i157])), eeff_1090=float(eeff[i109]),
           s21_dB_per_mm_1090=float(20 * np.log10(abs(s21[i109])) / (L - 2 * 4.0 - 2 * 0)),
           t=np.asarray(ut[0]).tolist()[::20], u=np.asarray(ut[1]).tolist()[::20])
json.dump(res, open(os.path.join(OUT, f'line_{tag}.json'), 'w'))
print(case, fine, 'cells', ncell, 'time %.0fs' % dt, 'Z0@1.09 %.2f  Z0@1.575 %.2f  eeff %.3f' % (res['Z0_1090'], res['Z0_1575'], res['eeff_1090']))

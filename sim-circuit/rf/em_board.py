"""openEMS on real copper from circuit.json (via geom_*.json from extract_geom.py).

usage: python3 em_board.py <job> [variant]
jobs:
  hub_launch   J1 edge-SMA pad -> 0.36 mm GCPW -> FL1.IN pad; ports: lumped at the SMA pad end, lumped at FL1.IN.
               variants: as_built | l2void (L2 cut out under the J1 signal pad, reference becomes L4)
  node_lora    M1 RF pad -> R1 (0R, bridged) -> J4 SIG pad, with the DNP C4 pad stub; no L1 pour on the node.
  node_gnss    J7 SIG -> C40 pads -> L3 pads -> U8 RFIN with C40 and L3 bridged (copper-only discontinuity check).
"""
import sys, os, json, time
import numpy as np
import em_lib as E

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, 'em_sims')
OUT = os.path.join(HERE, 'out_em'); os.makedirs(OUT, exist_ok=True)
job = sys.argv[1]
variant = sys.argv[2] if len(sys.argv) > 2 else 'as_built'

JOBS = {
    'hub_launch': dict(geom='geom_hub_1090.json', box=(36.6, 50.5, -19.0, -9.0), edge=48.0, yc=-14.0,
                       ports=[('lumped', (47.30, -14.25, 47.50, -13.75)), ('lumped', (39.36, -14.2, 39.56, -13.8))],
                       comps=['J1', 'FL1'], fdump=1.09e9),
    'node_lora': dict(geom='geom_node_lora.json', box=(2.6, 11.4, 4.6, 15.4), edge=None, yc=None,
                      ports=[('lumped', (6.55, 7.0, 6.95, 7.2)), ('lumped', (6.55, 11.25, 6.95, 11.45))],
                      comps=['M1', 'R1', 'C4', 'J4'], bridge=[(6.5, 9.09, 7.0, 10.11)], fdump=0.915e9),
    'node_gnss': dict(geom='geom_node_gnss.json', box=(55.6, 64.8, -15.2, -9.2), edge=None, yc=-12.2,
                      ports=[('lumped', (61.80, -12.4, 62.00, -12.0)), ('lumped', (56.20, -12.3, 56.40, -12.1))],
                      comps=['J7', 'C40', 'L3', 'U8'], bridge=[(59.91, -12.39, 60.39, -12.01), (58.01, -12.39, 58.49, -12.01)], fdump=1.575e9),
}
J = JOBS[job]
g = json.load(open(os.path.join(HERE, J['geom'])))
bx = J['box']
inb = lambda x, y, m=0.0: bx[0] - m <= x <= bx[1] + m and bx[2] - m <= y <= bx[3] + m
l2 = 'sheet' if variant == 'l2void' else 'boundary'
m = E.Model(f'{job}_{variant}', ROOT, bx, l2=l2, endcrit=2e-5, bc_x=('PML_8', 'PML_8'), bc_y=('PML_8', 'PML_8'))  # MUR went unstable (port V grew to 1e6)
x_edge = J['edge'] if J['edge'] else bx[1]
m.substrate(bx[0], x_edge, bx[2], bx[3])
if l2 == 'sheet':
    # void under the J1 signal pad (pad + 0.2 mm), matching the L1 pour opening
    m.l2_sheet(voids=[(42.5, 48.0, -14.8, -13.2)])

# pour (top) with holes
for p in g['pours']:
    if p['layer'] != 'top':
        continue
    ring = np.array([[v['x'], v['y']] for v in p['brep']['outer_ring']['vertices']])
    m.poly(ring, 'pour', prio=10)
    for h in p['brep'].get('inner_rings', []):
        hr = np.array([[v['x'], v['y']] for v in h['vertices']])
        if hr[:, 0].max() < bx[0] or hr[:, 0].min() > bx[1] or hr[:, 1].max() < bx[2] or hr[:, 1].min() > bx[3]:
            continue
        m.poly(hr, 'hole', prio=20, hole=True)
        # mesh lines at axis-aligned hole edges close to the RF line
        for (xa, ya), (xb, yb) in zip(hr, np.roll(hr, -1, 0)):
            if J['yc'] is not None and abs(ya - J['yc']) < 1.0 and abs(ya - yb) < 1e-6 and inb(xa, ya):
                m.yl.append(ya)
            if abs(xa - xb) < 1e-6 and inb(xa, ya) and (J['yc'] is None or abs(ya - J['yc']) < 1.0):
                m.xl.append(xa)
# pads
for p in g['pads']:
    if p['layer'] != 'top' or not inb(p['x'], p['y'], 1.0):
        continue
    if p['comp'] not in J['comps'] and not p['comp'].startswith('SH'):
        continue
    w, h = p['w'], p['h']
    if p.get('rot') in (90, 270):
        w, h = h, w
    m.rect(p['x'] - w / 2, p['y'] - h / 2, p['x'] + w / 2, p['y'] + h / 2, 'pad')
for b in J.get('bridge', []):
    m.rect(*b, kind='cu')
# top traces
for t in g['traces']:
    pts, wid = [], None
    for r in t['route']:
        if r.get('route_type') == 'wire' and r.get('layer') == 'top':
            pts.append((r['x'], r['y'])); wid = r['width']
        else:
            if len(pts) > 1:
                if any(inb(x, y) for x, y in pts):
                    m.trace(pts, wid)
            pts = []
    if len(pts) > 1 and any(inb(x, y) for x, y in pts):
        m.trace(pts, wid)
# GND vias
for v in g['vias']:
    if v['net'] == 'GND' and inb(v['x'], v['y']):
        m.via(v['x'], v['y'], v['drill'])
        m.xl += [v['x'] - v['drill'] / 2, v['x'] + v['drill'] / 2]; m.yl += [v['y'] - v['drill'] / 2, v['y'] + v['drill'] / 2]
# ports
pobj = []
for k, (a, b, c, d) in J['ports']:
    # in the L2-void variant the SMA-end port must return to L4 (nothing at z=0 under the pad)
    z0 = E.Z_L4 if (variant == 'l2void' and not pobj) else 0.0
    pobj.append(m.lumped_port(a, b, c, d, excite=1.0 if not pobj else 0.0, z0=z0))
# drop mesh lines outside box; air margin beyond board edge
m.xl = [x for x in m.xl if bx[0] <= x <= bx[1]]; m.yl = [y for y in m.yl if bx[2] <= y <= bx[3]]
# dense core across the RF line and its clearances (~gap/5)
if J['yc'] is not None:
    m.yl += list(np.arange(J['yc'] - 0.6, J['yc'] + 0.6 + 1e-9, 0.04))
if job == 'node_lora':
    m.xl += list(np.arange(6.75 - 0.6, 6.75 + 0.6 + 1e-9, 0.04))
m.build_mesh(maxres_xy=0.15)
ncell = m.apply_mesh()
m.add_efield_dump([J['fdump']], E.H / 2)
freqs = np.linspace(0.5e9, 3.0e9, 126)
E.plot_geometry(m, os.path.join(OUT, f'geom_{job}_{variant}.png'), f'openEMS model: {job} ({variant}) from circuit.json copper')
t0 = time.time()
os.makedirs(m.path, exist_ok=True)
if 'post' not in sys.argv:
    m.FDTD.Run(m.path, cleanup=True, numThreads=E.NTHREADS, verbose=0)
dt = time.time() - t0
for p in pobj:
    p.CalcPort(m.path, freqs, ref_impedance=50.0 * np.ones(len(freqs)))
p1, p2 = pobj
s11 = p1.uf_ref / p1.uf_inc; s21 = p2.uf_ref / p1.uf_inc
# reciprocal / symmetric 2-port completion: S22 ~ unknown from a single excitation -> rerun not done;
# store S11,S21 and assume S12=S21, S22 from port-2 reflection estimate = S11 (marked)
fn = os.path.join(OUT, f'{job}_{variant}.s2p')
with open(fn, 'w') as fh:
    fh.write(f'! openEMS {job} {variant}; S22 set = S11 and S12 = S21 (single excitation) [approximation]\n# Hz S RI R 50\n')
    for i, fr in enumerate(freqs):
        fh.write(f'{fr:.0f} {s11[i].real:.6f} {s11[i].imag:.6f} {s21[i].real:.6f} {s21[i].imag:.6f} {s21[i].real:.6f} {s21[i].imag:.6f} {s11[i].real:.6f} {s11[i].imag:.6f}\n')
if job == 'hub_launch':
    pass  # file name already hub_launch_<variant>.s2p
ut = p1.u_data.ui_time[0], p1.u_data.ui_val[0]
res = dict(job=job, variant=variant, ncell=ncell, runtime_s=dt, f=freqs.tolist(),
           s11_dB=(20 * np.log10(np.abs(s11))).tolist(), s21_dB=(20 * np.log10(np.abs(s21))).tolist(),
           t=np.asarray(ut[0]).tolist()[::10], u=np.asarray(ut[1]).tolist()[::10], Zin=[[float(z.real), float(z.imag)] for z in p1.uf_tot / p1.if_tot])
json.dump(res, open(os.path.join(OUT, f'{job}_{variant}.json'), 'w'))
for fq in (0.915e9, 1.09e9, 1.575e9):
    i = np.argmin(abs(freqs - fq))
    print(job, variant, f'{fq/1e9:.3f} GHz  S11 {20*np.log10(abs(s11[i])):.1f} dB  S21 {20*np.log10(abs(s21[i])):.2f} dB')
print('cells', ncell, 'runtime %.0f s' % dt)

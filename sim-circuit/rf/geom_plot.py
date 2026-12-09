"""Overview images of the extracted RF copper (pads, RF traces, GND vias, L1 pour openings) + story steps 00/10."""
import os, json
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Polygon
import storylib
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'out_geom'); os.makedirs(OUT, exist_ok=True)
def draw(k, zoom, title):
    g = json.load(open(os.path.join(HERE, f'geom_{k}.json')))
    fig, ax = plt.subplots(figsize=(13, 4.8))
    for p in g['pours']:
        if p['layer'] != 'top': continue
        ax.add_patch(Polygon([[v['x'], v['y']] for v in p['brep']['outer_ring']['vertices']], fc='#ecd3b5', ec='none'))
        for h in p['brep'].get('inner_rings', []):
            ax.add_patch(Polygon([[v['x'], v['y']] for v in h['vertices']], fc='white', ec='#b08060', lw=.3))
    for p in g['pads']:
        if p['layer'] != 'top': continue
        w, h = (p['h'], p['w']) if p.get('rot') in (90, 270) else (p['w'], p['h'])
        ax.add_patch(Rectangle((p['x'] - w / 2, p['y'] - h / 2), w, h, fc='#c87533', ec='k', lw=.3))
        if p['port'] and not p['comp'].startswith('SH') and ('GND' not in p['port']):
            ax.text(p['x'], p['y'] + h / 2 + 0.15, p['port'], fontsize=5, ha='center')
    for t in g['traces']:
        pts = [(r['x'], r['y'], r['width']) for r in t['route'] if r.get('layer') == 'top' and r.get('route_type') == 'wire']
        for a, b in zip(pts[:-1], pts[1:]):
            d = np.array([b[0] - a[0], b[1] - a[1]]); L = np.linalg.norm(d)
            if L < 1e-9: continue
            n = np.array([-d[1], d[0]]) / L * a[2] / 2
            ax.add_patch(Polygon([np.array(a[:2]) + n, np.array(b[:2]) + n, np.array(b[:2]) - n, np.array(a[:2]) - n], fc='#a0522d', ec='none', alpha=.95))
    for v in g['vias']:
        ax.add_patch(plt.Circle((v['x'], v['y']), v['dia'] / 2, color='k' if v['net'] == 'GND' else 'gray'))
    ax.set_xlim(zoom[0], zoom[1]); ax.set_ylim(zoom[2], zoom[3]); ax.set_aspect('equal')
    ax.set_xlabel('x (mm)'); ax.set_ylabel('y (mm)'); ax.set_title(title)
    fig.tight_layout(); fig.savefig(os.path.join(OUT, f'geom_{k}.png'), dpi=160); plt.close(fig)
draw('hub_1090', (-5, 48.5, -22, -6), 'Hub 1090 MHz chain as extracted from circuit.json (L1 copper; pale = GND pour, white = pour openings, black = GND vias)')
draw('node_gnss', (50, 65, -16, -6), 'Node GNSS front end (J7 -> C40 -> L3 -> U8 -> U7). Note: no L1 GND pour on the node (pure microstrip over L2)')
draw('node_lora', (3, 11, 5, 15), 'Node LoRa: RAK3172 RF pad -> R1 0R -> J4 (C4 DNP pads)')
storylib.add('00_geometry', dict(
    title='Reading the real copper out of circuit.json',
    what_we_ran='extract_geom.py: pcb_smtpad/pcb_trace/pcb_via/pcb_copper_pour around each RF path, mapped to component pins; GND escape vias identified by connectivity key.',
    what_we_saw='Hub: one straight 0.36 mm L1 line at y=-14 with a 0.20 mm pour clearance (pour edge at +-0.38 mm), NO stitching vias actually beside the line (the +-1.5 mm rows in the source are all skipped by the 3.2 mm component keep-outs; only the +-6.1 mm fence, the x=24.6 septum and component GND escapes exist), a 4.8 x 1.2 mm SMA signal pad. '
                'Node: GNSS and LoRa lines are 0.38/0.50 mm L1 traces with NO L1 ground pour at all (plain microstrip over L2); L2 is solid under every RF trace (only two small antipads near the hub line, >0.5 mm away).',
    what_we_concluded='The hub line is a GCPW and the node lines are microstrip; each needs its own impedance check.',
    images=['out_geom/geom_hub_1090.png', 'out_geom/geom_node_gnss.png', 'out_geom/geom_node_lora.png'], numbers={}))
xs = json.load(open(os.path.join(HERE, 'xsec_results.json')))
xsw = json.load(open(os.path.join(HERE, 'xsec_sweep.json')))
g = lambda w, gp: next(d['Z0'] for d in xsw if d['w'] == w and d['gap'] == gp)
storylib.add('10_xsec', dict(
    title='Cross-section solver: 0.36/0.20 GCPW is ~46 ohm, not 50',
    what_we_ran='xsec.py: 2-D finite-difference Laplace solve of the cross-section (energy method, Z0 = 1/(c sqrt(C C_air))), with/without 35 um copper and 15 um mask; width/gap sweep; checked vs scikit-rf MLine/CPW.',
    what_we_saw=f'Zero-thickness, no mask: {xs["hub_gcpw_0.36_0.20|t=0.0|mask=0.0"]["Z0"]:.1f} ohm (matches the README conformal-mapping 51 ohm). With 35 um Cu: {xs["hub_gcpw_0.36_0.20|t=0.035|mask=0.0"]["Z0"]:.1f}; with Cu + mask: {xs["hub_gcpw_0.36_0.20|t=0.035|mask=0.015"]["Z0"]:.1f} ohm. '
                f'Node 0.38 mm microstrip: {xs["node_ms_0.38|t=0.035|mask=0.015"]["Z0"]:.1f} ohm; LoRa 0.50 mm: {xs["node_lora_ms_0.50|t=0.035|mask=0.015"]["Z0"]:.1f} ohm. 0.30/0.20 GCPW gives {g(0.30, 0.2):.1f} ohm, 0.32/0.25 gives {g(0.32, 0.25):.1f} ohm.',
    what_we_concluded='Copper thickness and mask pull every line ~3-4 ohm low. The README guess that 35 um "pulls toward 50" had the sign right but overshoots: 46 ohm is RL ~28 dB, harmless over mm-long lines, but 0.30/0.20 lands on 50 ohm for free.',
    images=['out_em/em_convergence.png'], numbers=dict(Z0_gcpw_asbuilt=xs['hub_gcpw_0.36_0.20|t=0.035|mask=0.015']['Z0'], Z0_gcpw_030=g(0.30, 0.2), Z0_node_ms=xs['node_ms_0.38|t=0.035|mask=0.015']['Z0'])))

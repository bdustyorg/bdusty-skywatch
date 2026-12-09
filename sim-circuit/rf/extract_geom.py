"""Extract RF copper geometry (pads, traces, vias, L1 pour) from tscircuit circuit.json."""
import json, sys, os
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))

def load(board):
    d = json.load(open(os.path.join(ROOT, 'boards', board, 'dist', 'index', 'circuit.json')))
    by = {}
    for x in d:
        by.setdefault(x['type'], []).append(x)
    return d, by

def index(by):
    sc = {c['source_component_id']: c for c in by['source_component']}
    pc = {c['pcb_component_id']: sc[c['source_component_id']]['name'] if c['source_component_id'] in sc else c['source_component_id'] for c in by['pcb_component']}
    sp = {p['source_port_id']: p for p in by['source_port']}
    pp = {p['pcb_port_id']: p for p in by['pcb_port']}
    nets = {n['source_net_id']: n['name'] for n in by['source_net']}
    def portname(pcb_port_id):
        p = pp[pcb_port_id]; s = sp[p['source_port_id']]
        return f"{pc[p['pcb_component_id']]}.{s['name']}"
    return pc, portname, nets

def box_filter(x, y, bx):
    return bx[0] <= x <= bx[1] and bx[2] <= y <= bx[3]

def extract(board, comps, bx):
    d, by = load(board)
    pc, portname, nets = index(by)
    out = {'board': board, 'box': bx, 'pads': [], 'traces': [], 'vias': [], 'pours': []}
    for p in by['pcb_smtpad']:
        nm = pc.get(p['pcb_component_id'])
        if (nm in comps or nm.startswith('SH')) and 'x' in p and box_filter(p['x'], p['y'], bx):
            q = dict(comp=nm, x=p['x'], y=p['y'], w=p.get('width'), h=p.get('height'), shape=p['shape'],
                     layer=p['layer'], port=portname(p['pcb_port_id']) if p.get('pcb_port_id') else None,
                     rot=p.get('ccw_rotation', 0))
            out['pads'].append(q)
    for t in by['pcb_trace']:
        r = t['route']
        if any(box_filter(pt['x'], pt['y'], bx) for pt in r if 'x' in pt):
            out['traces'].append(dict(id=t['pcb_trace_id'], ports=[portname(c) for c in t.get('connectsTo', []) if c.startswith('pcb_port')],
                                      route=[{k: pt.get(k) for k in ('route_type', 'x', 'y', 'width', 'layer', 'from_layer', 'to_layer')} for pt in r]))
    for v in by['pcb_via']:
        if box_filter(v['x'], v['y'], bx):
            gk = [n['subcircuit_connectivity_map_key'] for n in by['source_net'] if n['name'] == 'GND'][0]
            net = nets.get(v.get('source_net_id')) or ('GND' if v.get('subcircuit_connectivity_map_key') == gk else None)
            out['vias'].append(dict(x=v['x'], y=v['y'], drill=v['hole_diameter'], dia=v['outer_diameter'], net=net,
                                    layers=[v.get('from_layer'), v.get('to_layer')]))
    for p in by.get('pcb_copper_pour', []):
        out['pours'].append(dict(layer=p['layer'], net=nets.get(p.get('source_net_id')), brep=p.get('brep_shape')))
    return out

if __name__ == '__main__':
    jobs = {
        'node_gnss': ('node', ['J7', 'C40', 'L3', 'U8', 'U7'], (40, 70, -20, -4)),
        'node_lora': ('node', ['M1', 'R1', 'C4', 'J4'], (0, 14, 0, 15)),
        'hub_1090': ('hub', ['J1', 'FL1', 'C1', 'U1', 'L1', 'C2', 'FL2', 'C3', 'U2', 'L2', 'C4', 'RA1', 'RA2', 'RA3', 'R30', 'C30', 'U3', 'C31'], (-6, 49, -22, -6)),
    }
    for k, (b, comps, bx) in jobs.items():
        o = extract(b, comps, bx)
        json.dump(o, open(os.path.join(HERE, f'geom_{k}.json'), 'w'), indent=1)
        print(k, len(o['pads']), 'pads', len(o['traces']), 'traces', len(o['vias']), 'vias', len(o['pours']), 'pours')

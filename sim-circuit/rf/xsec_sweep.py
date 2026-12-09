"""Width/gap sweep with the 2-D solver (35 um Cu, 15 um mask) for zero-cost geometry proposals and pad sections."""
import json, os
from xsec import z0
from concurrent.futures import ProcessPoolExecutor
cases = [('gcpw', w, g) for w, g in [(0.36, 0.20), (0.32, 0.20), (0.30, 0.20), (0.28, 0.20), (0.36, 0.25), (0.36, 0.30), (0.34, 0.25), (0.32, 0.25), (1.2, 0.20), (0.64, 0.20), (0.54, 0.20), (1.4, 0.2)]] + \
        [('ms', w, None) for w in (0.30, 0.32, 0.34, 0.36, 0.38, 0.50, 0.54, 0.64, 0.70, 1.05)]
def run(c):
    k, w, g = c
    Z, ee = z0(w, g, t=0.035, mask_t=0.015, halfwidth=2.0, top=1.5)
    return dict(kind=k, w=w, gap=g, Z0=float(Z), eeff=float(ee))
if __name__ == '__main__':
    with ProcessPoolExecutor(8) as ex:
        res = list(ex.map(run, cases))
    for r in res: print(r)
    json.dump(res, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'xsec_sweep.json'), 'w'), indent=1)

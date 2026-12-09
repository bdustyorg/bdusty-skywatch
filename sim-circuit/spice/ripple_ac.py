"""ngspice AC: transfer impedance from TPS63802 output current to each V3V3 node."""
import numpy as np
from common import *
from v3v3_net import network

CASES = {"base": dict(), "plus100u": dict(extra_v3v3_c=60e-6),  # +1x 100 uF 1206 X5R 6.3 V (~60 uF at 3.3 V) [assumed]
         "plus47u": dict(extra_v3v3_c=28e-6)}


def zac(name, gps_on=False, **kw):
    cir = f"""* V3V3 transfer impedance {name}
IINJ 0 u6o dc 0 ac 1
VDC dcs 0 3.3
RDC dcs u6o 1k
{network(gps_on=gps_on, **kw)}
.control
ac dec 50 10 20meg
wrdata zac_{name}.dat v(u6o) v(rak) v(ldoin) {'v(gps)' if gps_on else ''}
.endc
.end
"""
    ngspice(cir, f"zac_{name}.cir")
    d = read_wrdata(f"zac_{name}.dat")
    f = d[:, 0]
    cols = ["u6o", "rak", "ldoin"] + (["gps"] if gps_on else [])
    return f, {c: d[:, 1 + 3 * i] + 1j * d[:, 2 + 3 * i] for i, c in enumerate(cols)}


if __name__ == "__main__":
    out = {}
    for n, kw in CASES.items():
        f, z = zac(n, **kw)
        out[n] = dict(f=f, **{k: np.abs(v) for k, v in z.items()}, **{k + "_ph": np.angle(v) for k, v in z.items()})
        print(n, "Z_rak @1k,3k,256k:", [float(np.interp(x, f, np.abs(z["rak"]))) for x in (1e3, 3e3, 256e3)])
    f, z = zac("gps_on", gps_on=True)
    out["gps_on"] = dict(f=f, **{k: np.abs(v) for k, v in z.items()}, **{k + "_ph": np.angle(v) for k, v in z.items()})
    save_json("zac.json", out)

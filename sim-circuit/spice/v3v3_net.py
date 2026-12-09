"""V3V3 / GPS_VCC distribution network for ngspice (shared by ripple.py and gnss.py).

Effective capacitance after DC-bias derating at 3.3 V is [assumed] from typical Samsung/Murata
DC-bias curves (X5R 6.3-10 V parts at 3.3 V): 22 uF 0603 -> 10 uF, 47 uF 1206 -> 28 uF,
10 uF 0603 -> 5.5 uF, 1 uF 0402 -> 0.6 uF, 100 nF -> 0.09 uF. ESR/ESL typical for the case size [assumed].
Trace R/L from the board placement (U6 at x=-7 mm, RAK C1/C3 at x=17-22, U4 at x=46, Q8 at x=38.6)
at ~0.6 nH/mm and ~0.6 mOhm/mm for 0.2-0.3 mm traces on L3/L4 [assumed].
"""

def caps(prefix, node, items):
    out = []
    for i, (c, esr, esl) in enumerate(items):
        n = f"{prefix}{i}"
        out.append(f"C{n} {node} {n}a {c}\nR{n} {n}a {n}b {esr}\nL{n} {n}b 0 {esl}")
    return "\n".join(out)


def network(extra_v3v3_c=0.0, gps_on=True, extra_gps=""):
    lines = ["* --- V3V3 network ---",
             caps("u6", "u6o", [(10e-6, 0.004, 0.4e-9), (10e-6, 0.004, 0.4e-9)]),        # C31, C32 22 uF 0603
             "RT1 u6o t1 0.015\nLT1 t1 rak 15n",                                          # ~25 mm to RAK
             caps("rk", "rak", [(28e-6, 0.004, 0.8e-9), (5.5e-6, 0.005, 0.4e-9), (0.09e-6, 0.03, 0.3e-9)]),  # C3, C1, C2
             "RT2 rak t2 0.02\nLT2 t2 ldoin 18n",                                         # RAK -> U4 (~30 mm)
             caps("ld", "ldoin", [(0.6e-6, 0.01, 0.3e-9)]),                               # C15 1 uF
             "RT3 rak t3 0.016\nLT3 t3 q8s 16n",                                          # RAK -> Q8 source (~27 mm)
             ]
    if extra_v3v3_c:
        lines.append(caps("xx", "rak", [(extra_v3v3_c, 0.004, 0.8e-9)]))
    if gps_on:
        lines += ["RQ8 q8s gps 0.08",                                                     # AO3401A Rds(on) at Vgs=-3 V (datasheet <85 mOhm @ -2.5 V)
                  caps("gp", "gps", [(5.5e-6, 0.005, 0.4e-9), (0.09e-6, 0.03, 0.3e-9), (0.09e-6, 0.03, 0.3e-9), (100e-12, 0.1, 0.3e-9)]),  # C43 C44 C41 C42
                  extra_gps]
    return "\n".join(lines)

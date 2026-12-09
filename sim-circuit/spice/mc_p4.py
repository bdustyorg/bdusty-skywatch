"""Monte Carlo check of proposal P4 (27k/270k, 1 uF +/-10 %) vs as built, circuit only, 200 Hz."""
import numpy as np, json
import montecarlo as mc
out = {}
for lab, nom, ctol in [("as built 2.2k/22k/10uF(20%)", {}, 0.20), ("P4 27k/270k/1uF(10%)", dict(R101=27e3, R102=27e3, R103=270e3, R104=270e3, C102=1e-6, C103=1e-6), 0.10)]:
    NOM = dict(mc.NOM, **nom)
    rng = np.random.default_rng(5)
    def draw():
        p = {}
        for k, v in NOM.items():
            if k in ("ZM", "LFRO"): p[k] = np.full(mc.N, v)
            elif k.startswith("R"): p[k] = v * (1 + rng.uniform(-0.01, 0.01, mc.N))
            else:
                t = ctol if k in ("C102", "C103") else 0.10
                p[k] = v * (1 + rng.uniform(-t, t, mc.N))
        return p
    d = np.degrees(np.angle(mc.H(np.array([100., 200., 500.]), draw()) / mc.H(np.array([100., 200., 500.]), draw())))
    out[lab] = {f: float(np.std(d[i])) for i, f in enumerate(("100", "200", "500"))}
print(out); json.dump(out, open("mc_p4.json", "w"), indent=1)

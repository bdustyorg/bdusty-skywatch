# Hand fixes applied by ../routes_freeze.py after converting the autorouted
# snapshot (helpers: W(x,y,layer,w) wire, V(x,y,from,to) via, P(sel) port xy).
def replace(sel, route):
    for r in routes:
        if r["connection"] == sel:
            r["route"] = normalise(route)
            return
    raise KeyError(sel)

def route_of(sel):
    # the routes entry for a connection; raises (never skips) if a new snapshot
    # no longer has it
    for r in routes:
        if r["connection"] == sel:
            return r
    raise KeyError("routes_fixes: connection %s not in snapshot" % sel)

# (removed 2026-11-23) V_LNA feed C43 -> C12 hand re-path: after the LNA-first
# re-route the router itself crosses under the 1090 MHz line on L4 (via at
# (34.37, -4.41) down, up at (32.87, -15.93) beside L1). The old hard-coded
# path would now have landed its via on the moved L1 choke. Guard: no routed
# connection (V_LNA or any other; the RF line itself is drawn by the tsx and is
# not in `routes`) may cross the RF line (y = -14, x -1..46) on L1 or L2.
for r in routes:
    if True:
        rt = r["route"]
        for a, b in zip(rt, rt[1:]):
            if (a["route_type"] == b["route_type"] == "wire" and a["layer"] == b["layer"]
                    and a["layer"] in ("top", "inner1") and (a["y"] + 14) * (b["y"] + 14) < 0):
                xm = a["x"] + (b["x"] - a["x"]) * (-14 - a["y"]) / (b["y"] - a["y"])
                if -1 < xm < 46:
                    raise ValueError("routes_fixes: %s crosses the RF line on %s at x=%.2f"
                                     % (r["connection"], a["layer"], xm))

# AD8313 INLO cap: keep the trace off the INHI straight line
x0, y0 = P(".C31 > .pin1")
x1, y1 = P(".U3 > .INLO")
replace(".U3 > .INLO", [W(x1, y1, "top"), W(x0 - 0.7, y1, "top"), W(x0, y0, "top")])

# LORA_BUSY: the last leg to Pico GP14 ran diagonally past the antenna-notch
# corner. Replace everything after the final via with an L-shaped run held
# 0.45 mm from the notch edge (x = -36).
r = route_of(".U7 > .BUSY")
rt = r["route"]
iv = max(i for i, q in enumerate(rt) if q["route_type"] == "via")
vx, vy = rt[iv]["x"], rt[iv]["y"]
L = rt[iv]["from_layer"]          # stay on the layer it arrived on (L4)
xe, ye = P(".M1 > .GP14")
# the L-shape below assumes the last via is the one just east of the notch
# corner on L4; fail loudly if a new snapshot ends differently
if not (L == "bottom" and -36 < vx < -30 and ye < vy < -8):
    raise ValueError("routes_fixes: LORA_BUSY last via (%.3f, %.3f, %s) is not the expected L4 "
                     "via east of the notch; re-check this fix" % (vx, vy, L))
r["route"] = rt[:iv] + [W(vx, vy, L), W(-36.45, vy, L), W(-36.45, ye + 0.6, L),
                        V(-36.45, ye + 0.6, L, "top"), W(-36.45, ye + 0.6, "top"), W(xe, ye, "top")]

# AD8313: VPOS1 -> VPOS2 link. The router hopped across the INHI line on L2;
# go round on L3 instead (vias clear of C30/C31/C33).
# (route_of raises if the connection is missing.)
xa, ya = P(".U3 > .VPOS1")
xb, yb = P(".U3 > .VPOS2")
route_of(".U3 > .VPOS1")["route"] = normalise([
    W(xa, ya, "top"), W(2.6, -15.1, "top"), W(3.3, -15.1, "top"), V(3.3, -15.1, "top", "inner2"),
    W(3.3, -15.1, "inner2"), W(3.3, -11.4, "inner2"), V(3.3, -11.4, "inner2", "top"),
    W(3.3, -11.4, "top"), W(xb, yb, "top"),
])

# L2 (inner1) is the solid GND reference: move any signal copper the router
# put there to L3 (inner2). The geometry check afterwards validates it.
for r in routes:
    for q in r["route"]:
        for k in ("layer", "from_layer", "to_layer"):
            if q.get(k) == "inner1":
                q[k] = "inner2"

# GND escapes: the router sometimes daisy-chains GND pads into one far via
# with long L1 GND runs (2026-11-23 snapshot: U1 EP, U2 EP, C10/C11, C20-C22,
# R21, FL1/FL2 GND pads all ran to one via at (8.88, -15.27), alongside the RF
# line and between the LNA bias pads). Give every such pad its own escape: put
# the via on the pad centre, and routes_freeze.py then moves it to the nearest
# clear spot (same as any escape via that lands in a pad). The SH1-SH6 shield
# strips are long pads themselves and are left alone.
import math as _m
_long = 0
for g in gnd:
    rt = g["route"]
    if g["connection"].startswith(".SH"):
        continue
    if sum(_m.hypot(a["x"] - b["x"], a["y"] - b["y"]) for a, b in zip(rt, rt[1:])) <= 2.5:
        continue
    px, py = P(g["connection"])
    L = rt[0]["layer"]
    g["route"] = [W(px, py, L, 0.25), V(px, py, L, "inner1"), W(px, py, "inner1", 0.25)]
    _long += 1
print("  routes_fixes: %d long GND escapes replaced by local vias" % _long)

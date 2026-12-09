# Hand fixes applied by ../routes_freeze.py (helpers: W, V, P, normalise).
def replace(sel, route):
    for r in routes:
        if r["connection"] == sel:
            r["route"] = normalise(route)
            return
    raise KeyError(sel)

# MK1 OUT+ -> C102: the router dropped a via between the mic pads; a direct
# L1 trace is shorter and has no via.
for r in routes:
    if r["connection"] == ".MK1 > .Output_POS":
        xa, ya = P(".MK1 > .Output_POS")
        last = r["route"][-1]
        r["route"] = normalise([W(xa, ya, "top"), W(last["x"], last["y"], "top")])

# MK1 OUT- -> C103 crossed OUT+ on L1: take it under on L4
for r in routes:
    if r["connection"] == ".MK1 > .Output_NEG":
        xa, ya = P(".MK1 > .Output_NEG")
        last = r["route"][-1]
        r["route"] = normalise([
            W(xa, ya, "top"), W(-86.0, 2.15, "top"), V(-86.0, 2.15, "top", "bottom"), W(-86.0, 2.15, "bottom"),
            W(-84.3, 2.15, "bottom"), W(-82.95, 0.8, "bottom"), W(-82.95, -0.4, "bottom"),
            V(-82.95, -0.4, "bottom", "top"), W(-82.95, -0.4, "top"), W(last["x"], last["y"], "top")])

# Coordinate-matched fixes below were written against the 2026-11-23 re-route
# snapshot (dist/routed_snapshot.json). move_pts() raises if a point no longer matches, so a new
# snapshot cannot silently skip them.
def move_pts(conn, moves, layer=None):
    for r in routes:
        if r["connection"] != conn:
            continue
        for (x0, y0), (x1, y1) in moves:
            hit = 0
            for q in r["route"]:
                if abs(q["x"] - x0) < 0.002 and abs(q["y"] - y0) < 0.002 and (layer is None or q.get("layer") == layer):
                    q["x"], q["y"] = x1, y1
                    hit += 1
            if not hit:
                raise KeyError("routes_fixes: %s point (%s, %s) not found" % (conn, x0, y0))
        return
    raise KeyError(conn)


# Coordinate fixes for the 2026-11-23 re-route (U9 added at (0.6, 1.5)). The
# 2026-11-22 CHG_STAT1/H5 and MIC2_AMP/H6 point fixes no longer matched; with
# them removed the freeze check flagged MIC2_AMP nowhere, and CHG_STAT1 in a new
# place, which is fixed below.

# CHG_STAT1 run on L4 passed 0.22 mm from mid-span hole H5 (-30, -3): jog it
# up to y = -0.95 for x -32..-28 only (CHG_STAT2 runs 0.3 mm above it further west)
def insert_after(conn, at, pts):
    for r in routes:
        if r["connection"] != conn:
            continue
        for i, q in enumerate(r["route"]):
            if abs(q["x"] - at[0]) < 0.002 and abs(q["y"] - at[1]) < 0.002 and q["route_type"] == "wire":
                r["route"][i + 1:i + 1] = pts
                return
        raise KeyError("routes_fixes: %s point %s not found" % (conn, at))
    raise KeyError(conn)
insert_after(".U5 > .STAT1", (-35.476, -1.095), [W(-32.1, -1.095, "bottom", 0.175), W(-31.95, -0.95, "bottom", 0.175),
                                                 W(-28.05, -0.95, "bottom", 0.175), W(-27.9, -1.095, "bottom", 0.175)])

# MIC_EN run on L3 passed 0.13 mm east of mid-span hole H6 (30, 0): move the
# vertical part from x = 31.80 to x = 32.0 (45-degree ends kept)
move_pts(".R12 > .pin1", [((31.801, 1.540), (32.0, 1.739)), ((31.804, -1.665), (32.0, -1.469))], "inner2")

# GPS_TXD run on L4 passed 0.14 mm south of H6: drop it from y = -1.814 to -2.0
move_pts(".U7 > .TXD", [((32.207, -1.814), (32.207, -2.0)), ((32.076, -1.814), (32.076, -2.0)),
                        ((23.175, -1.815), (23.175, -2.0))], "bottom")

# MK1 VDD -> C101 (port-anchored; one 2026-11-23 autoroute ran it 0.09 mm from the OUT+ pad): go west under VDD, up the
# middle between OUT+ and OUT- (0.4 mm each side), then to C101
_vx, _vy = P(".MK1 > .VDD")
_cx, _cy = P(".C101 > .pin1")
replace(".MK1 > .VDD", [W(_vx, _vy, "top", 0.15), W(-85.0, _vy, "top", 0.15), W(-85.0, 2.6, "top", 0.15),
                        W(_cx, _cy, "top", 0.15)])

# U6 MODE: the router ran it under U6 between the AGND/FB pads and down to a
# via by PG. Take it straight west on L1 to R36, and give AGND a short escape.
_mx, _my = P(".U6 > .MODE")
_rx, _ry = P(".R36 > .pin2")
replace(".U6 > .MODE", [W(_mx, _my, "top"), W(-8.5, _my, "top"), W(_rx + 0.19, _ry, "top"), W(_rx, _ry, "top")])
_ax, _ay = P(".U6 > .AGND")
for g in gnd:
    if g["connection"] == ".U6 > .AGND":
        g["route"] = normalise([W(_ax, _ay, "top", 0.25), W(-8.7, _ay, "top", 0.25),
                                V(-8.7, _ay, "top", "inner1"), W(-8.7, _ay, "inner1", 0.25)])
        break
else:
    raise KeyError(".U6 > .AGND escape")

# C4 (DNP) GND escape via sat 0.1 mm from the C10 GND via at (9.23, 9.09):
# drop it straight up instead
for g in gnd:
    if g["connection"] == ".C4 > .pin2":
        _cx, _cy = P(".C4 > .pin2")
        g["route"] = normalise([W(_cx, _cy, "top", 0.25), W(_cx, _cy + 0.66, "top", 0.25),
                                V(_cx, _cy + 0.66, "top", "inner1"), W(_cx, _cy + 0.66, "inner1", 0.25)])
        break
else:
    raise KeyError(".C4 > .pin2 escape")

# L2 (inner1) is the solid GND reference: no signal copper there
for r in routes:
    for q in r["route"]:
        for k in ("layer", "from_layer", "to_layer"):
            if q.get(k) == "inner1":
                q[k] = "inner2"

# C35 (1 uF at U9 OUT, added 2026-11-23 after the freeze): hand-routed here so
# the frozen routes stay as they are. C35 is not in the autorouted snapshot, so
# its selectors are aliased to same-net snapshot ports for the freeze check's
# net lookup (routes_freeze.py is shared/read-only). C35 at U9 + (1.1, 2.7),
# rot 90: pin1 (V3V3) 0.51 mm south of centre, pin2 (GND) 0.51 mm north.
_SEL = P.__globals__["SEL2PID"]
_SEL[".C35 > .pin1"] = _SEL[".U9 > .OUT"]
_SEL[".C35 > .pin2"] = _SEL[".U9 > .GND"]
_ox, _oy = P(".U9 > .OUT")
_c35x, _c35y = _ox, _oy + 1.75          # C35 centre (U9 OUT pad is U9 + (1.1, 0.95))
# insert before the ".U9 > .OUT" path: the replay removes a port from the
# endpoints once its own path has run, so C35 must join U9 OUT first
_i35 = [i for i, r in enumerate(routes) if r["connection"] == ".U9 > .OUT"]
if not _i35:
    raise KeyError(".U9 > .OUT")
routes.insert(_i35[0], {"connection": ".C35 > .pin1", "route": normalise([
    W(_c35x, _c35y - 0.51, "top", 0.25), W(_ox, _oy, "top", 0.25)])})
gnd.append({"connection": ".C35 > .pin2", "route": normalise([
    W(_c35x, _c35y + 0.51, "top", 0.25), W(_c35x, _c35y + 1.15, "top", 0.25),
    V(_c35x, _c35y + 1.15, "top", "inner1"), W(_c35x, _c35y + 1.15, "inner1", 0.25)])})

#!/usr/bin/env python3
"""Freeze the routing of a built board into <board>/index.routes.json.

    python3 -I boards/routes_freeze.py hub|node [--fix fixes.py]

Reads <board>/dist/index/circuit.json (an autorouted build) and rewrites every
routed connection as port -> port paths in the format that
<autoroutingphase name="frozen" pcbTracePaths={routes} /> replays (same format
as other frozen-route tscircuit boards use):
  - one path per (start port -> end port) of the same net, no T-junctions;
  - router-only copper that does not lie on a port-to-port path (for example the
    GND trace the router drew between two of its own vias inside the L2 plane)
    is dropped;
  - explicit pcbStraightLine traces in the tsx (RF line, choke taps,
    width >= 0.25 mm, two points) are left out because the tsx draws them.

Then the per-board hand edits in `FIXES` below are applied (move a via,
re-path a connection), and a clearance report is printed: every via against
every pad / wire of another net on a shared layer (exit 1 on violation).
Re-run after any placement change: build once without the frozen phase
(FREEZE=false in the tsx), run this, build again with FREEZE=true.
"""
import collections, json, math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
board = sys.argv[1]
CJ = os.path.join(HERE, board, "dist", "routed_snapshot.json")  # copy of an autorouted build
OUT = os.path.join(HERE, board, "index.routes.json")
LAYERS = ["top", "inner1", "inner2", "bottom"]
MINCLR = 0.1

d = json.load(open(CJ))
by = collections.defaultdict(list)
for e in d:
    by[e["type"]].append(e)
SC = {e["source_component_id"]: e["name"] for e in by["source_component"]}
SP = {e["source_port_id"]: e for e in by["source_port"]}
PP = {e["pcb_port_id"]: e for e in by["pcb_port"]}
PKEY = {}
for p in by["pcb_port"]:
    s = SP[p["source_port_id"]]
    if s["source_component_id"] in SC:
        PKEY[p["pcb_port_id"]] = (SC[s["source_component_id"]], s["name"])

# ---------------- nets (union-find over source traces) ---------------------
par = {}
def find(x):
    while par.setdefault(x, x) != x:
        par[x] = par[par[x]]
        x = par[x]
    return x
for t in by["source_trace"]:
    ids = t["connected_source_port_ids"] + t.get("connected_source_net_ids", [])
    for a in ids[1:]:
        par[find(a)] = find(ids[0])
# internal pads (multi-pad pins, e.g. the IM73A135 GND ring) share the net
# of their base pin
_bycomp = collections.defaultdict(list)
for sp_ in by["source_port"]:
    _bycomp[sp_["source_component_id"]].append(sp_)
for sp_ in by["source_port"]:
    if "_internal_" in sp_["name"]:
        base = sp_["name"].split("_internal_")[0]
        for o in _bycomp[sp_["source_component_id"]]:
            if o is not sp_ and "_internal_" not in o["name"] and base in (o.get("port_hints") or []) + [o["name"]]:
                par[find(sp_["source_port_id"])] = find(o["source_port_id"])
NETNAME = {}
for n in by["source_net"]:
    NETNAME[find(n["source_net_id"])] = n["name"]
def port_net(pid):
    return find(PP[pid]["source_port_id"])
ST = {t["source_trace_id"]: t for t in by["source_trace"]}
def trace_net(tr):
    ct = [c for c in tr.get("connectsTo") or [] if c in PP]
    if ct:
        return port_net(ct[0])
    st = ST.get(tr.get("source_trace_id"))
    if st:
        ids = st["connected_source_port_ids"] + st.get("connected_source_net_ids", [])
        return find(ids[0])
    pid = tr.get("pcb_trace_id", "")
    if pid.startswith("source_net_"):
        return find("_".join(pid.split("_")[:3]))
    for p in tr["route"]:
        for k in ("start_pcb_port_id", "end_pcb_port_id"):
            if p.get(k):
                return port_net(p[k])
    return None

def is_tsx_straight(tr):
    # explicit tsx traces (pcbStraightLine) get ids pcb_trace_N; router ones source_*
    return tr.get("pcb_trace_id", "").startswith("pcb_trace_")
def _old_is_tsx_straight(tr):
    r = tr["route"]
    return (len(r) == 2 and all(p["route_type"] == "wire" for p in r)
            and r[0].get("width", 0) >= 0.249
            and r[0].get("start_pcb_port_id") and r[1].get("end_pcb_port_id"))

# ---------------- graph per net --------------------------------------------
R = lambda v: round(v, 4)
G = collections.defaultdict(lambda: collections.defaultdict(dict))  # net -> node -> {node: attrs}
VIAS = collections.defaultdict(dict)                                   # net -> (x,y) -> (dia, hole)
PORTNODES = collections.defaultdict(lambda: collections.defaultdict(set))  # net -> pid -> nodes
SEGS = collections.defaultdict(list)  # net -> [(a, b, w)]
straight = []
for tr in by["pcb_trace"]:
    if is_tsx_straight(tr):
        straight.append(tr)
        continue
    net = trace_net(tr)
    if net is None:
        continue
    prev = None
    for p in tr["route"]:
        if p["route_type"] == "via":
            xy = (R(p["x"]), R(p["y"]))
            VIAS[net][xy] = (p.get("via_diameter", 0.3), p.get("via_hole_diameter", 0.2))
            prev = None
            continue
        if "x" not in p:
            continue
        node = (R(p["x"]), R(p["y"]), p["layer"])
        for k in ("start_pcb_port_id", "end_pcb_port_id"):
            if p.get(k) and p[k] in PKEY:
                PORTNODES[net][p[k]].add(node)
        if prev is not None and prev[2] == node[2] and prev[:2] != node[:2]:
            SEGS[net].append((prev, node, p.get("width", 0.2)))
        prev = node

def on_seg(pt, a, b, eps=2e-3):
    (x, y), (x1, y1), (x2, y2) = pt, a[:2], b[:2]
    dx, dy = x2 - x1, y2 - y1
    L2 = dx * dx + dy * dy
    if L2 == 0:
        return False
    t = ((x - x1) * dx + (y - y1) * dy) / L2
    if t <= 1e-6 or t >= 1 - 1e-6:
        return False
    return math.hypot(x1 + t * dx - x, y1 + t * dy - y) < eps

for net, segs in SEGS.items():
    pts = set()
    for a, b, w in segs:
        pts.add(a); pts.add(b)
    for xy in VIAS[net]:
        for L in LAYERS:
            pts.add((xy[0], xy[1], L))
    # split segments at T-junction points
    changed = True
    while changed:
        changed = False
        out = []
        for a, b, w in segs:
            hit = None
            for q in pts:
                # skip points within 5 um of an end: two router points 1 um
                # apart otherwise split each other's segment forever
                if q[2] == a[2] and on_seg(q[:2], a, b) \
                        and math.hypot(q[0] - a[0], q[1] - a[1]) > 5e-3 \
                        and math.hypot(q[0] - b[0], q[1] - b[1]) > 5e-3:
                    hit = q
                    break
            if hit:
                out += [(a, hit, w), (hit, b, w)]
                changed = True
            else:
                out.append((a, b, w))
        segs = out
    SEGS[net] = segs
    g = G[net]
    for a, b, w in segs:
        g[a][b] = {"w": w}
        g[b][a] = {"w": w}
    for xy, (dia, hole) in VIAS[net].items():
        nodes = [(xy[0], xy[1], L) for L in LAYERS]
        for i in range(len(nodes)):
            for j in range(len(nodes)):
                if i != j:
                    g[nodes[i]][nodes[j]] = {"via": (dia, hole)}

# attach ports by pad containment (autorouted traces carry no port ids)
PADS_BY_PORT = collections.defaultdict(list)   # pid -> [(layers, x, y, hw, hh)]
for p in by["pcb_smtpad"]:
    if p.get("pcb_port_id") in PKEY:
        if p.get("shape") in ("rect", "rotated_rect", "pill", "rotated_pill"):
            hw, hh = p.get("width", 0) / 2, p.get("height", 0) / 2
            if round(p.get("ccw_rotation", 0)) % 180 == 90:
                hw, hh = hh, hw
        elif p.get("shape") == "circle":
            hw = hh = p.get("radius", 0)
        else:
            continue
        PADS_BY_PORT[p["pcb_port_id"]].append(([p["layer"]], p["x"], p["y"], hw, hh))
for p in by["pcb_plated_hole"]:
    if p.get("pcb_port_id") in PKEY:
        r = (p.get("outer_diameter") or p.get("outer_width") or 1.6) / 2
        PADS_BY_PORT[p["pcb_port_id"]].append((LAYERS, p["x"], p["y"], r, r))
for net, g in G.items():
    for pid, pads_ in PADS_BY_PORT.items():
        if port_net(pid) != net:
            continue
        for n in g:
            for ls, px, py, hw, hh in pads_:
                if n[2] in ls and abs(n[0] - px) <= hw + 1e-3 and abs(n[1] - py) <= hh + 1e-3:
                    PORTNODES[net][pid].add(n)

# ---------------- port-to-port paths ----------------------------------------
def bfs(g, starts, goals):
    q = collections.deque(starts)
    prevn = {s: None for s in starts}
    while q:
        n = q.popleft()
        if n in goals:
            path = [n]
            while prevn[path[-1]] is not None:
                path.append(prevn[path[-1]])
            return path[::-1]
        for m in g[n]:
            if m not in prevn:
                prevn[m] = n
                q.append(m)
    return None

# connections as the autorouter sees them: one per source_net, else one per trace
SPID2PID = {PP[k]["source_port_id"]: k for k in PP if k in PKEY}
DNP_COMP = {e["pcb_component_id"] for e in by["pcb_component"] if e.get("do_not_place")}
for k in list(SPID2PID):
    if PP[SPID2PID[k]].get("pcb_component_id") in DNP_COMP:
        del SPID2PID[k]
CONN = collections.defaultdict(set)
straight_st = {tr.get("source_trace_id") for tr in straight}
for t in by["source_trace"]:
    if t["source_trace_id"] in straight_st:
        continue
    nets = t.get("connected_source_net_ids", [])
    cid = nets[0] if nets else t["source_trace_id"]
    if NETNAME.get(find(cid)) == "GND":
        continue      # GND is joined by the pours (not an autorouter connection)
    for sp in t["connected_source_port_ids"]:
        if sp in SPID2PID:
            CONN[cid].add(SPID2PID[sp])
NCONN = collections.Counter(p for v in CONN.values() for p in v)
for t in by["source_trace"]:
    if t["source_trace_id"] in straight_st:
        for sp in t["connected_source_port_ids"]:
            if sp in SPID2PID:
                NCONN[SPID2PID[sp]] += 1   # also in an explicit tsx trace

paths = []      # (start pid, end pid, [nodes], net)
islands = []
for cid, ports in CONN.items():
    if len(ports) < 2:
        continue
    net = port_net(next(iter(ports)))
    pn = PORTNODES[net]
    ports = sorted(ports, key=lambda k: PKEY[k])
    multi = [p for p in ports if NCONN[p] > 1]
    root = multi[0] if multi else ports[0]
    done = {root}
    todo = set(ports) - done
    progress = True
    while todo and progress:
        progress = False
        for pid in sorted(todo, key=lambda k: PKEY[k]):
            if NCONN[pid] > 1:
                continue      # a shared port can only be an end, never a start
            goals = {}
            for q in done:
                for n in pn.get(q, ()):
                    goals[n] = q
            starts = list(pn.get(pid, ()))
            path = bfs(G[net], starts, set(goals)) if starts else None
            if path:
                paths.append((pid, goals[path[-1]], path, net))
                done.add(pid)
                todo.discard(pid)
                progress = True
    if todo:
        islands.append((NETNAME.get(net, cid), sorted(PKEY[k] for k in todo)))

def emit(pid0, pid1, nodes):
    route = []
    sp, ep = PP[pid0], PP[pid1]
    w0 = 0.2
    for i, n in enumerate(nodes):
        if i + 1 < len(nodes) and "w" in G[cur_net][n].get(nodes[i + 1], {}):
            w0 = G[cur_net][n][nodes[i + 1]]["w"]
            break
    route.append({"route_type": "wire", "x": sp["x"], "y": sp["y"], "width": w0, "layer": nodes[0][2]})
    for i, n in enumerate(nodes):
        if i > 0:
            a = G[cur_net][nodes[i - 1]][n]
            if "via" in a:
                route.append({"route_type": "via", "x": n[0], "y": n[1], "from_layer": nodes[i - 1][2],
                              "to_layer": n[2], "via_diameter": a["via"][0], "via_hole_diameter": a["via"][1]})
                continue
            w = a["w"]
        else:
            w = w0
        route.append({"route_type": "wire", "x": n[0], "y": n[1], "width": w, "layer": n[2]})
    route.append({"route_type": "wire", "x": ep["x"], "y": ep["y"], "width": route[-1].get("width", w0),
                  "layer": nodes[-1][2]})
    # collapse consecutive duplicate wire points
    clean = []
    for p in route:
        if clean and p["route_type"] == "wire" and clean[-1]["route_type"] == "wire" \
                and abs(p["x"] - clean[-1]["x"]) < 1e-6 and abs(p["y"] - clean[-1]["y"]) < 1e-6 \
                and p["layer"] == clean[-1]["layer"]:
            continue
        clean.append(p)
    if len(clean) == 1:
        clean.append(dict(clean[0]))
    c, pin = PKEY[pid0]
    return {"connection": ".%s > .%s" % (c, pin), "route": clean,
            "_end": ".%s > .%s" % PKEY[pid1], "_net": NETNAME.get(cur_net, "")}

# Emit the router's own connections 1:1: every autorouted pcb_trace whose
# connectsTo is two real ports is one saved path (snapped to the port centres).
# GND escape stubs (port -> escape via into the L2 plane) and the router's
# GND-to-GND link between escape vias are not saved; the pours join GND.
def normalise(route):
    """wire(L1,xy) via(xy, L1->L2) wire(L2,xy): every layer change through a via"""
    res = []
    last = None   # last wire
    pending_via = None
    for p in route:
        if p["route_type"] == "via":
            pending_via = p
            continue
        if last is not None and (pending_via is not None or p["layer"] != last["layer"]):
            vx, vy = (pending_via["x"], pending_via["y"]) if pending_via else (last["x"], last["y"])
            if p["layer"] != last["layer"]:
                if (last["x"], last["y"]) != (vx, vy):
                    res.append(dict(last, x=vx, y=vy))
                via = {"route_type": "via", "x": vx, "y": vy, "from_layer": last["layer"], "to_layer": p["layer"],
                       "via_diameter": (pending_via or {}).get("via_diameter", 0.3),
                       "via_hole_diameter": (pending_via or {}).get("via_hole_diameter", 0.2)}
                res.append(via)
                res.append(dict(p, x=vx, y=vy))
            pending_via = None
        if not res or res[-1]["route_type"] != "wire" or (res[-1]["x"], res[-1]["y"], res[-1]["layer"]) != (p["x"], p["y"], p["layer"]):
            res.append(p)
        last = p
    return res

out = []
def centre_wire(pid, layer, w):
    q = PP[pid]
    return {"route_type": "wire", "x": q["x"], "y": q["y"], "width": w, "layer": layer}
EDGES = collections.defaultdict(list)   # net -> [(pa, pb, route points from pa to pb)]
IN_CONN = {p_ for v in CONN.values() for p_ in v}
STRAIGHT_PARTNER = {}
for tr in straight:
    ct = [c for c in (tr.get("connectsTo") or []) if c in PKEY]
    pts = [p for p in tr["route"] if "x" in p]
    ids = [p.get("start_pcb_port_id") or p.get("end_pcb_port_id") for p in pts]
    ids = [i for i in ids if i in PKEY]
    if len(ids) == 2:
        STRAIGHT_PARTNER[ids[0]] = ids[1]
        STRAIGHT_PARTNER[ids[1]] = ids[0]
DNP_SKIPPED = []
for tr in by["pcb_trace"]:
    if is_tsx_straight(tr):
        continue
    ct = tr.get("connectsTo") or []
    if len(ct) != 2 or not all(c in PKEY for c in ct):
        continue
    if any(PP[c].get("pcb_component_id") in DNP_COMP for c in ct):
        DNP_SKIPPED.append(tuple(PKEY[c] for c in ct))
        continue      # DNP pads are joined by explicit straight traces in the tsx
    net = port_net(ct[0])
    if NETNAME.get(net) == "GND":
        continue
    r = [p for p in tr["route"] if "x" in p]
    wires = [p for p in r if p["route_type"] == "wire"]
    if not wires:
        continue
    d0 = lambda pid, p: math.hypot(PP[pid]["x"] - p["x"], PP[pid]["y"] - p["y"])
    a_, b_ = ct
    if d0(a_, wires[0]) + d0(b_, wires[-1]) > d0(b_, wires[0]) + d0(a_, wires[-1]):
        a_, b_ = b_, a_
    # an end that is only reachable through an explicit tsx trace (e.g. U3.VSET,
    # tied to VOUT by a straight trace) is extended along that trace
    for end in (0, 1):
        pe = a_ if end == 0 else b_
        if pe not in IN_CONN and pe in STRAIGHT_PARTNER:
            q_ = STRAIGHT_PARTNER[pe]
            ws_ = [p for p in r if p["route_type"] == "wire"]
            L_ = ws_[0]["layer"] if end == 0 else ws_[-1]["layer"]
            ext = [{"route_type": "wire", "x": PP[pe]["x"], "y": PP[pe]["y"], "width": 0.2, "layer": L_},
                   {"route_type": "wire", "x": PP[q_]["x"], "y": PP[q_]["y"], "width": 0.2, "layer": L_}]
            if end == 0:
                r = ext[::-1] + r
                a_ = q_
            else:
                r = r + ext
                b_ = q_
    EDGES[net].append((a_, b_, r))
for net, edges in EDGES.items():
    net_out = []
    adj = collections.defaultdict(list)
    for i, (a_, b_, r) in enumerate(edges):
        adj[a_].append(i); adj[b_].append(i)
    used = set()
    seen = set()
    for root in sorted(adj, key=lambda k: (NCONN.get(k, 0) <= 1, PKEY[k])):
        if root in seen:
            continue
        seen.add(root)
        q = collections.deque([root])
        while q:
            n = q.popleft()
            for i in adj[n]:
                if i in used:
                    continue
                used.add(i)
                a_, b_, r = edges[i]
                child = b_ if a_ == n else a_
                if child in seen:
                    print("  CYCLE edge dropped", PKEY[a_], PKEY[b_])
                    continue
                seen.add(child)
                q.append(child)
                pts = r if a_ == child else r[::-1]
                ws = [p for p in pts if p["route_type"] == "wire"]
                route = [centre_wire(child, ws[0]["layer"], ws[0].get("width", 0.2))]
                route += [{k: v for k, v in p.items() if k not in ("start_pcb_port_id", "end_pcb_port_id")} for p in pts]
                route.append(centre_wire(n, ws[-1]["layer"], ws[-1].get("width", 0.2)))
                net_out.append({"connection": ".%s > .%s" % PKEY[child], "route": normalise(route)})
    out.extend(net_out[::-1])     # leaf-first: a port is consumed when its own path is replayed

# GND: saved separately for a fanout phase: escape stubs (port -> via into
# the L2 plane) and the router's port-to-port GND links. The router's link
# between two escape vias (no port at either end) is dropped.
gnd_out = []
for tr in by["pcb_trace"]:
    if is_tsx_straight(tr):
        continue
    ct = tr.get("connectsTo") or []
    real = [c for c in ct if c in PKEY]
    if not real or NETNAME.get(port_net(real[0])) != "GND":
        continue
    if any(PP[c].get("pcb_component_id") in DNP_COMP for c in real):
        continue
    r = [p for p in tr["route"] if "x" in p]
    ws = [p for p in r if p["route_type"] == "wire"]
    if not ws:
        continue
    clean = lambda p: {k: v for k, v in p.items() if k in ("route_type", "x", "y", "width", "layer", "from_layer", "to_layer", "via_diameter", "via_hole_diameter")}
    if len(real) == 2:
        a_, b_ = real
        d0 = lambda pid, p: math.hypot(PP[pid]["x"] - p["x"], PP[pid]["y"] - p["y"])
        if d0(a_, ws[0]) + d0(b_, ws[-1]) > d0(b_, ws[0]) + d0(a_, ws[-1]):
            a_, b_ = b_, a_
        route = [centre_wire(a_, ws[0]["layer"], ws[0].get("width", 0.2))] + [clean(p) for p in r] + \
                [centre_wire(b_, ws[-1]["layer"], ws[-1].get("width", 0.2))]
        gnd_out.append({"connection": ".%s > .%s" % PKEY[a_], "route": normalise(route), "_to": ".%s > .%s" % PKEY[b_]})
    elif len(real) == 1 and any("escape-via" in str(c) for c in ct):
        a_ = real[0]
        if math.hypot(PP[a_]["x"] - ws[-1]["x"], PP[a_]["y"] - ws[-1]["y"]) < math.hypot(PP[a_]["x"] - ws[0]["x"], PP[a_]["y"] - ws[0]["y"]):
            r = r[::-1]
            ws = ws[::-1]
        route = [centre_wire(a_, ws[0]["layer"], ws[0].get("width", 0.2))] + [clean(p) for p in r]
        if route[-1]["route_type"] == "via":
            v = route[-1]
            route.append({"route_type": "wire", "x": v["x"], "y": v["y"], "width": ws[-1].get("width", 0.2), "layer": v["to_layer"]})
        gnd_out.append({"connection": ".%s > .%s" % PKEY[a_], "route": normalise(route), "_escape": True})
print("  GND: %d escapes, %d links saved" % (sum(1 for g in gnd_out if g.get("_escape")), sum(1 for g in gnd_out if not g.get("_escape"))))

# coverage: every autorouter connection must be spanned by saved paths
SEL = {".%s > .%s" % v: k for k, v in PKEY.items()}
uf = {}
def f2(x):
    while uf.setdefault(x, x) != x:
        x = uf[x]
    return x
for r_ in out:
    a0 = SEL[r_["connection"]]
    ex, ey = r_["route"][-1]["x"], r_["route"][-1]["y"]
    b0 = min((k for k in PKEY if port_net(k) == port_net(a0)),
             key=lambda k: math.hypot(PP[k]["x"] - ex, PP[k]["y"] - ey))
    uf[f2(a0)] = f2(b0)
for cid, ports in CONN.items():
    if NETNAME.get(port_net(next(iter(ports)))) == "GND":
        continue
    roots = {f2(p_) for p_ in ports}
    if len(roots) > 1:
        print("  UNCOVERED", NETNAME.get(find(cid), cid), sorted(PKEY[p_] for p_ in ports))

# ---------------- GND escapes: one per GND port ------------------------------
seen_g = set()
gnd_keep = []
for g in gnd_out:
    if g.get("_escape") and g["connection"] not in seen_g:
        seen_g.add(g["connection"])
        gnd_keep.append(g)
gnd_out = gnd_keep
GND_ROOT = [k for k, v in NETNAME.items() if v == "GND"][0]
pad_layer = {}
for p_ in by["pcb_smtpad"]:
    if p_.get("pcb_port_id") in PKEY:
        pad_layer[p_["pcb_port_id"]] = p_["layer"]
SPID2PID_ALL = {PP[k]["source_port_id"]: k for k in PP if k in PKEY}
SEL2PID = {".%s > .%s" % v: k for k, v in PKEY.items()}
def escape(pid, vx, vy):
    L = pad_layer.get(pid, "top")
    x, y = PP[pid]["x"], PP[pid]["y"]
    r = [{"route_type": "wire", "x": x, "y": y, "width": 0.25, "layer": L}]
    if (abs(vx - x) > 1e-6 or abs(vy - y) > 1e-6):
        r.append({"route_type": "wire", "x": vx, "y": vy, "width": 0.25, "layer": L})
    r += [{"route_type": "via", "x": vx, "y": vy, "from_layer": L, "to_layer": "inner1", "via_diameter": 0.3, "via_hole_diameter": 0.2},
          {"route_type": "wire", "x": vx, "y": vy, "width": 0.25, "layer": "inner1"}]
    return r
for t in by["source_trace"]:
    if not t["connected_source_port_ids"] or find(t["connected_source_port_ids"][0]) != GND_ROOT:
        continue
    for sp_ in t["connected_source_port_ids"]:
        pid = SPID2PID_ALL.get(sp_)
        if pid is None:
            continue
        sel = ".%s > .%s" % PKEY[pid]
        if sel in seen_g:
            continue
        seen_g.add(sel)
        gnd_out.append({"connection": sel, "route": escape(pid, PP[pid]["x"], PP[pid]["y"]), "_synth": True})
for g in gnd_out:
    g.pop("_to", None)

# ---------------- hand fixes (board/routes_fixes.py) -----------------------
def W(x, y, layer, w=0.2):
    return {"route_type": "wire", "x": x, "y": y, "width": w, "layer": layer}
def V(x, y, a, b, dia=0.3, hole=0.2):
    return {"route_type": "via", "x": x, "y": y, "from_layer": a, "to_layer": b, "via_diameter": dia, "via_hole_diameter": hole}
def P(sel):
    q = PP[SEL2PID[sel]]
    return q["x"], q["y"]
FIXFILE = os.path.join(HERE, board, "routes_fixes.py")
if os.path.exists(FIXFILE):
    ns = {"routes": out, "gnd": gnd_out, "W": W, "V": V, "P": P, "normalise": normalise}
    exec(compile(open(FIXFILE).read(), FIXFILE, "exec"), ns)
    out, gnd_out = ns["routes"], ns["gnd"]

# ---------------- geometry check (all copper, by net and layer) -------------
def net_of_sel(sel):
    return port_net(SEL2PID[sel])
PADS = []    # (net, layers, x, y, hw, hh, label)
POLY = {}    # label -> polygon points (polygon pads)
for p_ in by["pcb_smtpad"]:
    pid = p_.get("pcb_port_id")
    if pid not in PKEY:
        continue
    if p_.get("shape") in ("rect", "rotated_rect", "pill", "rotated_pill"):
        hw, hh = p_["width"] / 2, p_["height"] / 2
        if round(p_.get("ccw_rotation", 0)) % 180 == 90:
            hw, hh = hh, hw
    elif p_.get("shape") == "circle":
        hw = hh = p_["radius"]
    else:
        xs = [q["x"] for q in p_.get("points", [])] or [p_.get("x", 0)]
        ys = [q["y"] for q in p_.get("points", [])] or [p_.get("y", 0)]
        POLY["%s.%s" % PKEY[pid] + "#%d" % len(PADS)] = [(q["x"], q["y"]) for q in p_.get("points", [])]
        PADS.append((port_net(pid), [p_["layer"]], (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2,
                     (max(xs) - min(xs)) / 2, (max(ys) - min(ys)) / 2, "%s.%s" % PKEY[pid] + "#%d" % len(PADS)))
        continue
    PADS.append((port_net(pid), [p_["layer"]], p_["x"], p_["y"], hw, hh, "%s.%s" % PKEY[pid]))
for p_ in by["pcb_plated_hole"]:
    pid = p_.get("pcb_port_id")
    if pid in PKEY:
        if p_.get("rect_pad_width"):
            hw_, hh_ = p_["rect_pad_width"] / 2, p_["rect_pad_height"] / 2
        else:
            hw_ = hh_ = (p_.get("outer_diameter") or p_.get("outer_width") or 1.6) / 2
        PADS.append((port_net(pid), LAYERS, p_["x"], p_["y"], hw_, hh_, "%s.%s" % PKEY[pid]))

def items(routes_list, tag):
    ws, vs = [], []
    for r_ in routes_list:
        net = net_of_sel(r_["connection"])
        prev = None
        for q in r_["route"]:
            if q["route_type"] == "via":
                vs.append([net, q["x"], q["y"], q["via_diameter"] / 2, "%s %s" % (tag, r_["connection"]), r_, q])
                prev = None
                continue
            if prev is not None and prev["layer"] == q["layer"]:
                ws.append((net, q["layer"], prev["x"], prev["y"], q["x"], q["y"], q.get("width", 0.2) / 2, "%s %s" % (tag, r_["connection"])))
            prev = q
    return ws, vs
def seg_dist(px, py, x1, y1, x2, y2):
    dx, dy = x2 - x1, y2 - y1
    L2 = dx * dx + dy * dy
    t = 0 if L2 == 0 else max(0, min(1, ((px - x1) * dx + (py - y1) * dy) / L2))
    return math.hypot(x1 + t * dx - px, y1 + t * dy - py)
def seg_seg(a, b):
    (x1, y1, x2, y2), (x3, y3, x4, y4) = a, b
    def ccw(ax, ay, bx, by_, cx, cy):
        return (cy - ay) * (bx - ax) > (by_ - ay) * (cx - ax)
    if ccw(x1, y1, x3, y3, x4, y4) != ccw(x2, y2, x3, y3, x4, y4) and ccw(x1, y1, x2, y2, x3, y3) != ccw(x1, y1, x2, y2, x4, y4):
        return 0.0
    return min(seg_dist(x1, y1, x3, y3, x4, y4), seg_dist(x2, y2, x3, y3, x4, y4),
               seg_dist(x3, y3, x1, y1, x2, y2), seg_dist(x4, y4, x1, y1, x2, y2))
def _box_dist(px, py, x, y, hw, hh):
    return math.hypot(max(abs(px - x) - hw, 0), max(abs(py - y) - hh, 0))
def _pt_in_poly(px, py, pts):
    c = False
    for i in range(len(pts)):
        (x1, y1), (x2, y2) = pts[i], pts[(i + 1) % len(pts)]
        if (y1 > py) != (y2 > py) and px < (x2 - x1) * (py - y1) / (y2 - y1) + x1:
            c = not c
    return c
_CUR_LABEL = [None]
def pad_dist_pt(px, py, pd):
    pts = POLY.get(pd[6])
    if not pts:
        return _box_dist(px, py, *pd[2:6])
    if _pt_in_poly(px, py, pts):
        return 0.0
    return min(seg_dist(px, py, pts[i][0], pts[i][1], pts[(i + 1) % len(pts)][0], pts[(i + 1) % len(pts)][1]) for i in range(len(pts)))
def box_dist(px, py, x, y, hw, hh):
    return _box_dist(px, py, x, y, hw, hh)
def seg_box(x1, y1, x2, y2, x, y, hw, hh):
    if (abs(x1 - x) <= hw and abs(y1 - y) <= hh) or (abs(x2 - x) <= hw and abs(y2 - y) <= hh):
        return 0.0
    c = [(x - hw, y - hh), (x + hw, y - hh), (x + hw, y + hh), (x - hw, y + hh)]
    return min(seg_seg((x1, y1, x2, y2), (c[i][0], c[i][1], c[(i + 1) % 4][0], c[(i + 1) % 4][1])) for i in range(4))

def seg_pad(seg, pd):
    pts = POLY.get(pd[6])
    if not pts:
        return seg_box(*seg, *pd[2:6])
    if _pt_in_poly(seg[0], seg[1], pts) or _pt_in_poly(seg[2], seg[3], pts):
        return 0.0
    return min(seg_seg(seg, (pts[i][0], pts[i][1], pts[(i + 1) % len(pts)][0], pts[(i + 1) % len(pts)][1])) for i in range(len(pts)))

straight_w = []
for tr in straight:
    # pcbStraightLine: one straight segment between the two ports (the
    # autorouted snapshot may show it bent by DRC repair; the frozen build does not)
    pts = [q for q in tr["route"] if q["route_type"] == "wire" and "x" in q]
    a_, b_ = pts[0], pts[-1]
    straight_w.append((trace_net(tr), a_["layer"], a_["x"], a_["y"], b_["x"], b_["y"], a_.get("width", 0.2) / 2, "tsx-straight"))
manual_v = [[GND_ROOT, v["x"], v["y"], v["outer_diameter"] / 2, "stitch", None, None] for v in by["pcb_via"]
            if not v.get("pcb_trace_id")]

BOARD = [e for e in by["pcb_board"]][0]
OUTLINE = BOARD.get("outline") or [
    {"x": -BOARD["width"] / 2, "y": -BOARD["height"] / 2}, {"x": BOARD["width"] / 2, "y": -BOARD["height"] / 2},
    {"x": BOARD["width"] / 2, "y": BOARD["height"] / 2}, {"x": -BOARD["width"] / 2, "y": BOARD["height"] / 2}]
def inside(x, y):
    c = False
    n = len(OUTLINE)
    for i in range(n):
        a1, b1 = OUTLINE[i], OUTLINE[(i + 1) % n]
        if (a1["y"] > y) != (b1["y"] > y) and x < (b1["x"] - a1["x"]) * (y - a1["y"]) / (b1["y"] - a1["y"]) + a1["x"]:
            c = not c
    return c
def edge_dist(x, y):
    n = len(OUTLINE)
    return min(seg_dist(x, y, OUTLINE[i]["x"], OUTLINE[i]["y"], OUTLINE[(i + 1) % n]["x"], OUTLINE[(i + 1) % n]["y"]) for i in range(n))
HOLES = [(h["x"], h["y"], h.get("hole_diameter", 3.2) / 2) for h in by["pcb_hole"]]
def wbox(w):
    return (min(w[2], w[4]) - w[6], min(w[3], w[5]) - w[6], max(w[2], w[4]) + w[6], max(w[3], w[5]) + w[6])
def near(b1, b2, m=MINCLR + 0.05):
    return not (b1[0] > b2[2] + m or b2[0] > b1[2] + m or b1[1] > b2[3] + m or b2[1] > b1[3] + m)
def check(ws_new, vs_new, ws_base, vs_base, pads=True, padlist=None):
    PADS_ = PADS if padlist is None else padlist
    bad = []
    allv = vs_base + vs_new
    allw = ws_base + ws_new
    for v in vs_new:
        n, x, y, r_, lab = v[:5]
        vb = (x - r_, y - r_, x + r_, y + r_)
        for w in allw:
            if w[0] != n and near(vb, wbox(w)) and seg_dist(x, y, *w[2:6]) - w[6] - r_ < MINCLR - 1e-6:
                bad.append(("via-wire", v, "%s [%s]" % (w[7], w[1])))
        if pads:
            for pd in PADS_:
                dd = pad_dist_pt(x, y, pd) - r_
                if (pd[0] != n and dd < MINCLR - 1e-6) or dd < 0.05:
                    bad.append(("via-pad", v, pd[6]))
        if not inside(x, y) or edge_dist(x, y) - r_ < 0.25:
            bad.append(("via-edge", v, "board edge"))
        for hx, hy, hr in HOLES:
            if math.hypot(x - hx, y - hy) - hr - r_ < 0.25:
                bad.append(("via-hole", v, "hole"))
        for u in allv:
            if u is not v and u[0] != n and math.hypot(x - u[1], y - u[2]) - r_ - u[3] < MINCLR - 1e-6:
                bad.append(("via-via", v, u[4]))
    for w in ws_new:
        bw = wbox(w)
        for hx, hy, hr in HOLES:
            if seg_dist(hx, hy, *w[2:6]) - hr - w[6] < 0.25:
                bad.append(("wire-hole", ("", w[2], w[3], 0, w[7]), "hole"))
        if min(edge_dist(w[2], w[3]), edge_dist(w[4], w[5]), min(seg_seg(w[2:6], (OUTLINE[i]["x"], OUTLINE[i]["y"], OUTLINE[(i + 1) % len(OUTLINE)]["x"], OUTLINE[(i + 1) % len(OUTLINE)]["y"])) for i in range(len(OUTLINE)))) < 0.33:
            bad.append(("wire-edge", ("", w[2], w[3], 0, w[7]), "board edge"))
        for w2 in allw:
            if w2 is w or w[0] == w2[0] or w[1] != w2[1] or not near(bw, wbox(w2)):
                continue
            if seg_seg(w[2:6], w2[2:6]) - w[6] - w2[6] < MINCLR - 1e-6:
                bad.append(("wire-wire", ("", w[2], w[3], 0, w[7]), "%s [%s]" % (w2[7], w[1])))
        if pads:
            for pd in PADS_:
                if pd[0] != w[0] and w[1] in pd[1] and near(bw, (pd[2] - pd[4], pd[3] - pd[5], pd[2] + pd[4], pd[3] + pd[5])) \
                        and seg_pad(w[2:6], pd) - w[6] < MINCLR - 1e-6:
                    bad.append(("wire-pad", ("", w[2], w[3], 0, w[7]), "%s [%s]" % (pd[6], w[1])))
    return bad

sig_ws, sig_vs = items(out, "sig")
base_ws = sig_ws + straight_w
base_vs = sig_vs + manual_v
gnd_items = [items([g], "gnd") for g in gnd_out]
moved = 0
OWNPAD = {}
for pd in PADS:
    OWNPAD.setdefault(pd[6].split("#")[0], pd)
def in_own_pad(g):
    """true if the escape is unbuildable: via on any pad, via or stub too near
    the board edge or a mounting hole"""
    for q in g["route"]:
        if q["route_type"] == "via":
            if any(pad_dist_pt(q["x"], q["y"], pd) < 0.15 + 0.1 for pd in PADS):
                return True
        if not inside(q["x"], q["y"]) or edge_dist(q["x"], q["y"]) < 0.6:
            return True
        if q["route_type"] == "via" and any(math.hypot(q["x"] - hx, q["y"] - hy) < hr + 0.5 for hx, hy, hr in HOLES):
            return True
    return False
for gi, g in enumerate(gnd_out):
    others_w = [w for j, it in enumerate(gnd_items) if j != gi for w in it[0]]
    others_v = [v for j, it in enumerate(gnd_items) if j != gi for v in it[1]]
    if not in_own_pad(g) and not check(*gnd_items[gi], base_ws + others_w, base_vs + others_v):
        continue
    pid = SEL2PID[g["connection"]]
    x0, y0 = PP[pid]["x"], PP[pid]["y"]
    pd = OWNPAD.get("%s.%s" % PKEY[pid])
    r0 = math.hypot(pd[4], pd[5]) if pd else 0.3
    zone = (x0 - 4, y0 - 4, x0 + 4, y0 + 4)
    lw = [w for w in base_ws + others_w if near(wbox(w), zone)]
    lv = [v for v in base_vs + others_v if near((v[1] - v[3], v[2] - v[3], v[1] + v[3], v[2] + v[3]), zone)]
    lp = [q for q in PADS if near((q[2] - q[4], q[3] - q[5], q[2] + q[4], q[3] + q[5]), zone)]
    found = None
    for rad in [r0 + 0.25 + 0.15 * i for i in range(12)]:
        for k in range(24):
            ang = 2 * math.pi * k / 24
            cand = {"connection": g["connection"], "route": escape(pid, x0 + rad * math.cos(ang), y0 + rad * math.sin(ang))}
            it = items([cand], "gnd")
            if not in_own_pad(cand) and not check(*it, lw, lv, padlist=lp):
                found = (cand, it)
                break
        if found:
            break
    if found:
        gnd_out[gi], gnd_items[gi] = found
        moved += 1
    else:
        print("  GND escape could not be placed:", g["connection"])
all_gw = [w for it in gnd_items for w in it[0]]
all_gv = [v for it in gnd_items for v in it[1]]
# nudge signal vias that violate clearance (move the via and the wire
# points that sit on it; try rings up to 0.7 mm)
nudged = 0
for rr in out:
    for qi, q in enumerate(rr["route"]):
        if q["route_type"] != "via":
            continue
        def viol():
            ws_, vs_ = items(out, "sig")
            me = [v for v in vs_ if v[6] is q]
            return check([], me, ws_ + straight_w + all_gw, [v for v in vs_ if v[6] is not q] + manual_v + all_gv)
        if not viol():
            continue
        x0, y0 = q["x"], q["y"]
        ends = (id(rr["route"][0]), id(rr["route"][-1]))
        same = [p_ for p_ in rr["route"] if p_["route_type"] == "wire" and id(p_) not in ends
                and abs(p_["x"] - x0) < 1e-9 and abs(p_["y"] - y0) < 1e-9]
        ok = False
        for rad in (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.85, 1.0, 1.2):
            for k in range(16):
                ang = 2 * math.pi * k / 16
                nx, ny = x0 + rad * math.cos(ang), y0 + rad * math.sin(ang)
                for p_ in same + [q]:
                    p_["x"], p_["y"] = nx, ny
                ws_, vs_ = items(out, "sig")
                if not viol() and not [b for b in check(ws_, [], straight_w + all_gw, []) if b[1][4] == "sig " + rr["connection"]]:
                    ok = True
                    break
            if ok:
                break
        if ok:
            nudged += 1
            rr["route"] = normalise(rr["route"])
        else:
            for p_ in same + [q]:
                p_["x"], p_["y"] = x0, y0
print("  signal vias nudged:", nudged)
sig_ws, sig_vs = items(out, "sig")
bad = check(sig_ws + all_gw, sig_vs + all_gv, straight_w, manual_v)

for g in gnd_out:
    g.pop("_escape", None); g.pop("_synth", None)
gtext = json.dumps(gnd_out, indent=1) + "\n"
GOUT = os.path.join(HERE, board, "index.gnd.routes.json")
if not os.path.exists(GOUT) or open(GOUT).read() != gtext:
    open(GOUT, "w").write(gtext)
text = json.dumps(out, indent=1) + "\n"
if not os.path.exists(OUT) or open(OUT).read() != text:
    open(OUT, "w").write(text)
print("%s: %d frozen paths, %d GND escapes (%d relocated), %d tsx straight traces" % (board, len(out), len(gnd_out), moved, len(straight)))
seenb = set()
for kind, v, other in bad:
    key = (kind, v[4], other)
    if key in seenb:
        continue
    seenb.add(key)
    print("  DRC %s: %s @(%.3f,%.3f) vs %s" % (kind, v[4], v[1], v[2], other))
sys.exit(1 if bad else 0)

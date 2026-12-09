"""Skywatch solar node: enclosure concept assembly.

World frame (mm): x = east, y = north (back of the case), z = up. The solar panel faces
south (-y). Origin = front-bottom-centre of the housing.

The parts:
- housing: open-backed box. Two floor vents at x = +/-85 under the mics, a top hole for
  the SMA bulkhead, a grommet hole behind the panel.
- rear lid (with pole bracket) closes the back, sealed by a gasket (not modelled).
- solar panel: 2 W 6 V, about 135 x 110 mm landscape, bonded to the front face, vertical,
  facing south (DESIGN.md s3.6).
- node PCB (180 x 30 x 1.6, from boards/node): horizontal on 8 mm standoffs, top side
  up. The IM73A135 mics are bottom-port, so sound comes through the PCB from below. A
  silicone gasket tube seals each mic hole to its floor vent, so the case cavity does not
  colour the sound. An ePTFE vent membrane sits on each vent and a foam windscreen pod
  sits under it.
- 1S2P LTO pack: 2 x LTO 18650 in a 2-cell holder on the inner front wall.
- wires: panel -> J1, battery -> J2, U.FL pigtail J4 -> SMA bulkhead -> 915 MHz whip,
  U.FL pigtail J7 -> 25 x 25 mm passive GNSS patch on the inside of the top wall.

Approximate placeholder dimensions (not from datasheets):
- panel 135 x 110 x 3
- 2 x 18650 holder 77 x 21 x 41
- JST PH vertical 6 x 4.5 x 6
- RAK3172 15.5 x 15 x 2.5
- whip 195 mm
"""

from __future__ import annotations

from cadgen import build123d as bd
from cadgen import glb, srgb, step

# ---- housing
W, D, H, T = 210.0, 56.0, 160.0, 3.0  # outer x-width, y-depth, z-height, wall
LID_T = 3.0
CY = D / 2  # y of the PCB centre line

# ---- PCB (boards/node/index.circuit.tsx), origin at board centre
BW, BH, PCB_T = 180.0, 30.0, 1.6
STANDOFF = 8.0
PCB_Z0 = T + STANDOFF  # bottom face of PCB
PCB_Z1 = PCB_Z0 + PCB_T
MIC_X = 85.0
HOLES = [(-86, 11), (-86, -11), (86, 11), (86, -11), (-30, -3), (30, 0)]

# ---- panel (front face, y = 0)
PW, PH, PT = 135.0, 110.0, 3.0
PANEL_Z0 = 45.0

# ---- battery holder (inner front wall)
BX, BLx, BLy, BLz = 35.0, 77.0, 21.0, 41.0
BZ0 = 52.0

# ---- antenna
ANT_X = 70.0


def box(cx, cy, cz, sx, sy, sz):
    """Axis-aligned box centred at (cx, cy, cz)."""
    return bd.Pos(cx, cy, cz) * bd.Box(sx, sy, sz)


def cyl(x, y, z0, r, h, axis="z"):
    c = bd.Cylinder(r, h, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))
    if axis == "x":
        c = bd.Rot(0, 90, 0) * c
    elif axis == "y":
        c = bd.Rot(-90, 0, 0) * c
    return bd.Pos(x, y, z0) * c


def wire(points, r):
    """Round cable swept along a spline through points."""
    path = bd.Spline(*[bd.Vector(*p) for p in points])
    plane = bd.Plane(origin=path @ 0, z_dir=path % 0)
    return bd.sweep(plane * bd.Circle(r), path=path)


def pcb_xy(px, py):
    return px, CY + py


def tag(shape, label, colour, alpha=1.0):
    shape.label = label
    shape.color = srgb(colour, alpha) if alpha < 1 else srgb(colour)
    return shape


# --------------------------------------------------------------------------- parts
def make_housing():
    outer = box(0, D / 2, H / 2, W, D, H)
    inner = box(0, (D + T) / 2 + 1, H / 2, W - 2 * T, D - T + 2, H - 2 * T)
    body = outer - inner
    for sx in (-1, 1):
        body -= cyl(sx * MIC_X, CY, -1, 4.0, T + 2)  # mic vents
    body -= cyl(ANT_X, CY, H - T - 1, 3.25, T + 2)  # SMA bulkhead
    body -= cyl(-40, -1, 70, 3.0, T + 2, axis="y")  # panel lead grommet
    # standoffs and lid screw bosses
    for hx, hy in HOLES:
        x, y = pcb_xy(hx, hy)
        body += cyl(x, y, T, 3.0, STANDOFF) - cyl(x, y, T, 1.25, STANDOFF + 0.1)
    for sx in (-1, 1):
        for z in (12, H - 12):
            body += box(sx * (W / 2 - T - 5), D - 6, z, 10, 12, 10) - cyl(
                sx * (W / 2 - T - 5), D - 13, z, 1.25, 14, axis="y"
            )
    return tag(body, "housing", "#D9DDE2", 0.32)


def make_lid():
    lid = box(0, D + LID_T / 2, H / 2, W, LID_T, H)
    for sx in (-1, 1):
        for z in (12, H - 12):
            lid -= cyl(sx * (W / 2 - T - 5), D - 1, z, 1.7, LID_T + 2, axis="y")
    return tag(lid, "rear_lid", "#D9DDE2", 0.28)


def make_bracket():
    plate = box(0, D + LID_T + 2.5, H / 2, 60, 5, 120)
    arm = box(0, D + LID_T + 5 + 6, H / 2, 20, 12, 120)
    ubolts = [
        bd.Pos(0, D + LID_T + 17 + 24, z) * bd.Torus(28, 2.5) for z in (H / 2 - 40, H / 2 + 40)
    ]
    b = plate + arm
    for u in ubolts:
        b += u - box(0, D + LID_T + 17 + 24 - 30, u.center().Z, 70, 60, 10)
    return tag(b, "pole_bracket", "#A9B0B8")


def make_pole():
    return tag(cyl(0, D + LID_T + 17 + 24, -140, 24, 420), "pole_48mm", "#8C939A")


def make_panel():
    frame = box(0, -PT / 2, PANEL_Z0 + PH / 2, PW, PT, PH)
    cells = bd.Compound(
        children=[
            box(-PW / 2 + 6 + 30.75 / 2 + i * 31.25, -PT - 0.15, PANEL_Z0 + 6 + 48.25 / 2 + j * 49.25, 30.75, 0.3, 48.25)
            for i in range(4)
            for j in range(2)
        ]
    )
    frame = tag(frame, "panel_backing", "#20252C")
    cells = tag(cells, "panel_cells", "#1D3A6E")
    return bd.Compound(children=[frame, cells], label="solar_panel_2W_6V")


def make_pcb():
    board = box(0, CY, PCB_Z0 + PCB_T / 2, BW, BH, PCB_T)
    for hx, hy in HOLES:
        x, y = pcb_xy(hx, hy)
        board -= cyl(x, y, PCB_Z0 - 1, 1.6, PCB_T + 2)
    parts = [tag(board, "pcb", "#1F6B3A")]

    def comp(name, px, py, sx, sy, sz, colour="#1A1A1A"):
        x, y = pcb_xy(px, py)
        parts.append(tag(box(x, y, PCB_Z1 + sz / 2, sx, sy, sz), name, colour))

    comp("M1_RAK3172", 12, 0, 15.5, 15, 2.5, "#C9CED4")
    for sx, n in ((-1, "MK1"), (1, "MK2")):
        comp(f"{n}_IM73A135", sx * MIC_X, 0, 4.0, 3.0, 1.2, "#BFC4C9")
        comp(f"U{1 if sx < 0 else 2}_TLV9002", sx * 75, 4, 3, 3, 1.1)
    comp("J1_panel", -59, 9.5, 6.0, 4.5, 6.0, "#F2F2EE")
    comp("J2_LTO", -14.5, 10.5, 6.0, 4.5, 6.0, "#F2F2EE")
    comp("J3_primary", -14.5, -10.5, 6.0, 4.5, 6.0, "#F2F2EE")
    comp("J4_UFL", 6.75, 12.4, 3.0, 3.0, 1.25, "#D4AF37")
    comp("U5_BQ24650", -46, 3, 3.5, 3.5, 1.0)
    comp("U6_TPS63802", -7, 0, 3.0, 2.0, 1.0)
    comp("L1_10uH", -36.8, 6.5, 5.0, 5.0, 4.0, "#3A3A3A")
    comp("J5_SWD", 34, -10, 12.7, 2.5, 8.5)
    comp("J6_UART", 34, 10, 12.7, 2.5, 8.5)
    comp("D1_LED_status", 22, -11, 1.6, 0.8, 0.6, "#E03030")  # proposed (SETUP.md)
    # GNSS (boards/node: U7 ATGM336H-5N31, U8 AT2659S LNA, J7 U.FL)
    comp("U7_ATGM336H", 46.9, -7.0, 9.7, 10.1, 2.4, "#C9CED4")
    comp("U8_AT2659S_LNA", 55.1, -11.25, 1.5, 1.1, 0.6)
    comp("J7_UFL_GNSS", 62.95, -12.2, 3.0, 3.0, 1.25, "#D4AF37")
    comp("Q8_GPS_switch", 38.6, -3.0, 2.9, 1.3, 1.0)
    return bd.Compound(children=parts, label="node_pcb")


def make_mic_path():
    out = []
    for sx, side in ((-1, "L"), (1, "R")):
        x = sx * MIC_X
        gasket = cyl(x, CY, T + 0.3, 5.0, STANDOFF - 0.3) - cyl(x, CY, T, 1.6, STANDOFF + 1)
        vent = cyl(x, CY, T, 6.0, 0.3)
        pod = bd.Pos(x, CY, 0) * bd.Sphere(17) - box(x, CY, 20, 40, 40, 40)
        out += [
            tag(gasket, f"mic_gasket_{side}", "#2B2B2B"),
            tag(vent, f"ePTFE_vent_{side}", "#FFFFFF"),
            tag(pod, f"windscreen_{side}", "#5A5F66", 0.55),
        ]
    return out


def make_battery():
    yb = T  # holder back against inner front wall
    back = box(BX, yb + 1, BZ0 + BLz / 2, BLx, 2, BLz)
    ends = [box(BX + s * (BLx / 2 - 1.5), yb + BLy / 2, BZ0 + BLz / 2, 3, BLy, BLz) for s in (-1, 1)]
    divider = box(BX, yb + 4, BZ0 + BLz / 2, BLx - 6, 6, 2)
    holder = back + ends[0] + ends[1] + divider
    parts = [tag(holder, "battery_holder_2x18650", "#151515")]
    for i, z in enumerate((BZ0 + 10.5, BZ0 + 30.5)):
        cell = cyl(BX - 32.5, yb + 2 + 9.3, z, 9.2, 65, axis="x")
        parts.append(tag(cell, f"LTO_18650_{i + 1}", "#2E7D6B"))
    return bd.Compound(children=parts, label="battery_1S2P_LTO")


def make_wires():
    j1x, j1y = pcb_xy(-59, 9.5)
    j2x, j2y = pcb_xy(-14.5, 10.5)
    j4x, j4y = pcb_xy(6.75, 12.4)
    top = PCB_Z1 + 6.0
    out = []
    # panel lead: through the grommet behind the panel, down to J1
    for dx, col, n in ((-1.0, "#C0392B", "pos"), (1.0, "#111111", "neg")):
        pts = [(-40 + dx, -1.5, 70), (-40 + dx, 8, 70), (-50 + dx, 25, 55), (-58 + dx, j1y, 35), (j1x + dx, j1y, top + 4), (j1x + dx, j1y, top)]
        out.append(tag(wire(pts, 0.9), f"wire_panel_{n}", col))
    # battery lead: from the holder's west end down to J2
    hx = BX - BLx / 2 - 1
    for dz, col, n in ((-1.0, "#C0392B", "pos"), (1.0, "#111111", "neg")):
        pts = [(hx, 12, BZ0 + 20 + dz), (hx - 6, 16, BZ0 + 10 + dz), (j2x + dz, j2y - 6, 30), (j2x + dz, j2y, top + 5), (j2x + dz, j2y, top)]
        out.append(tag(wire(pts, 0.8), f"wire_batt_{n}", col))
    # U.FL pigtail to the SMA bulkhead
    pts = [(j4x, j4y, PCB_Z1 + 1.3), (j4x, j4y + 2, 22), (20, 46, 60), (55, 46, 115), (ANT_X, CY + 4, 138), (ANT_X, CY, H - T - 12)]
    out.append(tag(wire(pts, 0.75), "ufl_pigtail", "#3C3C3C"))
    # GNSS: passive 25 x 25 mm ceramic patch on the inside of the top wall, sky-facing,
    # well away from the 915 MHz whip at x = +70. Pigtail from J7 runs up the rear of the case.
    gx, gy = -10.0, CY
    # 50 x 50 mm metal ground plate under the patch (antenna study proposal 2: +6.8 dB zenith RHCP,
    # restores the resonance with a patch ordered tuned for this plate under a 3 mm lid).
    patch_gnd = box(gx, gy, H - T - 4.0 - 0.4, 50, 50, 0.8)
    ceramic = box(gx, gy, H - T - 2.0, 25, 25, 4.0)
    out.append(tag(ceramic, "gnss_patch_25mm", "#C8B48A"))
    out.append(tag(patch_gnd, "gnss_ground_plate_50mm", "#B0B4B8"))
    j7x, j7y = pcb_xy(62.95, -12.2)
    pts = [(j7x, j7y, PCB_Z1 + 1.3), (j7x - 2, j7y, 22), (60, 50, 35), (30, 50, 110), (gx + 4, 44, 140), (gx, gy, H - T - 4.8)]
    out.append(tag(wire(pts, 0.6), "ufl_pigtail_gnss", "#7A5A2E"))
    # grommet
    out.append(tag(cyl(-40, -0.5, 70, 4.2, T + 1, axis="y") - cyl(-40, -1, 70, 2.4, T + 2, axis="y"), "grommet", "#222222"))
    return out


def make_antenna():
    sma_in = cyl(ANT_X, CY, H - T - 12, 3.2, 12)
    nut = bd.Pos(ANT_X, CY, H) * bd.Cylinder(5.0, 3, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))
    sma = tag(sma_in + nut + cyl(ANT_X, CY, H + 3, 3.2, 6), "sma_bulkhead", "#D4AF37")
    base = cyl(ANT_X, CY, H + 9, 5.0, 18)
    whip = bd.Pos(ANT_X, CY, H + 27) * bd.Cone(4.0, 2.5, 177, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))
    ant = tag(base + whip, "antenna_915MHz", "#1C1C1C")
    return [sma, ant]


def make_marks():
    """Proposed (SETUP.md): light pipe for the status LED and the magnet-wake spot."""
    lp = cyl(60, -0.6, 25, 2.0, T + 0.6, axis="y")
    mag = cyl(-60, -0.4, 25, 6.0, 0.4, axis="y")
    return [tag(lp, "led_light_pipe", "#F5F5F5", 0.7), tag(mag, "magnet_wake_spot", "#E0A030")]


@glb(out="../GLB/node_case.glb")
@step(out="../STEP/node_case.step")
def node_case():
    parts = [
        make_housing(),
        make_lid(),
        make_panel(),
        make_pcb(),
        make_battery(),
        *make_mic_path(),
        *make_wires(),
        *make_antenna(),
        *make_marks(),
        make_bracket(),
        make_pole(),
    ]
    return bd.Compound(children=parts, label="skywatch_node")


if __name__ == "__main__":
    node_case()

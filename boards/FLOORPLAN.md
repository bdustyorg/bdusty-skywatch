# skywatch boards: floorplan

Written 2026-11-22 against `hub/index.circuit.tsx` and `node/index.circuit.tsx` as they stood at 15:24, and the builds in `*/dist/index/circuit.json` (hub 15:06, node 15:27).

**Status of this plan.** Nothing here has been built. Coordinates were checked for overlap with bounding boxes only, using pad extents from the last build. Pad positions quoted after a rotation assume `pcbRotation` is counter-clockwise on top of the pad offsets seen in the last build; each rotated part has an "expect" line so you can confirm after the first build.

**Conventions.** Origin at board centre, mm, +x right, +y up (confirmed in both tsx files). Layers are named L1 (top) to L4 (bottom); tscircuit calls L2 `inner1` and L3 `inner2`. Passive rotation as built: `rot 0` puts pin1 at −x, `rot 90` puts pin1 at −y, `rot 270` puts pin1 at +y.

**Both boards have `placementDrcChecksDisabled`.** Overlaps are therefore not reported by the normal build. Run the separate placement check after applying this plan.

---

# Hub board

## H1. Outline and stackup

| Item | Value |
|---|---|
| Outline | 96 x 52 mm (x −48..48, y −26..26), unchanged |
| Antenna notch | 14 x 9.5 mm open notch under the Pico 2 W antenna, follows `PICO_X` |
| Stackup | 4 layers, 1.6 mm, JLC04161H-7628 as already assumed |
| L1 | Components, all 1090 MHz RF, GND pour (0.2 mm gap = GCPW side ground) |
| L2 (`inner1`) | Solid GND. **No traces at all** |
| L3 (`inner2`) | Power distribution and the LoRa bus |
| L4 | GND pour, crossings under the Pico and under the shield |
| 50 Ω GCPW | 0.30 mm trace, 0.20 mm gap (50.6 Ω, 2-D solver; was 0.36 mm = 46.2 Ω). Still to be checked in the JLC calculator |

Edges:

| Edge | Connector | Reason |
|---|---|---|
| Right (+x) | J1 edge SMA, y = −14 | 1090 MHz feed enters at the board edge and runs straight into the shield; antenna coax leaves away from the USB cable |
| Top (+y), left | Pico USB | Module top edge is flush with the board edge; USB is the only power and data cable |
| Bottom-left | Pico 2 W antenna (notch) | Furthest corner from the 1090 input (about 75 mm) and from the LoRa module |
| On board, x≈12, y≈10 | E22 IPEX (LoRa antenna) | Pigtail to a bulkhead SMA. Route it up and to the right, over the free quadrant, never across the shield |

## H2. Logical blocks

| Block | Parts |
|---|---|
| A. MCU | M1 (Pico 2 W) |
| B. LoRa | U7 (E22-900M22S), C45, C46, R50 |
| C. LoRa power | FB1, C40, C44, U6 |
| D. RF power | U5, C41, C42, R40, R41, FB2, C43 |
| E1. 1090 input stage | J1 (outside the can), FL1, C1, U1, R10, C12, L1, C10, C11, R11, R12, C2 |
| E2. 1090 second stage + detector | FL2, C3, U2, R20, C22, L2, C20, C21, R21, R22, C4, RA1, RA2, RA3, R30, C30, U3, C31, C32, C33, R31 |
| F. Comparator + threshold | FB3, U4, C37, R32, R33, R34, R35, R36, C35, C36, and C34 (placed at the Pico ADC pin) |
| Mechanical | H1 to H4, stitch and fence vias, shield land |

## H3. Block placement

| Block | x range | y range |
|---|---|---|
| A. MCU | −39.5 .. −18.5 | −25 .. 26 (notch x −36..−22, y −26..−16.5) |
| B. LoRa | −6 .. 14.5 | 5.5 .. 25.5 |
| C. LoRa power | −18 .. −9.5 | 20 .. 25.5 |
| D. RF power | 18 .. 37 | −3 .. 3 |
| E1 + E2 (shield land) | −4.2 .. 41.6 | −21 .. −7 |
| F. Comparator | −17.5 .. −5 | −22 .. −4 |
| Free (silkscreen, future 978 MHz or second LoRa radio) | 15 .. 48 | 4 .. 26 |

```
 y=+26 +--USB---------------------------------------------+
       |H3 +------+ FB1 U6     C45 C46 R50              H1 |
       |   |      |  [C]     +----------------+            |
       |   |  M1  |          | U7  E22   IPEX>|   (free)   |
       |   | Pico |   SPI    |      [B]       |            |
       |   | 2 W  |<---------+----------------+            |
  y=0  |   |      | C34               U5 C42 R40 FB2 C43   |
       |   | [A]  |    FB3               [D RF power]      |
       |   |      |     +===============+============+     |
       |   |      | U4  | U3 RA U2  FL2 | U1     FL1 | J1 ===> SMA
       |   |      | [F] |     [E2]      |    [E1]    |     |
       |H4 +-+  +-+     +===============+============+  H2 |
 y=-26 +-----+  +-----------------------------------------+
     x=-48  notch                                      x=+48
```

The overall arrangement is already right: digital and LoRa top-left, 1090 analog bottom-right, comparator between the detector and the Pico pin it drives. The changes below tighten it; none moves a block to a different quadrant.

## H4. Placement rules inside each block

**E1/E2, RF chain.** Signal flows right to left on y = −14.

- Order (LNA first since 2026-11-23, sim-circuit/rf P1): J1 → C1 → U1 → C2 → FL1 → C3 → U2 → C4 → FL2 → RA1 → C30 → U3. Every series part sits with both pads on the line; nothing on a stub longer than 1.5 mm.
- L1 and L2 (18 nH chokes) hang off the RFOUT side with the hot pad as close to the line as the 0603 allows. C10 + C11 at the cold end of L1, C20 + C21 at the cold end of L2, within 1 mm.
- R10/C12 at U1 Vbias (pin 1), R20/C22 at U2 Vbias. R11/R12 at U1 SHUTDOWN, R21/R22 at U2 SHUTDOWN. These are fine as placed.
- U1 and U2 exposed pads: two 0.2/0.45 mm vias each into L2. This is the only heatsinking they get (about 0.2 W each at 3.3 V).
- **Keep-out under FL1 and FL2:** on L1 only the six pads and GND pour between them; no signal trace passes under a SAW body on L1 or L3. One GND via beside each of the four GND pads.
- **U3 AD8313 decoupling.** Pads as built: VPOS1 (2.15, −14.65), INHI (2.15, −14.0), INLO (2.15, −13.35), VPOS2 (2.15, −12.7). Today C32 and C33 both sit north of the part and VPOS1 has nothing within 3.5 mm.
  - C32 (100 nF) → VPOS2: (2.15, −11.2) rot 90, supply pad down.
  - C33 (100 pF) → VPOS1: (2.15, −16.1) rot 270, supply pad up.
  - C31 (INLO to GND) → (3.9, −12.6) rot 90, INLO pad down.
  - Better: give each VPOS pin its own 100 nF + 100 pF pair (two new caps). Check against the AD8313 datasheet layout.
- R31 stays at U3 VOUT (isolates the detector from the trace). **C34 moves to the Pico:** (−16.6, 1.77), beside GP26 (pin 31), GND end tied to AGND (pin 33).

**Shield.**

- Fence rows at RF_Y ± 7 (y = −21 and −7) instead of ± 6.2. C11 and C21 at y = −19.1 are only 0.4 mm from a land at −20.2.
- Shield land: 0.8 mm exposed GND track on the rectangle x −4.2..41.6, y −21..−7. That puts **FL1 inside** (today it is outside the silkscreen rectangle) and U4 outside.
- **Restore the top fence between x = 26 and 46.** The current code skips it, so the first LNA stage has no north wall.
- Septum: a column of GND vias at x = 24.6 (between FL1 and C3 since the 2026-11-23 LNA-first swap), y = −14 ± 1.5, ± 3.5, ± 5.5. There is roughly 40 dB of gain inside one cavity; the septum puts the two LNAs in separate compartments.
- Leave 1.5 mm gaps in the land where L1 traces cross it: RF in at (41.6, −14) and DET_OUT out at (−4.2, −14.6). Everything else (V_LNA, V3V3_RF, LNA_SD) enters on L4 and comes up through a via inside.
- Shield cans this size are not a stock item I can vouch for. Either size the land to a can you have picked, or use SMT shield clips on the land with a folded tin lid.

**F, comparator.** U4 moves 2.5 mm left (X_U4 = −9.5) so its parts clear the west shield wall.

- C37 (100 nF) → U4 V_POS (pin 4, at (−10.85, −13.05)): place at (−10.85, −11.6) rot 90. Add 1 to 2.2 µF beside it if there is room; TLV3501 is fast enough to want it.
- R32 within 1 mm of IN_POS, R36 (33 Ω) within 1 mm of OUT.
- VTH network (R33, R34, C35, R35, C36) stays south of U4, outside the shield.
- FB3 → (−8, −6), on the V3V3_RF feed just before C37.

**D, RF power. Both LDOs are the wrong way round for their capacitors.** As built, TPS7A20 IN is on the right (+1.10, −0.95) and OUT on the left (−1.10, −0.95), but the input cap is on the left and the output cap on the right, about 4.5 mm from their pins with the traces crossing the part.

- Rotate U5 and U6 by 180. Expect IN at (−1.10, +0.95), EN at (−1.10, −0.95), OUT at (+1.10, +0.95) relative to the part.
- C41 (1 µF) within 1 mm of U5 IN; C42 (10 µF) within 1.5 mm of U5 OUT.
- R40/R41 → FB2 → C43 in a row to the right. C43 is the V_LNA bulk; the feed then drops to L4.
- U5 dissipates about 0.25 W (140 mA from 5 V to 3.3 V). Give its GND pin a short fat connection and two vias.
- The block moves from y ≈ 8 to y ≈ 0: closer to the LNAs it feeds and further from the E22 antenna end.

**C and B, LoRa.** Keep U7 at rot 90 (SPI pins along its bottom edge facing the Pico, antenna end pointing at the free quadrant).

- **C46 is on the wrong side of the module.** U7 VCC (pin 9) is on the top row, at (−1.46, 20.9) with E22_X = 4. C46 sits at (2, 5.5), 16 mm away. Move C46 to (−2.1, 22.7) rot 180, straddling VCC and GND10.
- C45 (22 µF) → (−2.1, 24.4), directly above C46. U6 output feeds C45 → C46 → VCC.
- U6 → (−11.5, 23) rot 180, with C44 at its IN pin and FB1/C40 between it and the Pico VBUS pin.
- R50 (DIO2 → TXEN, DNP) → (0.45, 22.9). DIO2 (−0.19, 20.9) and TXEN (1.08, 20.9) are adjacent pins; today R50 is at (14, 4) and drags the TXEN net across the board.
- U7 pin 21 (ANT stamp pad) stays unconnected with no copper stub; the IPEX is the antenna port.

**Quiet versus noisy.** The comparator output (COMP_OUT, nanosecond edges) and the LoRa bus stay west of x = −5. Nothing digital enters the shield. The E22 can transmit at +22 dBm on 915 MHz and the AD8313 is broadband, so the LoRa pigtail must not drape over the shield.

## H5. Fixes for the build errors

1. **Via-to-trace clearance on LORA_TXEN** (0.088 mm vs 0.1 mm, at (−23.6, 19.4), beside Pico GND pin 38). TXEN leaves the top row of U7, wraps round U6 and dives under the Pico. Moving R50 next to U7 and moving the LoRa power block (above) changes that route. Send the nine LoRa nets under the Pico on L4, with vias east of x = −18, none under the module body.
2. **RF trace on the ground layer (not reported as an error).** `.FL2 > .OUT to .C3 > .pin2` goes top → L2 → top through two vias over 0.9 mm, at x 18.0 to 18.9. The stitch pair at x = 18 sits in the 2.1 mm gap between the FL2 pad and the C3 pad and squeezes the router. `rfKeep` lists the SAWs and ICs but not C1 to C4.
   - Add X_C1..X_C4 to the keep list (1.3 mm window is enough for an 0402), or drop in-line stitching wherever pad-to-pad distance is under 2.5 mm.
   - Move the in-line stitch rows from RF_Y ± 1.15 to ± 1.5.
   - A 0.9 mm `C43 → V_LNA` segment is also on L2 at (32.2, −14); it goes away once V_LNA is routed on L4.
   - After every build, check that no `pcb_trace` has a wire on `inner1`.
3. **Mounting-hole screw heads touch the Pico pads.** H3/H4 at x = −44.5 leave 0 to 0.3 mm between a 6 mm screw head and the pads of pins 1 and 20. Set `PICO_X = −29` (2 mm right) and move the holes to (±45, ±23). E22_X goes to 4 to keep the gap to the Pico.
4. H4 is a steel screw 8 mm from the Pico 2 W antenna. Use a nylon screw there if Wi-Fi is used.

## H6. Starting coordinates

| Ref | pcbX | pcbY | rot | Note |
|---|---|---|---|---|
| M1 | −29 | 0.5 | 0 | `PICO_X = −29`; notch follows |
| U7 | 4 | 14 | 90 | `E22_X = 4`; IPEX ends up near (12, 10) |
| U6 | −11.5 | 23 | 180 | expect IN at (−12.6, 23.95), OUT at (−10.4, 23.95) |
| FB1 | −16.2 | 24.2 | 0 | beside VBUS pin 40 at (−19.9, 24.6) |
| C40 | −16.2 | 22.2 | 0 | |
| C44 | −14.1 | 23.5 | 270 | at U6 IN |
| C45 | −2.1 | 24.4 | 180 | |
| C46 | −2.1 | 22.7 | 180 | supply pad over VCC |
| R50 | 0.45 | 22.9 | 0 | DNP |
| U5 | 22 | 0 | 180 | expect IN at (20.9, 0.95), OUT at (23.1, 0.95) |
| C41 | 19.3 | 0.5 | 270 | supply pad up, at IN |
| C42 | 25.0 | 0.5 | 270 | output pad up, at OUT |
| R40 / R41 | 28 | −0.8 / 1.8 | 0 | |
| FB2 | 31.5 | −0.8 | 0 | |
| C43 | 35 | −0.8 | 90 | |
| J1 | 45.1 | −14 | 0 | unchanged |
| U1 | 36.5 | −13.75 | 180 | 2026-11-23 LNA-first (was FL1 38 / U1 30) |
| FL1 | 28 | −14 | 180 | 2026-11-23 |
| U2 | 20 | −13.75 | 180 | 2026-11-23 (was FL2 21.5 / U2 13.5) |
| FL2 | 11.5 | −14 | 180 | 2026-11-23 |
| C1 / C2 / C3 / C4 | 40 / 32.5 / 23.5 / 16 | −14 | 0 | 2026-11-23; bias parts keep their offsets from U1/U2 |
| U3 | 0 | −13.675 | 90 | unchanged |
| C32 / C33 / C31 | 2.15 / 2.15 / 3.9 | −11.2 / −16.1 / −12.6 | 90 / 270 / 90 | see H4 |
| U4 | −9.5 | −14 | 0 | `X_U4 = −9.5`; its passives follow the existing offsets |
| C37 | −10.85 | −11.6 | 90 | |
| FB3 | −8 | −6 | 0 | |
| C34 | −16.6 | 1.77 | 0 | at Pico pin 31 |
| H1..H4 | ±45 | ±23 | – | 3.2 mm |

RA1 to RA3, R30 and C30 keep their positions. C1 to C4 and the LNA bias parts moved with the 2026-11-23 LNA-first swap (rows above).

## H7. Routing guidance

Hand-route, in this order:

1. **RF line** J1 → U3 INHI: L1 only, 0.30 mm, `pcbStraightLine`, no vias. The segments are all under 3 mm.
2. **L1 and L2 choke taps**, 0.25 mm straight, as now.
3. **DET_OUT** (U3 VOUT → R32, R33, R31): short, on L1, through the gap in the west shield wall.
4. **COMP_OUT** (R36 → Pico GP16, pin 21 at (−19.9, −23.6)): one direct L1 trace south-west, about 12 mm. Keep it out from under the shield.

Power widths:

| Net | Width | Layer |
|---|---|---|
| VBUS, VBUS_F | 0.5 mm | L1 along the top edge to U6; L3 across to U5 |
| V3V3_LORA | 0.5 mm | L1, 9 mm |
| V3V3_RF | 0.4 mm | L1 to FB3; L4 into the shield, up at C32/C33 |
| VLNA_SRC, V_LNA | 0.4 mm | L1 to C43, then L4 under the chain, up through one via each at C11 and C21 |
| V_CMP | 0.3 mm | L1 |

Leave to the autorouter: the LoRa SPI and control nets, THR_PWM, LNA_SD, DET_ADC, all GND connections.

## H8. Part and design notes

- **1090 MHz only.** DESIGN.md §2 says a 1090-only receiver mislabels UAT (978 MHz) traffic as non-ADS-B. This board does not receive 978 MHz. The free quadrant is where a second chain would go.
- **Nine LoRa nets cross under the Pico** because they use GP6 to GP14 on the far (left) column. A remap would remove most of the crossing: SPI0 on GP19 (MOSI), GP20 (MISO), GP21 (NSS), GP22 (SCK), BUSY on GP27, DIO1 on GP28, all on the column facing U7. The ADS-B pins (GP16, GP17, GP18, GP26) stay. This is a netlist and firmware change and puts SPI edges two pins from the ADC input, so it is your call; the floorplan works either way.

---

# Node board

## N1. Outline and stackup

| Item | Value |
|---|---|
| Outline | 180 x 30 mm, 2 mm corner radius, unchanged (x −90..90, y −15..15) |
| Stackup | 4 layers, 1.6 mm (the tsx header comment still says 2 layers) |
| L1 | All components, switcher loops, RF launch |
| L2 (`inner1`) | Solid GND, no traces |
| L3 (`inner2`) | Quiet analog corridor (MIC1_AMP, VA, VREF), slow signals |
| L4 | GND pour, remaining crossings. **This is the face with the two sound ports** |

**How the second mic is handled.** MK1 and MK2 are both on this board, at x = −85 and x = +85, so the board length sets the 170 mm spacing. That meets DESIGN.md §1.6 (15 to 20 cm). Consequences:

- Both IM73A135 are bottom-port. The ports open on L4 at (±85, −0.71). **The board mounts with L4 against the inside of the enclosure wall**, with a gasket and ePTFE vent at each port.
- Each mic's gain stage is beside the mic, so only the amplified (x100, low impedance) signal makes the long run to the ADC. That part is right.
- 170 mm does not fit inside one 90 mm foam ball (DESIGN.md §3.7). Each port needs its own wind screen, or one large one. This is an enclosure decision, not a layout one.
- Fallback if the enclosure cannot take a 180 mm board: make each mic end (x beyond ±66) a snap-off tab carrying four nets (VA, VREF, GND, MICn_AMP) on a 4-pad footprint. The block boundaries below are drawn so that this is possible later.

Edges:

| Edge | What | Reason |
|---|---|---|
| Both short ends | MK1, MK2, ports through L4 | Maximum spacing; ends are clamped by the mounting screws that compress the port gaskets |
| Top (+y) | J1 solar in, charger power train, J2 LTO pack, J4 u.FL, J6 UART | All cable and RF activity on one edge; pigtail and harness leave the same way |
| Bottom (−y) | J3 primary pack, J5 SWD, quiet analog corridor on L3 | Nothing switching or radiating along this edge |

J1 to J3, J5, J6 and JP1 are through-hole and their pins protrude from L4, the face that sits on the wall. Use stand-offs and gaskets at least 3.5 mm thick, or change J1 to J3 to the side-entry SMT version.

## N2. Logical blocks

| Block | Parts |
|---|---|
| B1. Mic A front end | MK1, C101, C102, C103, R101 to R106, U1, C104, C105 |
| B2. Solar in + charger | J1, D1, C20, C21, R20, C22, R21, R22, U5, R23, R24, C23, C24, D2, C25, Q2, Q3, L1, R25, C26, C27, C28, R26, R27 |
| B3. Battery connect + select | J2, Q4, R28 (LTO); J3, Q5, R29 (primary); JP1 |
| B4. Battery sense | Q6, Q7, R32, R33, R34, R35 (C33 goes at the MCU pin) |
| B5. Buck-boost 3.3 V | U6, L2, C30, C31, C32, R30, R31, R36 |
| B6. MCU + RF | M1, C1, C2, C3, R2, R1, C4, J4, R10, C10, R11, C11, C33 |
| B7. Debug | J5, J6 |
| B8. Analog rail + VREF | Q1, R12, R13, C12, R14, R15, C13 |
| B9. Temperature + I2C | U3, C14, R16, R17 |
| B10. Mic B front end | MK2, C201, C202, C203, R201 to R206, U2, C204, C205 |
| B11. GNSS (added after this floorplan) | U7 ATGM336H, U8 AT2659S, L3, C40-C46, J7, Q8, Q9, R40-R43 |
| Mechanical | H1 to H4, new H5, H6 |

## N3. Block placement

| Block | x range | y range |
|---|---|---|
| B1 Mic A | −90 .. −66 | −8 .. 8 |
| B2 Charger | −62 .. −24 | −2 .. 14 |
| B3 Battery | −23 .. −9 | LTO 8 .. 14, primary −14 .. −8, JP1 at x −21..−18, y −4..4 |
| B4 Battery sense | −17.5 .. −9 | 4.3 .. 8 |
| B5 Buck-boost | −12.5 .. −2.5 | −4 .. 4 |
| B6 MCU + RF | 3 .. 27 | −13 .. 14.5 |
| B7 Debug | 28 .. 40 | 8.5 .. 11.5 and −11.5 .. −8.5 |
| B8 Analog rail | 42 .. 58 | 0.5 .. 7.5 (unchanged) |
| B9 Temperature | 49 .. 61.5 | −8 .. −2.5 (unchanged) |
| B10 Mic B | 66 .. 90 | −8 .. 8 |
| Quiet corridor (L3) | −66 .. 45 | −13.6 .. −12.4 |
| B11 GNSS (switch, module, LNA, J7) | 32 .. 65 | −14.5 .. −1.5 (R16/R17 moved 4 mm east within B9; J7 at (62.95, −12.2)) |

```
        x=-90      -66 -62            -24      -9  -2.5 3            27   40  42    62 66        +90
 y=+15 +-----------------------------------------------------------------------------------------+
       |H1          | J1 D1 Cin Q2Q3 L1 R25 Co | Q4 J2 |      | J4(u.FL)   | J6 |           |   H3 |
       |            |    U5        [B2]        |  Q6 Q7|      |  R1        |    | Q1 VA VREF|      |
  y=0  |MK1  U1 --> |                          |JP1  U6 L2    |   M1  ADC<-|(H6)|   [B8]    |<-U2 MK2
       |  [B1]      |    (empty, quiet)   (H5) |    [B5]      |  [B6]      |    | U3  [B9]  | [B10]|
       |H2          |                          | Q5 J3 |      | C2 C1 C3   | J5 |           |   H4 |
 y=-15 +----------- ==== L3 quiet corridor: MIC1_AMP, VA, VREF (y = -13) ===========-------------+
```

Distances that matter: Q2/Q3/L1 (charger switch node) are 30 mm from U1 and 120 mm from U2. U6/L2 (always-on buck-boost) are 68 mm from U1 and 82 mm from U2, and 6.5 mm from M1 (was 3 mm). U3 (TMP102) is 100 mm from the charger.

## N4. Placement rules inside each block

**B1 and B10, mic front ends.** Signal flows from the mic toward board centre.

- Rotate the op-amps so stage A inputs face the mic and the stage B output faces the centre: U1 rot 270 at (−75.5, 0), U2 rot 90 at (75.5, 0). Expect U1 pins 1 to 4 (OUTA, INA−, INA+, V−) on the left at x = −77.63, top to bottom, and pins 5 to 8 on the right, bottom to top. Today pin 3's input network (R101, R103) is on the far side of the IC from pin 3.
- C102/C103 side by side 3.5 mm inboard of the mic, then R101/R102, as one matched differential pair. Today C103 is at y = −2.2 while both mic outputs are at y = +1.47. The chain from the outer mic pad takes the upper row.
- R104 bridges pins 1 and 2 right at the pads. R103 sits at pin 3. R106 and C105 bridge pins 6 and 7. R105 runs round the end of the package from pin 1 to pin 6.
- C101 (100 nF) → MK VDD pad at (+0.85, +0.77) from the mic origin; it is 1.7 mm away now, which is fine.
- C104 (100 nF) → op-amp V+ (pin 8), within 1 mm, with a GND via at its other pad.
- Add per end (new parts, your refs): 1 µF from VREF to GND at op-amp pin 5, and 2.2 to 4.7 µF from VA to GND. VREF today is a 50 kΩ node bypassed only at x = 56.5, 130 mm from U1.
- **Bottom-face keep-out:** radius 5 mm around each port on L4: no vias, no silkscreen, unbroken soldermask, so the gasket seals.
- Delete `HP1`/`HP2`. The IM73A135 footprint already has its own 0.7 mm port hole at the same spot; the duplicate is what placement DRC was complaining about.

**B2, charger.** Power flows left to right along the top edge: J1 → D1 → C20/C21 → Q2/Q3 → L1 → R25 → C27/C28. U5 sits under the FETs.

- **Rotate U5 to 270** so each side faces what it connects to. Expect, relative to U5: top row BTST (−0.75), HIDRV (−0.25), PH (+0.25), LODRV (+0.75) at y = +1.66; left side VCC, MPPSET, STAT1, TS; right side REGN, GND, SRP, SRN; bottom STAT2, VREF, TERM_EN, VFB.
- Q2 (high side) directly above U5, rot 270: gate and source face down onto HIDRV and PH, drain faces up to VPV. Expect G at (−46.95, 6.5), S at (−45.05, 6.5), D at (−46, 8.5).
- Q3 (low side) to the right, rot 0: drain at (−43.8, 6.5) is 0.4 mm from Q2 source, gate at (−41.8, 5.55), source at (−41.8, 7.45).
- **Hot loop:** C20 with its VPV pad next to Q2 drain and its GND pad next to Q3 source; C21 stacked above it. Two GND vias at Q3 source, two at each cap GND pad. Loop is about 4 x 3.5 mm.
- Switch node: the Q2-source to Q3-drain strap, then one 0.6 mm trace under the Q3 body between its gate and source pads to L1 pin 1. Total exposed switch-node copper about 6 mm. No pour on it, nothing routed under it on L3.
- C22 (1 µF) → VCC, with R20 beside it. R21/R22 → MPPSET. All on the left of U5.
- C24 (1 µF) → REGN, C26 (100 nF) across SRP/SRN, both tight on the right side of U5.
- C23 (1 µF) → VREF, then R23/R24 (TS) and R26/R27 (VFB), all below U5.
- C25 and D2 to the left of Q2, within 3 mm of BTST. REGN reaches D2 by a short hop on L4.
- R25 Kelvin: SRP and SRN leave from the inner edges of the R25 pads as a pair along y ≈ 2.5 back to U5. R26 (top of the VFB divider) takes BAT_LTO from C27/C28, not from R25.
- U5 exposed pad: four vias to L2.
- Thermal: nothing here exceeds about 0.15 W (D1). No special copper needed.

**B3, battery.** Q4/Q5 and J2/J3 are each rotated 180 so the FET drain faces connector pin 1 and the source faces the charger. Today PRI_RAW has to pass the connector's GND pin and the FET's own gate and source pads to reach a drain on the far side; that is one of the trace errors.

- Expect Q4: D (−18.85, 10.5), G (−21.15, 11.45), S (−21.15, 9.55); J2 pin 1 at (−15.5, 10.5). Q5/J3 mirror at y = −10.5.
- R28 at Q4 gate, R29 at Q5 gate.
- JP1 rot 270 so the LTO pin is at the top (+y), next to Q4. Swap the silkscreen legends for J2/J3 to match.

**B4, battery sense.** Moved from x ≈ 44 to beside JP1, so VSYS no longer crosses the MCU area. R34/R35 stay with Q6. C33 goes at M1 pin 26 (PB2). Only VBAT_ADC and VBAT_EN travel to the module.

**B5, buck-boost.** Same internal arrangement as now, shifted 3 mm left.

- C30 (10 µF) → VIN (pin 10), C31/C32 (22 µF) → VOUT (pin 6), each within 1 mm, as now.
- **L2 is wired crossed.** With rot 90, L2 pin 1 is at +y but connects to U6 pin 7 (L2, at −y), and pin 2 at −y connects to U6 pin 9 (L1, at +y). Set L2 rot 270, or swap the two nets.
- R30/R31 (FB) and R36 (MODE) on the left of U6, away from L2. FB trace on L1, under 4 mm.
- GND: pin 8 and the three cap GND pads each get a via to L2 right at the pad.

**B6, MCU and RF.**

- **Decoupling goes under the VDD pin, not beside the module.** VDD is pin 24 at (17.75, −7.4); GND is pin 23 at (16.75, −7.4). An 0402 has the same 1 mm pitch.
  - C2 (100 nF) → (17.25, −9.6) rot 180, directly below pins 23/24.
  - C1 (10 µF) → (17.25, −11.0) rot 180.
  - C3 (47 µF, TX pulse) → (21.6, −10.3).
  - V3V3 arrives on L1 along y ≈ −12.5 and meets C3, C1, C2, then pin 24, in that order.
- **RF launch in one straight line above pin 12** (RF pad at (6.75, 7.4)): R1 at (6.75, 9.6) rot 270 (pin 2 toward the module), J4 at (6.75, 12.4). Total length 3.5 mm. C4 (DNP) pad-to-pad with R1's module-side pad, GND end toward pin 11. Four GND vias beside the J4 ground pads. Keep-out: no other net within 2 mm of this line on L1, nothing under it on L3.
- R10/C10 and R11/C11: capacitor at the pin (PB3 pin 32 at (19.65, 3.5), PB4 pin 31 at (19.65, 2.5)), resistor outboard. Today the resistor is nearer the pin than the capacitor.
- R2 (BOOT0 pull-down) directly below pin 21 at (14.75, −7.4).
- The strip between the module and the headers (x 21 to 27) now holds only the ADC RCs. Three of the six current errors are in that strip.

**B8 and B9.** Unchanged positions.

**Quiet versus noisy.** The bottom half of the board under the charger (x −62..−24, y < −2) stays empty. The L3 corridor along y = −13 carries MIC1_AMP, VA and VREF from the left mic to the MCU; nothing switching is within 15 mm of it in plan view and L2 is solid above it.

## N5. Fixes for the build errors

The 15:27 build has 5 trace-overlaps-via errors, 1 via-clearance error and 3 width warnings (down from the 44 you saw earlier). `maxLength` no longer appears in the tsx; keep it out. Where a short trace matters, get it by placement and `pcbStraightLine`.

| Error | Cause | Fix |
|---|---|---|
| `Q1.G → MIC_EN_N` overlaps via at (25.8, −4.3) | Passing through C1/C2/C3 in the strip right of M1 | Move C1/C2/C3 under pins 23/24; move J5/J6 to x = 34 |
| `J5.SWDIO → M1.PA13` overlaps via at (22.7, −5.1) | Same strip | Same |
| Via too close to `VBAT_ADC` at (26.5, −0.75) | Same strip, beside C11 | Same, plus C33 at pin 26 |
| `J3.pin1 → PRI_RAW` overlaps via at (−13, 8.3) | Drain of Q5 on the far side of J3's GND pin | Rotate Q4, Q5, J2, J3 by 180 |
| `U5.STAT1` overlaps via at (−34, −1.9) | STAT pins buried between C24, D2 and the power stage | U5 rot 270 puts STAT1/STAT2 on the left and bottom, clear of the power stage |
| `R103 → VREF` overlaps via at (−1.3, 10.6) | VREF's 130 mm run goes along the top edge past the u.FL | VREF, VA, MIC1_AMP in the L3 corridor on the bottom edge |
| RF `M1.RF → R1` routed 0.2 mm instead of 0.5 | R1 is off to the side; trace leaves the pad diagonally past pin 11 | R1 in line above the pad |
| RF `R1 → J4.SIG` 0.325 mm, **through L3 and L2 with three vias** | J4 at (1, 10.2) is 6 mm from the RF pin and the second segment has no `pcbStraightLine` | J4 in line; `pcbStraightLine` on both segments |
| `U6.AGND → U6.GND` 0.15 mm instead of 0.25 | AGND pad is 0.3 mm tall | Ask for 0.2 mm |

Mounting holes: H1 to H4 at (±86, ±11) are clear of every part outline now. Leave them.

## N6. Starting coordinates

| Ref | pcbX | pcbY | rot | Note |
|---|---|---|---|---|
| MK1 / MK2 | −85 / 85 | 0 | 0 | unchanged |
| U1 | −75.5 | 0 | 270 | `ux = side * 75.5` |
| U2 | 75.5 | 0 | 90 | |
| J1 | −59 | 9.5 | 0 | pin 1 (+) at (−58, 9.5) |
| D1 | −53 | 9.5 | 0 | anode left |
| U5 | −46 | 3 | 270 | expect VCC at (−47.66, 3.75), SRP at (−44.34, 2.75) |
| Q2 | −46 | 7.5 | 270 | |
| Q3 | −42.8 | 6.5 | 0 | |
| C20 | −43.6 | 9.9 | 0 | VPV pad left |
| C21 | −43.6 | 11.7 | 0 | |
| D2 | −50 | 6.9 | 0 | |
| L1 | −37.5 | 6.5 | 0 | pin 1 (SW) left |
| R25 | −31.6 | 6.5 | 0 | pin 1 (SRP) left |
| C27 / C28 | −27.6 / −25.8 | 5.6 | 270 | BAT_LTO pad up |
| Q4 | −20 | 10.5 | 180 | |
| J2 | −14.5 | 10.5 | 180 | LTO pack, now on the top edge |
| Q5 | −20 | −10.5 | 180 | |
| J3 | −14.5 | −10.5 | 180 | primary pack, now on the bottom edge |
| JP1 | −19.5 | 0 | 270 | LTO pin up |
| Q6 | −15 | 6 | 0 | |
| Q7 | −11 | 6 | 0 | |
| U6 | −7 | 0 | 0 | |
| L2 | −4.2 | 0 | 270 | fixes the crossed nets, see N4 |
| C30 | −6.0 | 2.45 | 90 | |
| C31 / C32 | −6.0 / −4.3 | −2.45 | 270 | on V3V3_BB (U6 output, 3.59 V) since 2026-11-23 |
| R30 / R31 / R36 | −11 / −11 / −10.5 | −1.5 / −3 / 1.8 | 0 | R30 562k (was 510k) |
| U9 | 0.6 | 1.5 | 180 | TPS7A2033 V3V3_BB → V3V3 LDO (added 2026-11-23); IN/EN west toward U6, OUT east toward M1. y = −1.5 autorouted with 10 clearance violations under the M1 top pad row, and y = −4 crashed the autorouter; y = +1.5 routed clean |
| C34 | −1.95 | 1.5 | 270 | U9 input 1 µF |
| C35 | 1.7 | 4.2 | 90 | U9 output 1 µF at the OUT pin (own GND via); C1/C2/C3 at M1 are the bulk |
| M1 | 12 | 0 | 0 | unchanged |
| R1 | 6.75 | 9.6 | 270 | pin 2 down, toward M1 |
| J4 | 6.75 | 12.4 | 0 | SIG pad down, toward R1 |
| C2 | 17.25 | −9.6 | 180 | |
| C1 | 17.25 | −11.0 | 180 | |
| C3 | 21.6 | −10.3 | 0 | |
| R2 | 14.75 | −9.7 | 90 | |
| C10 / R10 | 22.2 / 24.4 | 3.5 | 90 / 0 | |
| C11 / R11 | 22.2 / 24.4 | 1.4 / 1.3 | 90 / 0 | |
| C33 | 22.2 | −2.5 | 90 | |
| J5 | 34 | −10 | 0 | SWD |
| J6 | 34 | 10 | 0 | UART |
| Q1 | 44 | 3 | 0 | unchanged, with R12 to R15, C12, C13 |
| U3 | 60 | −6 | 0 | unchanged, with C14, R16, R17 |
| H1..H4 | ±86 | ±11 | – | unchanged |
| H5 | −30 | −3 | – | new, 3.2 mm |
| H6 | 30 | 0 | – | new, 3.2 mm |

H5/H6: with supports only at the ends, a 172 mm span of 1.6 mm FR4 has a first bending mode I estimate at roughly 80 to 90 Hz (simply-supported beam formula, not measured). That is where propeller tones sit. Two mid-span screws cut the span to about 60 mm and push the estimate to several hundred Hz.

## N7. Routing guidance

Hand-route first:

1. **RF**: M1 pin 12 → R1 → J4, L1, 0.5 mm, straight, 3.5 mm total.
2. **Charger switch node and hot loop**: VPV from C20/C21 to Q2 drain, the Q2/Q3 strap, the 0.6 mm run under Q3 to L1. Then HIDRV, PH, LODRV, BTST at 0.25 mm, each under 3 mm. LODRV runs along y ≈ 5.45 in the 1 mm channel between the U5 pads and the Q2 source pad.
3. **Buck-boost**: U6 L1/L2 pins to the inductor, VIN to C30, VOUT to C31/C32, all pad to pad.
4. **SRP/SRN Kelvin pair** from R25 to U5.
5. **Mic differential pairs** MK → C → R → op-amp pins 2/3, on L1, each under 10 mm, the two legs the same length.
6. **Analog corridor** on L3 at y = −13: MIC1_AMP, VA, VREF, 0.3 mm with 0.3 mm gaps, from x = −66 to the MCU. MIC1_AMP rises at x ≈ 26 to R10. VA and VREF continue to x ≈ 45 and rise to block B8. Keep the GND vias of C1 and C3 north of y = −12.

Power widths:

| Net | Width |
|---|---|
| PV_RAW, VPV, CHG_SRP, BAT_LTO, LTO_RAW | 1.0 mm (1 A) |
| SW | 0.6 mm under Q3, pad width elsewhere |
| VSYS, BAT_PRI, PRI_RAW | 0.8 mm |
| V3V3_BB U6 → U9, V3V3 trunk U9 → M1 | 0.8 mm (120 mA transmit pulses) |
| V3V3 branches, VA, VREF | 0.3 mm |

Leave to the autorouter: I2C, SWD, UART, CHG_STAT1/2, MIC_EN_N, VBAT_EN, VBAT_ADC, MIC2_AMP (50 mm, right side only), all GND.

A top-layer GND pour (the node has none) would add shielding over the mic front ends. Add it only after the board routes clean; it is optional.

## N8. Part and design notes

**BQ24650 with 1S LTO: the divider works.** The feedback reference is 2.1 V, so the lowest settable battery voltage is 2.1 V. R26 = 133 k, R27 = 470 k gives 2.1 x (1 + 133/470) = 2.694 V. For 2.76 V use 147 k; for 2.80 V use 158 k over 475 k. No change needed. Things to know, from the BQ24650 datasheet as I remember it, so check them:

- Precharge applies below about 74 % of the regulation voltage, here about 2.0 V at the battery. Precharge current is a tenth of the fast rate (0.1 A with R25 = 40 mΩ) and has a 30-minute timer that ends in a fault. An LTO pack run down to 1.8 V may not climb past 2.0 V in 30 minutes at 0.1 A.
- Nothing on the board stops discharge: TPS63802 runs down to 1.3 V input. Add a firmware cut-off at about 2.1 V so the pack never enters the precharge region.
- R26 + R27 draw 4.5 µA from the battery permanently. Acceptable.

**The battery architecture differs from DESIGN.md §3.6.** The design document calls for two LTO cells in series with a harvesting charger or a Schottky and shunt clamp. The board has the two cells in parallel (2.7 V), a 600 kHz buck charger and a buck-boost. Stored energy is the same. What changes:

- The BQ24650 is not a micropower part. Its own consumption while switching is a real fraction of what a 2 W panel gives on a storm day (DESIGN.md budgets 0.36 Wh/day). Measure charge efficiency at 50 to 300 mW panel output before committing.
- It puts a 1 A switching loop 30 mm from one microphone. The floorplan handles that, but the series-cell-plus-Schottky option would have no switcher there at all.

**Analog rail noise, most important item for the microphones.** VA is V3V3 through Q1 and R13/C12 (10 Ω, 10 µF: corner 1.6 kHz). TPS63802 is in power-save mode (MODE low) at a 2 mA load, so its output ripple is a burst pattern whose repetition rate can fall inside the 30 to 1500 Hz measurement band, and a 1.6 kHz filter does nothing to it. The system detects narrow tones, so a tonal supply artefact is the worst kind. Options, in order of preference:

1. Replace Q1/R12/R13 with a low-Iq LDO (for example a 3.0 V TPS7A20, enable pin driven by the MCU; polarity inverts versus PA8 today). Same position in block B8.
2. Raise R13 to 100 Ω and C12 to 47 µF (corner 34 Hz), plus the per-end VA capacitor from the mic front-end rules in N4.

Done: option 1 (U4, now a TPS7A20285 at 2.85 V). The SPICE study (`../sim-circuit/spice/REPORT.md`, 2026-11-23) then showed the ripple reaching the audio through the ADC reference (RAK3172 VDD = V3V3), not VA. U9, a TPS7A2033 between U6 (raised to 3.59 V, net V3V3_BB) and V3V3, was added for that, at (0.6, 1.5) between L2 and M1.

**Op-amp noise.** TLV9002 is a CMOS part with 1/f noise; in the 30 to 500 Hz band it may sit above the IM73A135's own noise and set the node's noise floor. DESIGN.md §3.2 says mic self-noise matters on calm nights. Compare the two datasheets at 100 Hz before ordering. Any replacement in the same VSSOP-8 dual pinout leaves the floorplan unchanged.

**LoRa transmit and the mics.** A +22 dBm burst from a connector 80 to 90 mm from each mic and a 120 mA step on V3V3 will both show in the audio. C3 at the VDD pin and the LDO above deal with the supply step. Budget for firmware to blank or flag the FFT frame that contains a transmission.

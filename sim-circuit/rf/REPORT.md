# skywatch RF circuit and trace-EM study

This is a simulation-only study; no board files were edited. Everything was run in the
`skywatch-sim` container.

- Headline numbers: `results.json`.
- Narrative, including dead ends: `story.json`.
- Assumptions: marked **[assumed]**, and also listed in `out_*/…_results.json → assumptions`.
- No vendor `.s2p` files were available: Qorvo returned HTTP 429. The QPL9547 is modelled
  from its datasheet tables, the TA1090EC from its digitised plots.

## Proposals

| # | Board | Exact change | Gain | Cost / size | Verdict |
|---|---|---|---|---|---|
| P1 | hub | **LNA first in both stages:** J1 → C1 → U1 → C2 → FL1 → C3 → U2 → C4 → FL2 → RA1 → R30/C30 → U3, i.e. swap FL1↔U1 and FL2↔U2. U1/U2 keep their bias, choke and shutdown parts. 100 pF blocks stay on both LNA ports. | NF 2.59 → 0.51 dB. Detector noise referred to J1: −94.7 → −97.9 dBm. Link-budget range 212 → 306 km (×1.44). Rejection unchanged (≈47/59/88 dB at 850/915/1900 MHz). | No BOM change; parts move, routes re-frozen. LNA1 sees hub LoRa TX unfiltered (≈ −3 dBm [assumed 25 dB antenna isolation]), far below the +22 dBm damage rating. | Accept |
| P2 | node | L3: LQG15HS6N8J02D (C77110) → Murata LQW15AN7N5, 7.5 nH wire-wound 0402. LCSC number to be confirmed. | NF at L1 1.14 → 0.97 dB. C/N0 +0.30 dB at L1, +0.40 dB at B1. J7 return loss 13 → ~15 dB. | ≈ +$0.03–0.05; same footprint | Accept |
| P3 | node | GNSS pigtail 100 mm → ≤ 50 mm | +0.25 dB C/N0 | 0 | Accept |
| P4 | both | Firmware: no LoRa TX during a GNSS fix or during ADS-B listening | Avoids AT2659S compression (≈ −9 dBm at 0.2 m vs an input P1dB of −15 dBm) and a −22 dBm blocker at the AD8313 | 0 | Accept |
| P5 | hub | GCPW 0.36/0.20 → 0.30/0.20 (or order JLC 50 Ω impedance control) | Z0 46.2 → 50.6 Ω. Effect < 0.01 dB, because the segments are short. | 0 | Optional; only when re-routing anyway |
| P6 | hub | L2 cut-out under the SMA pad | Launch S11 −12.9 → −32 dB, but NF 2.59 → 2.68 dB | 0 | Reject |
| P7 | node | Line widths 0.38/0.50 → 0.36/0.34 mm | < 0.01 dB | 0 | Reject |
| — | node | LoRa R1/C4 values | As built, return loss over 902–928 MHz is 17.5 dB with openEMS copper. Any C4 makes it worse: 0.5/1/1.5 pF gives 17.7/13.9/11.4 dB. | — | No change |
| — | hub | Drop a SAW, or drop LNA2 | Range ×0.22 without SAW2; ×0.41 without LNA2 | −$0.5–1 | Reject |
| — | node | Patch at BDS B1 | 3.1 dB patch mismatch at 1561 MHz [assumed Q]; set by the antenna, not the circuit | — | Use a dual-band patch if BDS matters |

## 1. GNSS front end

**Method:** `rfnoise.py` cascades ABCD and noise-correlation matrices. It passes these
self-tests:
- a 3 dB pad gives NF 2.999 dB;
- a lossy line from a mismatched source gives NF = 1/G_A;
- the cascade matches Friis to 1e-8.

**Chain:**
- patch, Q 111 [assumed]
- 100 mm of 1.13 mm coax
- U.FL
- 48.3 Ω microstrip
- C40 470 pF, inductive at L1
- L3
- AT2659S, input 48.2 − j106.5 Ω, fitted to the datasheet return-loss points
- ATGM336H, NF 3 dB [assumed]

The AT2659S has no published noise parameters, so its noise is bracketed by three assumed
scenarios. They agree on the proposal to ±0.02 dB.

| Scenario B | NF L1 (dB) | NF B1 (dB) | Gain L1 (dB) | ΔC/N0 L1 / B1 (dB) |
|---|---|---|---|---|
| Before: 6.8 nH LQG | 1.14 | 2.38 | 19.6 | — |
| 7.5 nH LQG | 1.19 | 2.33 | 19.7 | −0.08 / +0.08 |
| 7.5 nH LQW | 0.97 | 2.11 | 19.8 | +0.30 / +0.40 |

**Findings:**
- **Inductor Q, not the match value, moves the noise figure.** The E24 search over 4.7–10 nH
  showed the inductance value is NF-neutral.
- **Stability:** K ≥ 1.41 with the series-L network. The bare chip reaches K = 0.97, so
  keep the network.
- **Pigtail length** 50 / 100 / 200 / 300 mm gives NF 1.00 / 1.14 / 1.42 / 1.69 dB.

## 2. LoRa output

See the R1/C4 row above. The installed antenna dominates: VSWR 2 alone costs 0.5 dB. Tune
the pi pads only against the real antenna, measured.

## 3. Trace EM (geometry from circuit.json)

**Hub line:** 0.36 mm GCPW with 0.20 mm clearance over solid L2.
- **No stitching vias exist beside it.** The 3.2 mm `rfKeep` keep-outs blocked them, so the
  README's "two rows at 2 mm pitch" was never built.
- Only 19 GND vias lie within ±2 mm of the line over 50 mm.

**Node lines:** plain microstrip; the node has no L1 pour.

2-D solver (with copper and mask; zero-thickness value in brackets):

| Line | Z0 (Ω) | εeff |
|---|---|---|
| Hub GCPW 0.36/0.20 | 46.2 (50.3) | 3.15 |
| Node GNSS 0.38 mm | 48.3 (51.1) | 3.34 |
| Node LoRa 0.50 mm | 41.3 (43.4) | 3.42 |

openEMS straight lines (zero-thickness copper):

| Case | Z0 (Ω) | Notes |
|---|---|---|
| GCPW | 49.3 | Converged with a 0.01 mm mesh |
| GCPW + stitching rows | 48.75 | Via fences don't matter at these frequencies |
| Microstrip 0.38 mm | 50.2 | — |

**Real copper:**
- Hub SMA pad → FL1: 38 − j17 Ω, S11 −12.9 dB, S21 −0.30 dB at 1.09 GHz. This is the
  biggest reflection in the chain.
- Node LoRa copper: S11 −19 dB, S21 −0.10 dB.

**Dead ends:**
- MUR boundaries made the run diverge; PML walls fixed it.
- Port 1 returned into the voided L2 in the void variant; it now returns to L4.

## 4. LoRa → GNSS isolation

- Coupling between the board traces is about −98 dB, so it is negligible.
- Through the antennas, at patch gain −15 dBi at 915 MHz [assumed], 915 MHz power at the
  AT2659S input is:

  | Antenna spacing | 0.1 m | 0.2 m | 0.3 m | 0.5 m | 1 m |
  |---|---|---|---|---|---|
  | Power at AT2659S input (dBm) | −2.8 | −8.8 | −12.3 | −16.7 | −22.8 |

- The LNA compresses below about 0.4 m spacing.
- Damage risk below about 0.15 m. That is the study's own reading of the datasheet's 1.0 V
  RFIN limit, not a datasheet figure.
- Fix: firmware blanking (P4).

## 5. Hub cascade

Noise integrated over 0.1–2.5 GHz, because the log detector sees all of it. AD8313 floor
−70 dBm [assumed].

| Topology | NF (dB) | Gain (dB) | Rejection 850/915/1900 (dB) | Effective input noise (dBm) | Range (km) |
|---|---|---|---|---|---|
| As built: SAW-LNA-SAW-LNA | 2.59 | 39.7 | 47/59/88 | −94.7 | 212 |
| SAW-LNA-LNA-SAW | 2.58 | 39.7 | 47/60/89 | −95.4 | 230 |
| **LNA-SAW-LNA-SAW (P1)** | **0.51** | 40.2 | 49/58/88 | **−97.9** | **306** |
| SAW-LNA-SAW (no LNA2) | 2.59 | 17.6 | 51/59/84 | −86.9 | 86 |
| SAW-LNA-LNA (no SAW2) | 2.58 | 41.1 | 22/29/49 | −81.4 | 46 |
| LNA-LNA-SAW | 0.49 | 41.0 | 24/28/49 | −96.7 | 267, but LoRa reaches +10 dBm at the detector |

Range assumes a 125 W transponder, +3 dBi antenna, 1 dB feed loss and 8 dB SNR in 30 MHz
[assumed]. The radio horizon from a 10 m mast is 143/239/425 km at 1/3/10 km altitude,
so the relative change (×1.44) is the robust number.

**Other hub results:**
- A −85 dBm signal at J1 gives −45 dBm at the AD8313.
- The QPL9547 is unconditionally stable (K ≥ 1.29, μ ≥ 1.49).
- A −30 dBm 850 MHz cell carrier gives about −37 dBm at the detector, whatever the stage
  order. A hub near a cell site needs an extra filter.

## Files

- Geometry: `extract_geom.py`, `geom_*.json` → `out_geom/`
- Noise cascade: `rfnoise.py` (+ `test_rfnoise.py`)
- 2-D line solver: `xsec*.py`
- GNSS front end: `gnss.py` → `out_gnss/`
- LoRa output: `lora.py` → `out_lora/`
- Hub cascade: `hub.py` → `out_hub/`
- openEMS: `em_*.py` and `em_queue.sh` → `out_em/` (raw runs in `em_sims/`)
- Results: `summarize.py` → `results.json`, `story.json`

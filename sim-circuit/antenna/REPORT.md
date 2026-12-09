# Skywatch solar node: antenna EM study (openEMS)

This study simulated the 915 MHz LoRa whip and the GNSS L1 patch inside the node case,
on 2026-11-23. It only simulates and proposes; it changed no board, sim or CAD files.

- Narrative, including dead ends: `story.json` (14 steps).
- Numbers to use: the `*_canonical` keys in `results.json`.
- Plots: `plots/`. The data behind them: `data/`.

## Summary

**LoRa: the 2 dBi assumption holds on average, but not behind the pole.**
- The ½-wave sleeve whip on top (x = +70) averages **2.3 dBi** at the horizon on the
  λ/45 mesh, the best estimate (1.4 dBi on λ/30).
- The 48 mm steel pole stands 0.3 λ behind the whip and reflects. Toward the north (the
  pole side) gain drops to **−2.7 dBi**, about 4.7 dB below the simulator's old 2 dBi.
  That is more than the 2–4 dB link margin.
- **Added when the pattern was put into the web sim:** the same pole adds gain on the
  opposite side. For the simulator's example site the hub lies to the southwest of the
  grid, so the pole is worth +1.4 dB there (3.4 vs 2.0 dBi).
- **Install rule:** if the hub is north of the node, mount the node at the pole top. If
  the hub is south of the node, the pole above the case helps.

**GNSS: the patch's ground plate is the problem, not the lid.**
- On the 25 mm plate in the CAD, a patch tuned on the vendor's 70 mm ground resonates
  **26 MHz low** in the case (1550 vs 1576 MHz).
- It also loses circular polarization (AR ≥ 9 dB), and zenith RHCP falls from +4.5 to
  **−4.9 dBic**.
- The 3 mm lid adds only −6 MHz.

**Isolation:** whip-to-patch coupling is 35 dB, so +22 dBm TX puts about −13 dBm on the
AT2659S LNA. That compresses it but doesn't damage it. With proposals 1 and 2 it is
45.7 dB, about −24 dBm.

## Proposals

Gains are realized horizon gain, averaged over 902/915/928 MHz. Mean = averaged over
azimuth; worst = minimum over azimuth.

| # | Change | Gain (dB) | Cost | Verdict |
|---|---|---|---|---|
| 1 | Install rule: node at the pole top when the hub is north (pole top ≤ case top) | Worst direction +3.2 (λ/45) to +3.7 (λ/30); mean within error. Toward a southern hub it costs ~0.9 dB, hence the direction rule. | $0 | Accept, by hub direction |
| 1b | If the pole must continue above and the hub is north: bracket standoff +100 mm | Worst +2.2; mean +0.2 | ~$2–5; +100 mm behind the case | Fallback |
| 2 | GNSS: 50 × 50 mm metal plate under the patch + a patch tuned for it (L1 on a 50 mm ground under a 3 mm PC lid, i.e. centre ~1602–1608 MHz on the vendor's 70 mm ground) | Zenith RHCP **+6.8** (−4.9 → +1.9 dBic); mean RHCP above 10° elevation +6.2; AR 9.8 → 5.9 dB | Plate ~$0.30; tuned patch about the same price [verify part numbers] | Accept |
| 2a | Plate only, standard patch | Zenith +10.0 in the lid model (−10.3 → −0.3 dBic) | ~$0.30 | If the tuned patch is unavailable |
| 3 | Firmware: no LoRa TX during a GNSS fix | Avoids the −13 dBm blocker | $0 | Accept |
| — | SMA moved to the east corner (x = +95) | Worst +0.7; only +0.25 with proposal 1 | $0 | Not needed |
| — | ¼-wave whip | Mean −1.4, worst −2.3; S11 −4.8 dB in band (detunes to 873 MHz) | −$2 | Reject |
| — | Side mount | Within the error; worse match | $0 | Reject |
| — | End-fed ½-wave + L-match | +1.1 on λ/30 but −4.0 on λ/45 | same | Reject: not robust |
| — | 2 mm air gap under the lid | Recovers only 3 of the 26 MHz | $0 | Reject alone |

## Method

**Tools:** openEMS 0.0.35 FDTD in the `skywatch-sim` container.
- `antsim.py`: the model.
- `cases.py`: every case.
- `postproc.py`, `conv_plot.py`: plots and data.
- `batch.sh`: sequential runner.

**Geometry**, from `cad/src/node_case.py`:
- housing εr 2.9 [assumed]
- panel as a PEC sheet
- PCB ground
- 18650 cans
- pigtail shields
- 48 mm pole running into the PML

**Whip:** a ½-wave sleeve dipole [assumed construction], tuned free-standing to a −14 dB
band and 1.95 dBi.

**Patch:** 25 × 25 × 4 mm ceramic, εr 20 [assumed], truncated corner. Reference on a
70 mm ground: 1576 MHz, AR 1.1 dB, +4.45 dBic.

**Validation:**
- A reference dipole gives D = 2.16 dBi.
- Prad/Pacc is 0.97–1.00.
- Stopping at −30 dB was checked against a run to −40 dB.
- Going from λ/30 to λ/45, relative effects hold within 0.3–0.7 dB, while absolute mean
  gain moves +0.6 to 0.9 dB.
- The end-fed whip did not converge.
- The patch frequency carries ±5 MHz.

## Key tables

| LoRa case (λ/30 unless "fine") | Mean (dBi) | Worst (dBi) @ az | S21 to GNSS (dB) |
|---|---|---|---|
| Current | 1.36 | −2.74 @ 85° | −35.1 |
| No pole | 1.50 | 0.27 @ 120° | −46.5 |
| ¼-wave | −0.04 | −5.03 @ 95° | −25.1 |
| Pole flush | 1.51 | 0.65 @ 305° | −43.8 |
| Proposed (flush + 50 mm plate) | 1.72 | 0.94 @ 110° | −45.7 |
| Current, fine | 2.29 | −2.68 @ 100° | −42.1 |
| Proposed, fine | 2.00 | 0.55 @ 105° | −45.6 |

Azimuth: 0° = east, 90° = north (pole), 270° = south (panel).

| GNSS step | Resonance (MHz) | AR min (dB) | Zenith RHCP at L1 (dBic) |
|---|---|---|---|
| Vendor reference, 70 mm ground | 1576 | 1.1 | +4.45 |
| CAD 25 mm ground | 1546 | 10.5 | −4.76 |
| + 3 mm lid | 1540 | 11.9 | −10.32 |
| Full case as CAD | 1550 | 8.9 | −4.88 |
| 50 mm plate + lid, standard patch | 1553 | 4.0 | −0.32 |
| **Proposed, full case** | **1577** | 5.3 | **+1.93** |

## Assumptions and limits

- **Materials and components:** plastic and ceramic εr; whip construction; all metal PEC;
  0.5–1 dB of real whip/coax loss not included.
- **Environment:** free space, with ground reflection left to the link model; bracket not
  modelled.
- **Patch:** generic, not a specific part.
- **Run truncation:** the patch runs were stopped at −30 dB energy.

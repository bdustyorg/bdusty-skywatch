# skywatch node: circuit simulations and proposals

Simulated 2026-11-23 against `boards/node/index.circuit.tsx` and `node_bom.csv` as of
2026-11-22. No board files were edited.

- Headline numbers: `results.json`.
- Narrative, including dead ends: `story.json`.
- Every plot has its data next to it as JSON.
- **[ds]** means read from a datasheet in `../models/`. **[assumed]** means an estimate; all
  are listed in section 7.

## Main findings

1. **Supply ripple reaches the audio through the ADC reference, not the analog rail.**
   - The RAK3172's ADC reference is its VDD (V3V3). The UFQFPN48 package has no VREF+
     pin; this comes from the RAK forum, not the datasheet.
   - The mic signal sits on a 1.5 V bias, so V3V3 ripple shows up at 0.45× as input
     signal. The path through the analog LDO (U4) is 82 dB smaller, so U4 works as
     intended.
   - TPS63802 power-save bursts come at about 1.7 kHz per mA of load.
   - At 2 mA load: the worst spur is 6.4 dB SPL equivalent, and the ripple in 30–1900 Hz
     totals 24.8 dB SPL, about the same as the mic's own noise there (23.5 dB SPL).
   - At 1 mA: the bursts come at 1.7 kHz, inside the audio band, and the spur is
     25.6 dB SPL, about 40 dB above the noise in that 1 Hz bin.
2. **The IM73A135 mic is out of spec on this board.**
   - VA = 3.0 V ±1.5 % can reach 3.045 V, above the mic's 3.0 V absolute maximum.
   - Each mic output is loaded with 2.2 kΩ; the datasheet minimum is 25 kΩ.
3. **GNSS rail.**
   - Ripple is 13.7 mVpp (22.4 mVpp during LoRa TX), within the module's 50 mVpp limit.
   - Turn-on inrush is 0.8–1.04 A, not the 0.1 A the README estimates. C46 sits
     gate–source, so it only delays the turn-on and does not slow the edge.
4. **Energy.**
   - The BQ24650 draws 25 mA (about 140 mW) from the panel while charging. On a storm day
     that eats the whole panel output, so storm days harvest 0 Wh.
   - Autonomy at −20 °C and 8 mW: about 11 days on 1 cell, 22 days on 2. **Keep two cells.**
5. **Mic chain is otherwise good.**
   - Noise per 1 Hz bin is −0.6 / −5.4 / −10.7 dB SPL at 100 / 200 / 500 Hz. The mic
     dominates the 30–500 Hz band by 5–13 dB.
   - Clipping is at 93.0 dB SPL.
6. **Phase match between the two mics.**
   - Board parts alone: 0.64° σ at 200 Hz.
   - Including the spread in the mics' own roll-off: 1.81°.
   - The mics dominate the mismatch, and it is static, so calibrate it once per node in
     firmware.
7. **Firmware must oversample the ADC.** Plain 4 kS/s puts ADC noise above the mic noise
   from about 150 Hz up, and aliases the ripple into the band.

## 1. Proposals

| # | Exact edits | Gain | Cost | Verdict |
|---|---|---|---|---|
| P1 | Add U9 TPS7A2033PDBVR (C2862740) between U6 output (new net V3V3_BB, keeps C31/C32) and V3V3 (M1, C1–C3, Q8, R40, C46, R43, U3, R16/R17, J5/J6). Add a 1 µF input cap (C52923). R30 510k → 562k, so V3V3_BB = 3.59 V. | Worst ripple spur 6.4 → −62 dB SPL at 2 mA (−40 at 1 mA, −37 at 0.4 mA). GNSS ripple 13.7 → 0.02 mVpp. Required for the drone band. | ~$0.12, ~6 mm², V3V3 reroute, +0.7 mW. Autonomy 22.0 → 20.3 days. | Accept. Bench ADC capture with the mic input shorted first. |
| P1 alt | +100 µF 1206 on V3V3 | −6.5 dB | ~$0.10 | Partial fallback |
| P1 alt | VREF to free ADC pin PA10, subtracted per sample | −21 dB if interleaved within 2 µs; −2.5 dB with block oversampling | $0 | Weak |
| P2 | C46 47 nF → 470 nF (C2887019) | Inrush 0.92 → 0.23 A. V3V3 dip 70 → 15 mV. GPS rail ready in 1.8 ms. | $0 | Accept |
| P3 | U4 TPS7A2030 → TPS7A20285PDBVR, 2.85 V (C2866495) | VA max 2.89 V, under the mic's 3.0 V absolute maximum | Clipping −0.45 dB; $0 | Accept |
| P4 | R101/R102/R201/R202 2.2k → 27k; R103/R104/R203/R204 22k → 270k; C102/C103/C202/C203 10 µF → 1 µF (C52923) | Meets the mic's ≥25 kΩ load. Gain +0.44 dB. Phase σ at 100 Hz 0.68° → 0.38°. Removes the microphonic 10 µF X5R parts. | Noise +0.07 / +0.21 / +0.66 dB at 100 / 200 / 500 Hz; saves ~$0.07 | Accept. With P6, use 10k / 100k / 2.2 µF instead. |
| P5 | C105/C205 820 pF X7R → C0G (C85943) | Board phase σ at 200 Hz 0.64° → 0.48° | +$0.015 | Only together with mic phase calibration |
| P6 | Drone band: C105/C205 → 150 pF C0G; C10/C11 47 nF → 15 nF; firmware CIC+FIR decimation to 16 kS/s | −3 dB point moves from 1.88 kHz to 6.7 kHz. 1 Hz-bin noise and clipping unchanged. | 19.7 → 23.1 dBA (wider band). MCU +1.5–4 mW [assumed]. | Accept, but only together with P1 |
| R1 | Force PWM (MODE high) | Ripple gone | +25 mW; autonomy 22 → 5.4 days | Reject |
| R2 | Lower-noise op-amp | Circuit noise is already 5–13 dB below the mic | Several × the supply current | Reject |
| E1 | Keep 2 LTO cells | — | — | Do not cut to 1 cell |

**P1 notes:**
- U9's output capacitors stay as the existing C1/C3, about 40 µF effective. The TPS7A20
  allows 0.47–200 µF [ds].
- Dropout is ≤145 mV at 300 mA [ds], so about 75 mV at the 120 mA TX peak, leaving
  300 mV of headroom.

**LCSC numbers still needed:**
- 562k, 27k and 270k 0402 1 % resistors.
- 150 pF C0G 0402.
- 15 nF 0402 (C501821 found, not verified).
- 100 µF 1206 (for the P1 fallback).

**Firmware:**
- F1: oversampling is mandatory.
- F2: blank or flag audio frames around GNSS power-up, LoRa TX and MCU-activity steps.
- F3: calibrate the MIC1/MIC2 phase once per node.

## 2. Mic chain

ngspice 39 runs TI's TLV9002 PSpice model (Rev C, SBOMAL2) with `ngbehavior=psa`. The
model's noiseless T_ABS resistors are set to `noisy=0`; without that, the model showed
80 nV/√Hz instead of the datasheet's 27–30.

| Quantity | Value |
|---|---|
| Gain at 1 kHz | 1.014 V/Pa (38.1 dB from mic output to ADC) |
| Passband (−3 dB) | 17.8 Hz – 1.88 kHz |
| Noise per 1 Hz bin, mic / circuit / total (dB SPL) | 100 Hz: −0.85 / −13.7 / −0.63<br>200 Hz: −5.85 / −15.5 / −5.40<br>500 Hz: −11.85 / −16.9 / −10.67 |
| A-weighted, in band | 19.7 dBA (mic alone 17.4) |
| ADC noise | 64× oversampled: −22 dB SPL/Hz. Plain 4 kS/s: −4 dB SPL/Hz |
| Clipping | 92.96 dB SPL |
| Group delay at 200 Hz | 235 µs |

Monte Carlo, 20 000 pairs, phase σ MIC1 − MIC2:

| | 100 Hz | 200 Hz | 500 Hz |
|---|---|---|---|
| Board parts only | 0.68° | 0.64° | 1.33° |
| Plus mic roll-off spread | 3.36° | 1.81° | 1.48° |
| P5 | 0.66° | 0.48° | 0.90° |
| P4 | 0.38° | 0.57° | 1.32° |

## 3. Supply ripple

**Burst model:** 0.6 µC per burst [ds]. The ADC samples at 256 kS/s and averages 64
samples to 4 kS/s.

Load sweep, as built, in dB SPL (worst spur / worst spur in 30–500 Hz / ripple total in
30–1900 Hz):

| V3V3 load | Worst spur | 30–500 Hz | Total |
|---|---|---|---|
| 0.4 mA | 27.6 | 2.2 | 37.0 |
| 1 mA | 25.6 | −4.6 | 36.3 |
| 2 mA | 6.4 | −7.7 | 24.8 |
| 3 mA | 6.1 | −9.2 | 23.6 |
| 6 mA | 3.1 | −9.3 | 19.3 |

Variants at 2 mA, in dB SPL (worst spur / total):

| Variant | Worst spur | Total |
|---|---|---|
| Plain 4 kS/s, no oversampling | 21.5 | 38.9 |
| +100 µF on V3V3 | −0.1 | 18.3 |
| VREF subtraction, interleaved | −14.5 | 8.7 |
| VREF subtraction, block | 3.9 | 22.6 |
| P1 | −62.2 | −42.6 |
| Forced PWM | −46 | — |

A series RC or ferrite to the RAK's VDD was rejected: it needs ≥7 Ω, which drops more
than 0.8 V at the 120 mA TX peak.

## 4. GNSS supply and energy

| C46 | Inrush | V3V3 dip | GPS rail ready |
|---|---|---|---|
| 47 nF gate–source (as built) | 0.92 A (0.80–1.04) | 70 mV | 0.2 ms |
| 470 nF (P2) | 0.23 A | 15 mV | 1.8 ms |
| 10 nF gate–drain (needs a reroute) | 0.15 A | 14 mV | — |

**Energy model:** 40.0°N, 1.9 km altitude (an example mountain-valley site; set `LAT_DEG` in `energy.py` for yours). Laue clear-sky model with Liu-Jordan diffuse
light, a vertical south-facing panel, snow albedo 0.8 and a 10° horizon [assumed].

Energy into the battery per day:
- clear: 9.5 Wh
- poor (1.0 PSH): 0.65 Wh
- storm (0.3 PSH): 0 Wh, because of the charger's 25 mA overhead

| Autonomy, days, 8 mW base | 1 cell | 2 cells |
|---|---|---|
| 4 fixes/day | 11.0 | 22.0 |
| Hourly fixes | 9.1 | 18.1 |
| + P1 | 10.1 | 20.3 |
| Forced PWM | 2.7 | 5.4 |

DESIGN.md's 60 % cold derating gives about 0.75× these. A 14-day storm spell empties
1 cell and leaves 2 cells at 7–26 % (hourly fixes / 4 fixes a day).

## 5. Drone band

See P6. It needs P1 and proper CIC+FIR decimation in firmware.

**Bench check before ordering:** capture 1 s at 256 kS/s with the mic input shorted to
VREF, once in power-save mode and once with MODE forced high, and compare the spectra.

## 6. Rerun

```
sim-circuit/run.sh sh -c "cd sim-circuit/spice && python3 micchain.py && python3 montecarlo.py && python3 mc_p4.py && python3 ripple_ac.py && python3 ripple.py && python3 gnss.py && python3 energy.py && python3 plots_mic.py && python3 make_results.py"
```

## 7. Assumptions

- **Capacitors:** DC-bias derating, ESR/ESL, trace inductance.
- **TPS63802:** burst jitter (±5 %), the 0.1 % load-regulation step, the large-signal model.
- **TPS7A20 PSRR:** the lower of the 20 mA and 10 µA datasheet curves.
- **ADC:** reference = VDD (forum source); ENOB 10.5; 5 pF sample capacitor; skew 2 µs or
  33 µs.
- **Loads:** GNSS start-up load 110 Ω; MCU activity modelled as 8 mA at 15 % duty in
  2 Hz frames.
- **Microphone:** roll-off corner spread uniform over 12–27 Hz.
- **Charger and panel:** buck efficiency 0.93, MPPT loss 0.92, cold-panel gain 1.10.
- **Battery:** LTO 1.3 Ah × 2.3 V × 90 % usable × 80 % at −20 °C.
- **Drone band:** processing power +1.5–4 mW.

Sources:
- RAK forum (ADC reference = VDD): https://forum.rakwireless.com/t/rak3172-rui3-get-vref/7478
- IM73A135 datasheet: https://www.farnell.com/datasheets/3629245.pdf

# Single-microphone acoustic aircraft network: smallest practical design

Status: concept design, 2026-11-22. Numbers are engineering estimates from standard outdoor-acoustics and LoRa formulas. Part parameters and regulatory details are from memory and were **not** re-checked online for this document; items to verify are marked **[verify]**.

## 0. Bottom line

- **Amplitude-only localisation is not good enough on its own.** It gives "nearest node / zone" (roughly half the node spacing, 0.5–1 km), no altitude, and nothing useful outside the network footprint.
- **True TDOA does not work for steady aircraft noise** with feature-only reporting. There are no sharp common events to time; each node's envelope peak is its own closest-point-of-approach (CPA), not a shared emission.
- **What does work is a model fit across nodes of three things each node can measure with one mic:** (1) the level-versus-time curve (CPA time and width), (2) the **Doppler frequency track of the propeller/rotor tones**, and (3) absolute timestamps good to about 20 ms. Doppler is the key addition: it is immune to gain calibration, ground effect and most wind noise, and a single node can estimate speed and CPA range from it.
- **No ADS-B at the nodes. No GNSS at the nodes either.** One ADS-B receiver (1090 + 978 MHz) at the hub covers everything the network can hear. Node timing comes from an "age" field in each LoRa packet, time-stamped by the hub on reception.
- **Node:** MCU + LoRa + one MEMS mic at about 5–10 mW average. A 2 W vertical solar panel and about 6 Wh of cold-tolerant battery carries it through a mid-latitude mountain winter (the worked example uses 40°N) with roughly two weeks of autonomy. BOM about $80–110.
- **Useful network:** 8–12 nodes at 1.5–2 km spacing around a small airport or valley section. Smallest networked test: 4 nodes.
- **First experiment costs almost nothing and builds no hardware:** record raw audio at one site for a few days, log ADS-B, and check offline whether Doppler tracks and CPA curves are extractable at 2–3 km. That decides the project.
- **Biggest risk is wind noise on the microphone**, not electronics, radio or compute.

---

## 1. What should each node measure?

### 1.1 The signal

| Source | Level (approx.) | Equivalent at 1 m | Spectral character |
|---|---|---|---|
| Piston single, cruise overflight | ~70 dBA at 300 m | ~120 dB | Strong tones: prop blade-pass 2 x 2400 rpm = 80 Hz, plus harmonics; engine firing coincides (4-cyl) or 120 Hz (6-cyl) |
| Turboprop single/twin | ~75 dBA at 300 m | ~125 dB | Very clean tones, e.g. 4 blades x 1700 rpm = 113 Hz |
| Light/medium helicopter | ~80 dBA at 150 m | ~124 dB | Main rotor blade-pass 13–28 Hz with rich harmonics, tail rotor 70–110 Hz, strongly directional forward |
| Jet on approach | ~68 dBA at 600 m, ~92 dBA at 120 m | ~124–134 dB | Broadband; fan tones are 2–4 kHz and do not survive distance |
| Jet departure | ~82 dBA at 300 m | ~132 dB | Broadband low-frequency roar |
| Jet at cruise (FL350) | ~35–45 dBA on the ground | – | Broadband rumble below ~300 Hz |

Spherical spreading (20 log r): 300 m = 49.5 dB, 1 km = 60, 2 km = 66, 3 km = 69.5, 5 km = 74, 10 km = 80 dB.

Atmospheric absorption (ISO 9613-1 order of magnitude, cool air, moderate humidity):

| Band | 63 Hz | 125 Hz | 250 Hz | 500 Hz | 1 kHz | 2 kHz | 4 kHz |
|---|---|---|---|---|---|---|---|
| dB/km | 0.1 | 0.4 | 1 | 2–3 | 4–5 | 10–15 | 30–60 |

Cold dry winter air makes the 500 Hz–2 kHz figures worse. Consequence: **beyond 2 km everything useful is below about 600 Hz.** The node therefore only needs a 2 kHz audio bandwidth (4 kHz sample rate after decimation). That is what makes a few-milliwatt node possible, and it also means speech is not recoverable from anything the node computes.

### 1.2 Amplitude-only

Model per node: `L_i = S - 20 log r_i - a*r_i + G_i + D(angle_i) + noise`. Source level S is unknown, so only level differences between nodes carry position information.

- Sensitivity: dL/dr = 8.69/r dB, so a level error of sigma_L gives a relative range error of sigma_L/8.69. **3 dB error = 35 % range error; 6 dB = factor of 2.**
- Realistic per-node level uncertainty outdoors at 1–5 km is **4–6 dB**, from:
  - ground interference: a mic at height h has a first cancellation null at f = c / (4 h sin(elevation)). For h = 1.5 m and 30° elevation that is 114 Hz, in the middle of the band. The null moves with snow depth and snow is acoustically soft, so the calibration changes seasonally;
  - source directivity: propeller +/-5 dB, helicopter 10 dB or more forward-biased, jets peak aft;
  - turbulence scintillation: 2–4 dB, independent between nodes;
  - refraction (wind and temperature gradients): several dB upwind versus downwind at low elevation angles.
- Geometry: the level difference between the node below the aircraft and a neighbour at spacing d is 10 log(1 + d^2/h^2). For h = 300 m, d = 1.5 km this is 14 dB (useful). For h = 1.5 km, d = 1.5 km it is 3 dB (lost in the noise).

**Verdict:** amplitude alone gives a zone fix of about 0.3–0.5 x spacing when the aircraft is inside the network and lower than about half the spacing. Altitude is unobservable. Outside the footprint the range is unconstrained. A hovering helicopter is located to +/-50 % of range at best. It also cannot separate two simultaneous aircraft.

### 1.3 Timing (TDOA)

Classic TDOA needs the same emitted event recognised at several nodes. Problems here:

- Nodes cannot send audio over LoRa, so there is no waveform cross-correlation. Waveform coherence across 1–2 km at these frequencies would be poor anyway, and each node sees a different Doppler shift.
- The envelope of a steady aircraft has a bandwidth of about 0.05–0.5 Hz. The peak at each node is that node's own CPA, not a common event.
- Source-side modulations that would be common to all nodes (throttle changes, blade-slap onset) exist but are rare and are comparable in size to the independent scintillation at each node.
- Rotor blade-pass periodicity is ambiguous every 40–80 ms (14–27 m), so it is useless for TDOA.

True TDOA is therefore reserved for impulsive events (gunshots, avalanche-control explosions, thunder), where it works well and helps reject them.

What timing does give is the **CPA arrival time at each node**: t_peak_i = t_cpa_i + R_i/c. The -3 dB width of the level peak is 2R/v (33 s for R = 1 km, v = 60 m/s). The peak can be timed to about 5–10 % of its width, i.e. 2–3 s, which is 120–180 m along track at 60 m/s.

Required timestamp accuracy is modest. Over a 2 km path a 5 m/s wind changes travel time by 85 ms, and a 5 °C temperature error changes it by 50 ms. **Timestamps better than about 20 ms buy nothing.** GNSS PPS at every node is unnecessary (section 3.3).

### 1.4 Doppler of tonal lines (the measurement that makes single mics viable)

For a tone f0 from a source at speed v passing at CPA range R:

- total swing = 2 f0 v/c. For 80 Hz at 60 m/s: 28 Hz (+/-17.5 %);
- maximum slope at CPA = f0 v^2 / (c R). For R = 1 km: 0.84 Hz/s.

A 1 s FFT (1 Hz bins) with peak interpolation tracks a tone to about 0.1–0.2 Hz at 10 dB SNR. Fitting the S-shaped curve gives, **from one node with one microphone**:

- speed to about 3–5 % (limited by how much of the asymptotes is observed);
- CPA slant range to about 10–15 %;
- CPA time to about 0.3–0.5 s (20–30 m along track);
- the rest frequency f0, which is a classification feature (blade count x rpm).

This is an established technique (single-sensor flight-parameter estimation of propeller aircraft and helicopters, e.g. Ferguson and Quinn, JASA 1994 **[verify citation]**). Frequency is unaffected by mic gain, ground-effect nulls and directivity, and wind biases it by only v_wind/c (1.5 % at 5 m/s). Narrowband tracking also gains 15–20 dB over broadband wind noise, because a tone concentrates in one 1 Hz bin while wind noise is spread.

Limits: it needs tones, so it works for pistons, turboprops and helicopters, and not for jets. It needs motion, so a hover gives nothing. It assumes a straight constant-speed segment of about a minute.

### 1.5 Combined: expected accuracy

Hub fits a constant-velocity track (x, y, z, vx, vy, optionally vz, plus f0 and source level) to all nodes' level curves and Doppler curves with retarded-time geometry. With 4 or more nodes at 1.5–2 km spacing and the aircraft inside or near the footprint:

| Method | Horizontal | Altitude | Speed | Heading | Notes |
|---|---|---|---|---|---|
| Amplitude only | 500–1000 m | none | none | crude, from node sequence | fails above ~spacing/2 altitude |
| + CPA timing and peak width | 150–300 m along track; 20–40 % of range cross-track | +/-30–50 % | 15–20 % | 10–15° | works for jets too |
| + Doppler (tonal aircraft) | 100–300 m | +/-100–200 m | 3–5 % | ~5° | best case, calm air |
| Hovering or manoeuvring helicopter | 30–50 % of range | none | none | none | amplitude fallback only |
| Outside footprint by more than one spacing | bearing sector only | none | from Doppler | – | |

All positions are for the **emission time**, 5–30 s in the past. The hub extrapolates with the fitted velocity. An aircraft that turned during that interval is somewhere else. This latency is physical and cannot be engineered away.

### 1.6 Recommendation: what a node measures

Once per second, while something is detected:

1. Fundamental frequency of the strongest harmonic comb, 0.02 Hz resolution (2 bytes), and its level (1 byte, 0.5 dB steps).
2. A second independent tone if present (3 bytes) for twins, tail rotors, or a second aircraft.
3. Two or three band levels (for example 30–125 Hz, 125–500 Hz, 500–1500 Hz), 1 byte each.
4. In heartbeats: per-band background levels, a wind-noise indicator, battery voltage and temperature.

Time is conveyed by one "age of newest frame" field per packet (section 4.3).

Strongly recommended deviation from "single mic": **fit two mics 15–20 cm apart on each node.** Wind noise is uncorrelated between them and real sound is correlated, so using the cross-spectrum instead of the power spectrum buys roughly 10 dB of wind rejection for about $2 and 0.3 mW. This is not an array and does no direction finding.

---

## 2. ADS-B at every node? No.

| | ADS-B on each node | ADS-B at hub only |
|---|---|---|
| Added node power | LNA 10–30 mW + log detector ~50 mW + RP2350 running PIO and decode ~80 mW = **150–200 mW continuous** | 0 |
| Compared with acoustic node budget (5–10 mW) | 20–40x more | – |
| Solar/battery | ~20–30 W panel and ~100 Wh of cold-tolerant battery per node | 2 W panel, 6 Wh |
| Extra BOM | ~$25–40 plus 1090 MHz antenna | 0 |
| Benefit | none: 1090 MHz is line of sight to 100+ km, while the acoustic network spans about 10 km | – |

One receiver at the hub sees every aircraft the network can hear, provided the hub has a reasonable sky view. Additional points:

- **Receive 978 MHz UAT as well as 1090 MHz.** Many US piston aircraft flying below 18,000 ft use UAT for ADS-B Out. A 1090-only receiver would mislabel them as "non-ADS-B" and corrupt both calibration and detection. This also means the custom RP2350 1090 MHz front end is not sufficient as the only truth source.
- Use stock receivers at the hub for now (two RTL-SDR dongles with readsb and dump978). The custom RP2350 ADS-B front end remains a worthwhile separate project and could later become a low-power solar hub or relay, but it should not be on this project's critical path.
- Terrain can hide low aircraft from the hub. Mitigations: site the hub high, add a second receiver at a house with internet, or merge a community feed over the internet.
- Mode S replies without position (aircraft with a transponder but no ADS-B Out) still give ICAO address and pressure altitude when radar or TCAS interrogates them. The hub can fuse "Mode S aircraft at 9,500 ft nearby" with an acoustic horizontal fix, which supplies the altitude that acoustics measures worst.
- Silent or near-silent traffic (gliders, paragliders, balloons, small drones beyond a few hundred metres) is undetectable by this system.

---

## 3. Node hardware

### 3.1 MCU and radio

The RP2350 is the wrong part for the node. It has no radio, and always-on audio at even a reduced clock costs an estimated 15–30 mW **[verify by measurement]**, 3–5x the alternatives. It still works if a single toolchain matters more than panel size (budget a 5 W panel and about 20 Wh battery).

Recommended:

- **Prototype (stage 2): RAK WisBlock RAK4631** (nRF52840 + SX1262, +22 dBm) on a RAK19007 base with the RAK18000 PDM mic module **[verify current availability]**. Solar and battery connectors are on the base board. nRF52840 has a native PDM interface, an FPU, 256 kB RAM. Rust support exists through embassy-nrf and lora-rs. About $40–50 per node before enclosure.
- **Custom board (stage 3): STM32WLE5 module** (RAK3172 or Seeed Wio-E5, about $7–10) – MCU and SX126x-class radio in one package, 1.8–3.6 V, Stop mode around 1 µA, run around 70–100 µA/MHz **[verify]**. Note it has no FPU and 64 kB RAM; a 4096-point fixed-point FFT fits but is tighter than on the nRF52840. Alternatively keep nRF52840 + SX1262.

### 3.2 Microphone

- Stage 2: any PDM/I2S MEMS mic with at least 65 dBA SNR (TDK ICS-43434 I2S, or the RAK18000's PDM mic). Roughly 0.25–0.5 mA.
- Stage 3: a 70+ dBA SNR mic with low-frequency roll-off at or below 20–30 Hz for helicopter rotor fundamentals (Infineon IM73A135 analog or IM69D130 PDM class **[verify roll-off and current]**). Self-noise of about 21–25 dBA matters on calm nights, when a quiet valley is at 20–25 dBA.
- Two mics per node if the wind-rejection option is taken.

### 3.3 Timing and position: no GNSS

- Position: survey each node once at installation with a phone or handheld GNSS, averaged for a few minutes. 3 m error is 9 ms of sound travel, which is below the atmospheric uncertainty.
- Time: every packet carries the age in milliseconds of its newest frame at the instant transmission starts. The hub time-stamps reception with its NTP or GNSS clock. LoRa airtime is deterministic, so the error is the node crystal drift over the age (20 ppm x 60 s = 1.2 ms) plus under 1 ms of radio jitter. No downlink, beacon or RTC discipline is needed.
- Saving: about $8–10, an antenna, and 25 mA whenever a GNSS would be on.

### 3.4 Processing and sleep/wake

The mic and a low-rate DSP loop are always on. Deep sleep is not possible because a wake-on-sound threshold would miss the long quiet approach that the Doppler fit depends on.

- Sample at 8–16 kHz, decimate to 4 kHz.
- 4096-point Hann FFT with 50 % overlap: one frame per 0.5 s, 0.98 Hz bins. This is tens of milliseconds of CPU per second on a Cortex-M4; the CPU idles in WFI the rest of the time.
- Per-bin slow background tracker (minutes) for whitening. Persistent stationary tones (generators, transformer hum at 120 Hz) are learned and notched.
- Harmonic-comb detector for f0 between 10 and 200 Hz, peak interpolation, simple track continuity.
- Report gate: comb detected, or band energy more than about 6 dB above background for more than 5 s. Otherwise only a heartbeat every 10 minutes.
- Radio sleeps except during transmission and an occasional receive window for configuration.

### 3.5 Power budget

| Item | Average current at 3.3 V | Power |
|---|---|---|
| MCU (clocked low, ~15 % duty, idle in sleep) | 0.8–1.2 mA | 2.6–4.0 mW |
| Mic(s) | 0.25–0.6 mA | 0.8–2.0 mW |
| LoRa TX (see 4.4: ~225 s/day at ~120 mA) | 0.3 mA | 1.0 mW |
| Regulator and leakage | 0.05 mA | 0.2 mW |
| **Total** | **~1.5–2.1 mA** | **~5–7 mW; design for 10 mW** |

At 10 mW the node uses **0.24 Wh/day**.

### 3.6 Solar and battery for a 40°N mountain winter (example site)

- Noon sun elevation on 21 December is about 27° (90° − 40° − 23.4°; use your own latitude). Valley walls may shade the site for much of the day. Mount the panel **vertical, facing south**: it sheds snow, suits the low sun, and collects snow-reflected light.
- Design insolation on the panel: 1.0 peak-sun-hour for a poor week, 0.3 for storm days.
- **2 W, 6 V panel** (about 110 x 135 mm) with 60 % system efficiency: 1.2 Wh/day in a poor week (5x the load) and 0.36 Wh/day in storms (1.5x the load). A 1 W panel would break even; 2 W covers frost, partial shading and optimistic panel ratings.
- Battery chemistry: standard Li-ion and LiFePO4 must not be charged below 0 °C, and valley-floor nights reach -25 to -30 °C. Use **lithium titanate (LTO)**, which accepts charge to about -30 °C. Two 18650-size LTO cells in series (2.4 V nominal each, ~1.3 Ah) give about 6.2 Wh nominal, about 3.7 Wh at 60 % cold derating: **about 15 days with no sun at 10 mW**, about 25 days at 6 mW. Sodium-ion cells are a possible alternative **[verify cold-charge ratings and availability]**.
- Charger: an energy-harvesting charger with programmable over-voltage of 5.4–5.5 V (TI BQ25570 class) or a simple Schottky plus shunt clamp. A low-quiescent buck (TPS62840 class) to 3.3 V, with a few hundred µF at the radio for the 120 mA transmit pulse.
- **No-solar alternative worth serious consideration for the pilot:** two D-size lithium thionyl chloride cells of the high-pulse type (about 100 Wh together) run a 10 mW node for about a year, work to -40 °C, and remove the panel, charger and snow-cover problem. Cost about $20–25 per year per node.

### 3.7 Enclosure and wind screen

Wind noise decides whether the system works, so this is where node cost and effort should go.

- Mic behind an acoustic vent membrane (ePTFE), facing down under a small rain cap, inside a foam ball of at least 90 mm with a synthetic-fur cover. Larger is better at low frequency; a 150–200 mm cage with fur is noticeably better than a 90 mm ball.
- Height is a compromise. Wind speed and therefore wind noise fall quickly near the ground, but a 1–2 m snowpack would bury a low mic. Mount at 2.5–3 m on a pole or tree, accept the ground-interference comb, and let ADS-B calibration absorb it per node and season.
- Siting: sheltered clearings and forest edges are better than open ridges. Conifer wind noise is mostly above 1 kHz and outside the band. Keep at least 300–500 m from roads, creeks and buildings where possible.
- Expect rime and wet snow to freeze in the foam. This mostly attenuates high frequencies, which are not used. The node reports a wind/blocked-mic indicator so the hub can down-weight it.
- IP67 polycarbonate box, breather vent, conformal coat, 915 MHz antenna mounted as high as the pole allows.

### 3.8 Approximate node BOM (quantity 10)

| Item | Cost |
|---|---|
| MCU + LoRa module or WisBlock core/base | $10–35 |
| Mic(s) on small PCB | $3–8 |
| 2 x LTO cells + holder | $12–15 |
| 2 W panel | $8–25 |
| Charger, buck, passives, PCB | $8–12 |
| 915 MHz antenna + pigtail | $5–8 |
| Enclosure, vent, glands | $10–15 |
| Wind screen (foam + fur) | $10–15 |
| Pole/mount hardware | $10–15 |
| **Total** | **about $80–110** (about $60–80 with primary cells and no solar) |

---

## 4. LoRa link and airtime budget

### 4.1 US 902–928 MHz rules (FCC Part 15.247) [verify wording before deployment]

- Frequency-hopping mode with 125 kHz channels: at least 50 channels, at most 0.4 s on any channel per 20 s. This is the "400 ms dwell" limit.
- Digital-modulation mode, bandwidth at least 500 kHz: **no dwell limit and no hopping**, power spectral density at most 8 dBm per 3 kHz.
- Up to 1 W conducted with antenna gain up to 6 dBi. There is no duty-cycle limit in US rules.
- Use modules with FCC modular approval.

**Choice: LoRa at 500 kHz bandwidth, SF8, coding rate 4/5, +20 dBm.** No dwell problem, single fixed channel, short packets, and the hub needs only an ordinary SX1262 rather than an 8-channel concentrator. Power density at 20 dBm across 500 kHz is 20 - 10 log(500/3) = -2.2 dBm per 3 kHz, well inside the limit.

### 4.2 Link budget

- Sensitivity = -174 + 10 log(BW) + 6 dB noise figure + required SNR. At 500 kHz, SF8 (-10 dB): **-121 dBm**. SF9: -123.5 dBm. SF7: -118.5 dBm.
- TX +20 dBm, node antenna +2 dBi, hub antenna +5 dBi, 1 dB cable loss: maximum path loss **147 dB**.
- Free space at 915 MHz over 10 km: 111.7 dB, leaving 35 dB margin with line of sight.
- Two-ray ground model, node antenna 3 m, hub 10 m, 5 km: 40 log(5000) - 20 log(30) = 118 dB, leaving 29 dB.
- Forest and terrain obstruction typically cost 20–40 dB. **The hub must be sited with line of sight, or near it, to the valley floor.** Nodes that cannot reach it drop to SF9 (+2.5 dB, twice the airtime) or need a relay node.

### 4.3 Packet format

Event packet, one every 8 s while a detection is active, covering 8 one-second frames:

| Field | Bytes |
|---|---|
| Node ID, sequence, flags | 3 |
| Age of newest frame at TX start (ms) | 2 |
| Wind indicator, background level | 2 |
| 8 frames x (f0 2 bytes, tone level 1, two band levels 2) | 40 |
| Optional second tone, delta-coded | 5 |
| **Total** | **52** |

Heartbeat every 10 minutes: 12 bytes (battery, temperature, per-band background, wind indicator).

For protection against single packet losses the packet can instead carry 4 new and 4 repeated frames at a 4 s cadence, at double the airtime.

### 4.4 Airtime arithmetic

Time on air (8-symbol preamble, explicit header, CRC, coding rate 4/5):

| Bandwidth | SF | 12 bytes | 28 bytes | 52 bytes |
|---|---|---|---|---|
| 500 kHz | 7 | 10.3 ms | 16.7 ms | 25.7 ms |
| 500 kHz | 8 | 20.6 ms | 30.8 ms | **46.2 ms** |
| 500 kHz | 9 | 36.1 ms | 56.6 ms | 82.2 ms |
| 125 kHz | 7 | 41.2 ms | 66.8 ms | 102.7 ms |
| 125 kHz | 8 | 82.4 ms | 123.4 ms | 184.8 ms |
| 125 kHz | 9 | 144.4 ms | 226.3 ms | 328.7 ms |
| 125 kHz | 10 | 288.8 ms | 411.6 ms (over the 400 ms limit) | 616.4 ms (over) |

Per node per day, busy case (200 events x 90 s each, plus heartbeats):

- event packets: 200 x 90/8 = 2,250 packets x 46.2 ms = 104 s;
- heartbeats: 144 x 20.6 ms = 3 s;
- with false triggers and repeats, budget **225 s/day = 0.26 % duty**;
- transmit energy: 225 s x 0.4 W = 90 J = 0.025 Wh/day, about 1 mW average.

### 4.5 Nodes per hub

Unsynchronised transmission on one channel. If N nodes hear the same aircraft, the offered load is G = N x 0.0462 / 8 and the collision probability is about 1 - exp(-2G):

| Nodes active at once | G | Packet collision probability |
|---|---|---|
| 4 | 0.023 | 4.5 % |
| 8 | 0.046 | 8.8 % |
| 12 | 0.069 | 13 % |
| 20 | 0.116 | 21 % |

A lost packet costs 8 s of one node's curve, which the track fit tolerates. Practical limits:

- **up to about 12 nodes per channel** with one hub radio;
- 20–40 nodes with three hub radios on three 500 kHz channels (about $10 each), nodes assigned statically;
- beyond that, add time slots allocated by the hub.

---

## 5. Detection range, spacing and node count

### 5.1 Detection range per node (tonal detector for propeller/rotor aircraft, band energy for jets)

| Aircraft | Calm, quiet (night, inversion) | Moderate (2–4 m/s, daytime) | Windy (over ~6 m/s at the mic) |
|---|---|---|---|
| Helicopter | 6–10 km | 3–5 km | 1.5–3 km |
| Turboprop | 5–8 km | 3–4 km | 1.5–2 km |
| Piston single | 3–6 km | 2–3 km | 0.7–1.5 km |
| Jet departure | 8–15 km | 5–8 km | 2–4 km |
| Jet on approach (low thrust) | 3–5 km | 2–3 km | about 1 km |
| Jet at cruise, FL350 | heard when within ~10 km horizontally | marginal | not detected |

These are estimates from source level, spreading and absorption against assumed noise floors. They are the numbers the first experiment exists to replace with measurements. Cruise jets are not a localisation target (they all carry ADS-B); they are a noise source the hub explains away using ADS-B.

Winter valley inversions refract sound downward. That extends range, and also carries highway noise further.

### 5.2 Spacing and count

A track fit needs at least 3 non-collinear nodes, preferably 4–5, each with more than about 8 dB SNR. Designing for the piston single in moderate conditions (2–3 km range):

- **spacing 1.5–2 km**, in a triangular or staggered layout rather than a line along the valley;
- 4 nodes: smallest networked test, covers about 3 x 3 km around one approach path;
- **8–12 nodes: a small airport and its pattern, about 6 x 6 km**;
- 18–25 nodes: a 5 x 10 km valley section at 2 km spacing.

Outside the footprint, helicopters and turboprops are still detected and tracked in bearing and speed, with poor range.

---

## 6. Hub

### 6.1 Hardware

- Raspberry Pi 4/5 class or any small Linux box, mains powered, at a building with line of sight to the nodes. About 5 W.
- Two RTL-SDR dongles (1090 and 978 MHz) with filtered LNAs and outdoor antennas.
- One to three SX1262 LoRa radios on SPI, 5 dBi outdoor antenna.
- Time from NTP (a few ms is sufficient); GNSS PPS optional.
- Local weather: temperature from nodes, wind from the nearest airport weather station over the internet.
- A solar-powered hub is discouraged: 5 W continuous is 120 Wh/day, needing roughly a 200 W panel and 1 kWh of battery in December.
- Cost about $200–250.

Software in Rust is a natural fit. Log every packet and every ADS-B message raw and time-stamped, so all algorithms can be re-run offline against recorded data.

### 6.2 Calibration with ADS-B tracks

For each ADS-B aircraft and each node:

1. **Retarded time.** For each receive time t, solve t = tau + |p(tau) - x_node| / c_eff for the emission time tau by fixed-point iteration (converges in a few steps because v is much less than c). All predictions use the aircraft position at tau.
2. **Predicted level:** S(type) - 20 log r - a(f) r + G_node(band, elevation angle, season). Fit G_node, type source levels and an absorption scale. G_node absorbs mic gain, wind-screen loss, ground-interference pattern and local shielding.
3. **Predicted Doppler:** f = f0 x c_eff / (c_eff - v_radial), including the wind component. Fit f0 per aircraft and build a library of tone frequencies by aircraft type (ICAO address to type lookup).
4. **Effective sound speed and wind:** residuals in arrival time across node pairs estimate c_eff and a mean wind vector, updated hourly.
5. **Per-node detection statistics:** probability of detection versus predicted SNR and wind indicator. This becomes the weighting in the tracker.
6. **Oracle test (score against a trusted reference):** run the audio-only tracker on ADS-B aircraft with their ADS-B hidden and score position, altitude, speed and detection rate against truth. This gives a continuously updated, honest accuracy figure by aircraft class and weather, and is the regression suite for every algorithm change.

Node positions and clocks do **not** need acoustic calibration; survey positions and the age-field timing are already better than acoustics could provide.

### 6.3 Detection, localisation and tracking of non-ADS-B aircraft

1. **Explain known traffic first.** Predict each ADS-B aircraft's arrival window, level and Doppler curve at each node and assign matching node detections to it.
2. **Cluster the residual detections** across nodes by time window and by consistent f0 after Doppler correction.
3. **Initialise** from single-node Doppler fits (speed, CPA range, CPA time, f0), which constrain the track to a cone around each node. Intersect across nodes.
4. **Refine** by nonlinear least squares over all level and Doppler samples with the retarded-time model, weights from calibration.
5. **Track** manoeuvring targets with a particle filter or interacting-multiple-model filter (straight, turning, hover). Output position at emission time and an extrapolated present position with an honest error ellipse.
6. **Fuse Mode S altitude** when a position-less transponder reply is plausibly the same aircraft.
7. For jets and non-tonal sources, fall back to CPA time and peak width with the larger errors in section 1.5.

### 6.4 Classification hints

- f0 and harmonic pattern: 13–28 Hz with dense harmonics is a helicopter main rotor; 70–120 Hz clean comb is a propeller; 2-blade versus 3/4-blade and rpm from f0; two close f0 values with beating indicates a twin.
- Fitted speed: 30–60 m/s piston or helicopter, 70–130 m/s turboprop or jet.
- No tones, broadband, fast: jet.
- Match against the f0 library built from ADS-B aircraft.

### 6.5 False alarms

| Source | Rejection |
|---|---|
| Wind | No tones, uncorrelated between nodes (and between the two mics of one node), tracked by the wind indicator |
| Trucks, cars | Heard by 1–2 nodes only, since ground-level sources lose 20–30 dB more over terrain; speed under 35 m/s; Doppler swing under +/-10 %; CPA sequence follows a known road |
| Snowmobiles, chainsaws, dirt bikes | Rapid throttle-driven frequency jumps instead of a smooth S-curve; single-node |
| Generators, pumps, snow guns, transformers | Constant frequency, no Doppler; learned and notched per node |
| Trains, snow groomers | Slow, long duration, fixed corridor |
| Birds, insects, running water | Above 1 kHz, outside the band |
| Thunder, gunshots, avalanche control | Impulsive, under 2 s; can be located by true TDOA and labelled |

Core rule: declare an aircraft only when at least 3 nodes more than 1 km apart show a consistent moving solution with speed over about 25 m/s or altitude clearly above ground. The measured false-track rate during periods with no real traffic is a required output of stage 2.

Known weaknesses: two or more aircraft in the pattern at once (separable only if their tone frequencies differ), hovering helicopters, nodes close to a busy road (report constantly and waste airtime; move them).

---

## 7. Staged build plan

### Stage 0 – prove or kill (a few days, $0–50, no custom hardware)

- One recorder (laptop or Raspberry Pi with a USB mic in a foam-and-fur wind screen, or a field recorder) at a candidate site 1–3 km from regular traffic. Record continuous 8–16 kHz audio with accurately known start times for 3–7 days across calm and windy periods.
- Log ADS-B at the same time (existing RTL-SDR for 1090, a second for 978).
- Offline: spectrograms overlaid with the ADS-B-predicted, retarded-time Doppler and level curves.
- Measure: SNR of tone tracks versus slant range and wind for each class; single-node Doppler-fit error in speed, CPA range and CPA time against ADS-B truth; fraction of hours spoiled by wind; background event rate from roads.
- **Kill criteria:** if piston singles at 2 km slant range are below about 8 dB tonal SNR on more than half of passes in winds under 3 m/s, the network needs sub-kilometre spacing and is not practical. If more than about half of daylight hours are wind-masked at the best available siting, the system is a fair-weather tool only.
- Also emulate the node: run the planned 4 kHz fixed-point feature extractor and 52-byte packets over the recordings and confirm the fit works from packets alone.

### Stage 1 – multi-site recordings (2–3 weeks, about $150–400)

- 3–4 independent recorders at 1–2 km spacing (AudioMoth-class loggers or Pi Zero + I2S mic, clocks set by GNSS or NTP), raw audio to SD card, still no radio.
- Build the whole hub pipeline offline: calibration, track fit, oracle scoring, false-alarm analysis.
- Decide from data: one mic or two, mounting height, wind-screen size, real spacing.
- Exit criterion: audio-only tracks of hidden ADS-B aircraft within about 300 m horizontal and 10 % speed for at least 70 % of propeller passes in moderate conditions.

### Stage 2 – four LoRa nodes and hub (about $500–700)

- WisBlock (nRF52840 + SX1262 + PDM mic) nodes with primary lithium cells or the stock solar base, firmware producing the packets already validated in stage 1.
- Hub with ADS-B, LoRa and live tracker.
- Validate link margins, collision rate, age-field timing (check against a clap or starter-pistol test), power draw, cold behaviour.

### Stage 3 – custom low-power node

- Own PCB, LTO + 2 W vertical panel, final wind screen, two mics if justified. One full winter of unattended operation on 2–3 units before building more.

### Stage 4 – scale to 8–12 nodes

- Multi-channel hub, classifier, live map, alerting for non-ADS-B tracks, long-term accuracy statistics.

### Later

- Low-power RP2350 ADS-B receiver as a solar relay/hub for sites without mains.

---

## 8. Biggest risks and unknowns

1. **Wind noise at the microphone.** It sits in exactly the 30–500 Hz band the system depends on and can cut range by 3–5x. Unknown until measured on site. Mitigations: large wind screen, sheltered siting, two-mic coherence, narrowband detection.
2. **Real detection ranges.** The table in 5.1 is calculated, not measured. If actual ranges are half, node count quadruples.
3. **Jets and other non-tonal aircraft** get only the coarse CPA-timing solution. Non-ADS-B jets are rare, but accuracy for them will be poor.
4. **Manoeuvring and hovering aircraft** break the straight-line model. Pattern traffic near an airport turns frequently.
5. **Multiple simultaneous aircraft** in a busy pattern may be inseparable.
6. **Terrain:** both the LoRa path to the hub and ADS-B visibility of low aircraft depend on hub siting; mountain shading also cuts winter solar.
7. **Snow, rime and seasonal ground change** shift level calibration by several dB. Continuous ADS-B recalibration is assumed to cope; unproven.
8. **Road and recreational noise** near nodes may dominate airtime and false alarms in a populated valley.
9. **Part data marked [verify]** – mic roll-off and current, MCU run current, LTO and sodium-ion cold-charge behaviour, WisBlock availability, exact Part 15 wording – should be checked against datasheets and the rules before ordering.
10. **Inherent latency** of 5–30 s and position ambiguity during that interval make this a monitoring and after-the-fact tracking tool, not a collision-avoidance or real-time surveillance system.

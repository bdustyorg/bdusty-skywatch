# skywatch boards (v0.1, unbuilt)

Two tscircuit projects, one board each:

| Board | Path | Size | Layers | What |
|---|---|---|---|---|
| hub | `boards/hub/` | 96 x 52 mm, 14 x 9.5 mm notch | 4 | Pico 2 W carrier: 1090 MHz ADS-B front end + SX1262 LoRa receiver |
| node | `boards/node/` | 180 x 30 mm | 4 | Solar acoustic node: RAK3172, two mics 170 mm apart, LTO charger, ATGM336H GNSS (switched, for time sync) |

**Status:** both boards build with tsci-box with **0 errors**. On both boards:
- `check shorts`: no shorts;
- `check netlist`: 0 errors, 0 warnings;
- `check placement`: 0 errors, 0 warnings, no advisories.

The routing is frozen (section 7): every trace and via is replayed from a saved file instead of being autorouted on each build. The 11 hub RF segments are straight L1 traces with no vias, and no signal copper sits on L2 (the GND plane) on either board.

Neither board has been fabricated, powered or measured. "Fab-ready" here means the design rules pass in tscircuit. RF performance, the stackup impedance and the parts flagged in section 5 are still unverified.

For an order, before uploading `dist/<board>_gerbers.zip`:
- check JLC's 4-layer capability for the 0.2 mm drill / 0.3 mm pad vias;
- confirm the JLC04161H-7628 impedance stackup.

Design context: `../DESIGN.md`.

---

## 1. Block diagrams

### Hub

```
 1090 ant ── J1 edge SMA ── C1 ── U1 QPL9547 ── C2 ── FL1 TA1090EC ── C3 ── U2 QPL9547 ── C4 ── FL2 TA1090EC
             (50 ohm GCPW on L1, 0.30/0.20 mm, L2 solid GND; LNA first in each stage)                      │
                                                                         RA1 (0R) / RA2,RA3 (DNP pi pad) ─┘
                                                                              │
                                                 R30 53.6R ─┤── C30 ── U3 AD8313 (RSSI mode, VSET=VOUT)
                                                                              │ DET_OUT (~19 mV/dB)
                    ┌─────── R31 1k / C34 100p ──────────────────────────────┤
                    │                                                         ├── R32 ── U4 TLV3501 +IN
                    │        PWM (GP17) ─ R35 10k ─ C36 1u ─ R34 1M ─┐        │
                    │                                                 VTH ─ R33 100k ┘  (VTH = 0.91*avg + 0.09*PWM, tau ~90 ms)
                    │                                                  └─ C35 1u        U4 -IN = VTH
                    ▼                                                                    │ OUT ─ R36 33R
              Pico GP26/ADC0                                                       Pico GP16 (PIO)
 Pico GP18 ── 1k ── QPL9547 SHUTDOWN (100k pull-down = LNA on)

 USB (Pico micro-USB to the hub computer) ── VBUS ── FB1 ──┬── U5 TPS7A2033 ── V3V3_RF ──┬── R40 (0R) ── FB2 ── V_LNA (U1,U2)
                                                           │                             ├── AD8313
                                                           │                             └── FB3 ── V_CMP (TLV3501)
                                                           │   (5 V LNA option: remove R40, wire VBUS_F to VLNA_SRC)
                                                           └── U6 TPS7A2033 ── V3V3_LORA ── U7 E22-900M22S
 Pico SPI1: GP10 SCK, GP11 MOSI, GP12 MISO, GP13 NSS; GP14 BUSY, GP9 DIO1, GP8 NRST, GP7 RXEN, GP6 TXEN
 TXEN from GP6 (DIO2 unused). LoRa antenna: the E22 module's own IPEX connector.
```

978 MHz UAT is not on this board. It is received on the hub computer by an RTL-SDR running dump978 (DESIGN.md section 2). This board covers 1090 MHz only.

**Chain order (2026-11-23):** LNA first in both stages (`../sim-circuit/rf/REPORT.md` P1). The SAWs used to come first. Simulated: NF 2.59 → 0.51 dB, detector noise referred to J1 −94.7 → −97.9 dBm, link-budget ADS-B range ×1.44 (212 → 306 km under the report's assumptions), out-of-band rejection unchanged (≈ 49/58/88 dB at 850/915/1900 MHz). The 100 pF blocks C1–C4 stay on both ports of each LNA, so the SMA and both SAWs sit at 0 V DC. Not measured.

**Firmware note:** U1 now sees the hub's own LoRa TX with no SAW in front of it: about −3 dBm at U1 (assumes 25 dB antenna isolation), far below its +22 dBm damage rating but enough to blind the 1090 chain while it lasts. Do not transmit LoRa while listening for ADS-B, or accept the blind periods (`REPORT.md` P4). DESIGN.md plans no hub downlink or beacon, so today this is a rule for any future hub TX (ACKs, config).

### Node

```
 2 W 6 V panel ─ J1 ─ D1 SS14 ─ VPV ─ U5 BQ24650 sync buck (Q2/Q3 AO3400A, L1 10 uH, R25 40 mOhm)
                                      MPPSET 5.58 V, CV 2.69 V, I_fast 1.0 A, I_pre 0.1 A, termination off, TS fixed
                                                │
                                             BAT_LTO ── Q4 SI2333 (reverse polarity) ── J2: 2 x LTO 18650 in parallel (1S)
                                                │
                                   JP1 ─────────┤ 1-2  (LTO)
   J3: 2 x Li-SOCl2 D (parallel) ─ Q5 SI2333 ─ BAT_PRI ── 2-3 (primary; never connected to the charger)
                                                │
                                              VSYS ── U6 TPS63802 buck-boost ── V3V3_BB 3.59 V (C31/C32) ── U9 TPS7A2033 3.3 V LDO (EN = IN, C34 1 uF)
                                                │                               V3V3 ──┬── M1 RAK3172-T (+47 uF bulk; U9 output caps: C35 1 uF at the pin, C1/C2/C3 at M1)
                                                │                                     ├── U4 TPS7A20285 2.85 V LDO (EN = PA8, high = on; 1M pull-down) ─ VA
                                                │                                     │       VA ── MK1, MK2, U1, U2, VREF = VA/2 = 1.425 V
                                                │                                     ├── U3 TMP102 (I2C PA12/PA11, 0x48)
                                                │                                     ├── Q8 AO3401A (gate via Q9 2N7002K from PB12 = GPS_EN, 1M pull-down) ─ GPS_VCC
                                                │                                     │       GPS_VCC ── U7 ATGM336H-5N31 VCC + ON/OFF, U8 AT2659S VDD + SHDN
                                                │                                     └── R43 1k ── U7 VBAT (always on: RTC/ephemeris keep-alive, ~10 uA)
                                                └── Q6 AO3401A (gate via Q7 2N7002K from PA9) ─ 100k/100k ─ PB2/ADC (VBAT)

 MK1 (x = -85 mm) ─ 1u/27k ─ U1A diff x10 ─ U1B inv x10, 10.6 kHz ─┐   (identical chain at the other end:
 MK2 (x = +85 mm) ─ 1u/27k ─ U2A diff x10 ─ U2B inv x10, 10.6 kHz ─┤    MK2 / U2)
                                    1k / 15 nF at the module ─ PB3 (ADC, MIC1), PB4 (ADC, MIC2)
                                    (-3 dB at 6.7 kHz; the firmware CIC+FIR decimation sets the band)
 RF: RAK3172 pin 12 (RF pad) ─ R1 0R (C4 DNP shunt) ─ J4 U.FL ─ pigtail to the 915 MHz antenna
 Bring-up: J5 SWD (3V3, SWDIO, SWCLK, NRST, GND), J6 UART2 (3V3, TX, RX, BOOT0, GND), R2 10k BOOT0 pull-down
 Charger status: STAT1 -> PA0, STAT2 -> PA1 (open drain; use MCU pull-ups)
GNSS: J7 U.FL (passive 25x25 patch on a pigtail) ─ C40 470p ─ L3 7.5n (wire-wound) ─ U8 AT2659S LNA ─ U7 ATGM336H RF_IN
      (straight 0.38 mm L1 lines over the L2 plane; no antenna bias, VCC_RF open)
      U7 TXD -> PB7 (UART1_RX), PB6 (UART1_TX) -> U7 RXD, U7 1PPS -> PA15 (TIM2_CH1 / EXTI15)
```

---

## 2. Part choices

LCSC stock below is from jlcsearch.tscircuit.com and LCSC on 2026-11-22. The tsci-box build cannot reach the stock API, so the build's "may not have availability" warnings are a sandbox limitation, not a stock result. The full BOM with LCSC numbers is `hub/dist/hub_bom.csv` and `node/dist/node_bom.csv`, also in `../sim/boards/boards.json`.

### Hub

| Ref | Part | LCSC (stock) | Why |
|---|---|---|---|
| M1 | Raspberry Pi Pico 2 W, SMT on castellations | not stocked by LCSC; buy from Raspberry Pi resellers | Required by the spec. Footprint uses the datasheet SMT land (2.54 mm pitch, rows 17.78 mm apart). The board has an open 14.4 x 9.5 mm notch under the antenna, per datasheet 2.2.1 (14 x 9 mm keep-out). |
| FL1, FL2 | Tai-Saw TA1090EC | C20415295 (149) | 1090 MHz, 30 MHz BW. Datasheet: IL 2.3 dB typ, 30/33.5 dB rejection, 50 ohm with no matching network. **Low stock**; Tai-Saw TA1090EC equivalents: 1090 MHz SAWs in the same 3.8 x 3.8 mm package. |
| U1, U2 | Qorvo QPL9547TR7 | C5367093 (4407) | Datasheet: NF 0.38 dB and gain 24.6 dB at 900 MHz; 0.30 dB and 19.4 dB at 1.9 GHz. Internally matched to 50 ohm, so no tuning network. Bias network copied from QPL9547EVB-01 (3.32k Vbias, 18 nH choke, 100 pF blocks, 100k on SHUTDOWN). Better NF than PSA4-5043+ (0.75 dB, C5240848, 1006 in stock). SPF5189Z is not at LCSC. See the caveat in section 5 about 3.3 V operation. |
| U3 | ADI AD8313ARMZ-REEL7 | C481897 (446) | 0.1-2.5 GHz, ~70 dB range. Datasheet: 40 ns small-signal response (10-90 %), 18 mV/dB slope at 900 MHz, about 13.7 mA. Fast enough for 0.5 us Mode S pulses. ADL5513 has only 19 in stock. |
| U4 | TI TLV3501AIDBVR | C193413 (4715) | 4.5 ns push-pull comparator. SHDN tied low (enabled when more than 1.7 V below V+, per datasheet). |
| U5, U6 | TI TPS7A2033PDBVR | C2862740 (97925) | 300 mA LDO with low noise, one for RF and one for LoRa. |
| U7 | Ebyte E22-900M22S (SX1262) | not stocked by LCSC; Ebyte store / AliExpress | Exposes the SX1262 SPI, BUSY, DIO1, NRST and RF-switch TXEN/RXEN. The RAK3172 does not expose them, so it was not used here. Footprint is from Ebyte's E22-M manual s3.2 (14 x 20 mm, 1.27 mm stamp holes). The module has its own IPEX, which is used; the ANT stamp pad is left unconnected. |
| J1 | BWSMA-KE-P001 edge SMA | C496550 (84004) | Edge-launch jack with GND pads top and bottom. |
| L1, L2 | Murata LQG18HN18NJ00D | C98007 | 18 nH, matching the EVB's 0402CS-18NX. |
| FB1-3 | Murata BLM18PG221SN1D | C80165 (179k) | Supply isolation between digital and RF rails. |

**Gain plan:** LNA ~22 dB, then SAW -2.3, LNA ~22, SAW -2.3, giving about +39 dB before the AD8313 (simulated cascade: 40.2 dB gain, NF 0.51 dB; `../sim-circuit/rf/REPORT.md` §5). The board has had this order only since 2026-11-23; before that it was SAW-LNA-SAW-LNA, with a simulated NF of 2.59 dB. The noise floor over the 30 MHz SAW bandwidth is about -174 + 74.8 + NF, i.e. about -99 dBm at the antenna and about -60 dBm at the detector. That is above the AD8313's floor of about -65 dBm, so sensitivity is set by the front end, which is the point of the second stage. Strong nearby aircraft at -40 dBm reach about 0 dBm at the detector, near the top of its range. Fit the RA1-RA3 pi pad (for example 3 or 6 dB) if the detector saturates.

### Node

| Ref | Part | LCSC (stock) | Why |
|---|---|---|---|
| M1 | RAKwireless RAK3172-T, no-IPEX (RF pad) variant, US915 | not stocked by LCSC; RAK store / Mouser | STM32WLE5CC + SX1262. The -T variant has a TCXO and is rated -40 to 85 °C. The RF pad (pin 12) goes to the board's U.FL. Pinout and land pattern are from the RAK docs datasheet: 32 pads, 1.0 mm pitch, 15.5 x 15 mm. The exact order code for the no-IPEX, high-band variant still needs confirming. |
| MK1, MK2 | Infineon IM73A135V01XTSA1 | C3171831 (1161) | Analog differential output, 73 dB SNR, -38 dBV, about 170 uA (LCSC listing), bottom port. Matches DESIGN.md s3.2. Each has a 0.5 mm port hole through the PCB. |
| U1, U2 | TI TLV9002IDGKR | C398361 (29726) | Datasheet: 60 uA per amplifier typ (75 max), 1 MHz GBW, 30 nV/√Hz at 1 kHz. Gain 100 with a 1.9 kHz pole needs ~0.2 MHz GBW, so there is plenty of margin. |
| U5 | TI BQ24650RVAR | C53712 (6219) | Synchronous-buck solar charger with input-voltage MPPT. Input 5-28 V suits a 6 V panel (Voc ~7.2 V). VFB = 2.1 V, so CV can go as low as 2.1 V, which suits 1S LTO at 2.7 V. |
| U6 | TI TPS63802DLAR | C2845237 (16258) | Buck-boost, 1.3-5.5 V in once started, start-up needs 1.8 V, 11 uA Iq. Handles LTO (1.5-2.8 V) and Li-SOCl2 (3.6 V). Output is V3V3_BB = 3.59 V (FB R30 562k 0402WGF5623TCE C48838 / R31 91k: 0.5 V x (1 + 562/91)), which feeds U9. |
| U9 | TI TPS7A2033PDBVR (3.3 V LDO) | C2862740 (stock not read) | Added 2026-11-23 (SPICE P1). V3V3_BB → V3V3; EN tied to IN; C34 1 uF CL05A105KA5NQNC (C52923) at its input. Output: C35 1 uF CL05A105KA5NQNC (C52923) right at OUT (pad 1.2 mm from the OUT pad, own GND via to L2), because the TPS7A20 wants its output cap at the pin; plus C1/C2/C3 at M1 (about 40 uF effective; the TPS7A20 allows 0.47-200 uF), about 19 mm away on thin traces. The RAK3172's ADC reference is its VDD, so the TPS63802 power-save bursts on V3V3 showed up as signal; SPICE: worst spur 6.4 → -62 dB SPL at 2 mA, GNSS rail ripple 13.7 → 0.02 mVpp. Dropout ≤145 mV at 300 mA, about 75 mV at the 120 mA TX peak. Same part as hub U5/U6; `imports/TPS7A2033PDBVR.tsx` is a copy of the hub import with `pinAttributes` dropped (as for the other node LDO imports). At (0.6, 1.5), rot 180, between L2 and M1; C34 at (-1.95, 1.5); C35 at (1.7, 4.2), rot 90. |
| Q4, Q5 | Vishay SI2333CDS-T1-E3 | C144846 (7169) | P-FET reverse protection with Rds(on) specified at Vgs = -1.8 V (59 mOhm), so it stays enhanced on a low LTO cell. |
| D1 | SS14 | C2909920 | Panel reverse polarity, and blocks reverse current at night. |
| U4 | TI TPS7A20285PDBVR (2.85 V LDO) | C2866495 (stock not read) | Quiet mic/op-amp rail VA, enabled by PA8. Was the 3.0 V TPS7A2030 (C963429) until 2026-11-23 (SPICE P3): 3.0 V ±1.5 % could reach 3.045 V, above the IM73A135's 3.0 V absolute maximum; now VA max is 2.89 V. Clipping drops by 0.45 dB. Same SOT-23-5 (DBV) package; the new `imports/TPS7A20285PDBVR.tsx` (from `tsci import C2866495`, `pinAttributes` dropped) uses the `sot25_w2.2mm` footprint like the hub's TPS7A2033, where the old import used `w2.4mm`. |
| U3 | TI TMP102AIDRLR | C99269 (19395) | 0.5 °C, about 10 uA average (datasheet), 1 uA in shutdown. Placed away from the regulators. |
| J4 | Hirose U.FL-R-SMT-1(80) | C88374 (268k) | |
| J1-J3 | JST B2B-PH-K-S | C131337 | Panel, LTO and primary connectors. Mating housing PHR-2. |
| U7 | ZHONGKEWEI ATGM336H-5N31 (GPS + BDS) | C90770 (5937) | About $3.27 (1 pc) / $1.98 (100). 10.1 x 9.7 mm, 18 pads at 1.1 mm. Datasheet (ATGM336H-5N user manual v1.3, LCSC PDF): VCC 2.7-3.6 V, <25 mA tracking, 100 mA peak; VBAT 1.5-3.6 V at 10 uA typ; hot start ≤1 s, cold ≤35 s; 1PPS rising edge aligned to UTC, 30 ns (1σ). Pinout checked three ways (below). |
| U8 | ZHONGKEWEI AT2659S LNA | C883443 (20235) | The datasheet's passive-antenna circuit (s2.7.2) puts an AT2659 LNA in front of RF_IN; the module is specified for 15-30 dB of antenna gain. AT2659S datasheet: 20 dB, NF 0.8 dB, 4.4 mA, 50 ohm output; pins 1 RFIN, 2/3 GND, 4 RFOUT, 5 SHDN (high = on), 6 VDD. |
| L3 | Murata LQW15AN7N5H00D 7.5 nH ±3 % wire-wound 0402 | C397303 (7779, jlcsearch 2026-11-23) | AT2659S input match. Was LQG15HS6N8J02D 6.8 nH (C77110) until 2026-11-23 (RF study P2): the inductor's Q, not its value, sets the noise figure, so the high-Q wire-wound part gives NF at L1 1.14 → 0.97 dB, C/N0 +0.30 dB (L1) / +0.40 dB (B1), J7 return loss 13 → ~15 dB. The ±5 % LQW15AN7N5J00D (C113120, 8007) is the alternative. |
| C40 | Murata GRM1555C1H471JA01D 470 pF C0G | C76971 (251k) | AT2659S input DC block (RFIN abs max 1.0 V). |
| C42 | Murata GRM1555C1H101JA01D 100 pF C0G | C77177 (903k) | LNA VDD bypass (datasheet optional C3), with C41 100 nF (optional C2). |
| Q8, Q9 | AO3401A, 2N7002K | C15127 (1.17M), C414015 (2.26M) | GPS_VCC high-side switch, same parts as Q6/Q7. R40 100k gate pull-up, R42 10k + C46 470 nF (gate-source) delay and soften the turn-on (SPICE: 0.23 A inrush, 15 mV V3V3 dip, rail ready in 1.8 ms; with the old 47 nF it was 0.92 A, not the ~0.1 A once estimated here), R41 1M keeps GPS_EN low at reset. |
| J7 | Hirose U.FL-R-SMT-1(80) | C88374 (263k) | GNSS antenna, same part as J4. |
| C41, C44 / C43 / C45 / C46 | 100 nF CL05B104KO5NNNC / 10 uF 0603 CL10A106KP8NNNC / 1 uF CL05A105KA5NQNC / 470 nF 16 V X5R TCC0402X5R474K160AT | C1525 (33.0M) / C19702 (9.8M) / C52923 (9.1M) / C2887019 (stock not read; was 47 nF C107020) | GNSS decoupling (C43 = datasheet 10 uF at VCC), VBAT bypass, Q8 soft-start gate cap. Pinned, because the parts engine had picked wrong values for them. |
| R40 / R41 / R42 / R43 | 100k / 1M / 10k / 1k 0402 (UniOhm 0402WGF…) | C25741 (11.9M) / C26083 (3.5M) / C25744 (34.5M) / C11702 (29.2M) | Q8 gate pull-up, GPS_EN pull-down, gate series resistor, VBAT feed. |
| R101/R102/R201/R202 | 27k 1 % 0402 UniOhm 0402WGF2702TCE | C25771 (stock not read) | Stage-A input resistors (were 2.2k). Mic output load is now ≥ 25 kΩ, per the IM73A135 datasheet (SPICE P4). |
| R103/R104/R203/R204 | 270k 1 % 0402 UniOhm 0402WGF2703TCE | C25770 (stock not read) | Stage-A feedback/reference (were 22k); gain stays x10. |
| C102/C103/C202/C203 | 1 uF 0402 X5R CL05A105KA5NQNC | C52923 (9.1M) | AC coupling (were 10 uF; the 10 uF X5R parts were microphonic). High-pass 5.9 Hz with 27k. |
| C105/C205 | 150 pF C0G 0402 Murata GRM1555C1H151JA01D | C76951 (stock not read) | Stage-B pole (was 820 pF X7R): 10.6 kHz, SPICE P6 drone band. C0G also tightens the MIC1/MIC2 phase match. A ±1 % part (GRM1555C1H151FA01D, C237333) exists. |
| C10/C11 | 15 nF 50 V X7R 0402 0402B153K500NT | C501821 (13121, jlcsearch 2026-11-23) | ADC RC with R10/R11 1k (was 47 nF): 10.6 kHz pole. jlcsearch lists no 15 nF C0G in 0402, so this is X7R. |

**GNSS module choice and verification.** ATGM336H-5N31 (C90770) was used, not the Quectel L76K fallback. The pinout and land pattern were checked against:
1. the datasheet pin table (s2.4) and top-view pin diagram (s2.3): right column 1 GND, 2 TXD, 3 RXD, 4 1PPS, 5 ON/OFF, 6 VBAT, 7 NC, 8 VCC, 9 nRESET (bottom to top); left column 10 GND, 11 RF_IN, 12 GND, 13 NC, 14 VCC_RF, 15 reserved, 16 SDA, 17 SCL, 18 reserved (top to bottom);
2. the datasheet land drawing (s2.2): 9 pads per side at 1.1 mm pitch, centres 0.65 mm from the body ends, pads 0.8 x ~1.8 mm straddling the 9.7 mm body edge;
3. the raw EasyEDA footprint for C90770 (GPSM-SMD_ATGM336H-TR), dumped from easyeda.com: two rows 9.62 mm apart, pitch 1.1 mm, pads 0.70 x 1.77 mm, numbered counter-clockwise from pin 1. That is the datasheet top view rotated 90°.
4. the built board: pad centres from `circuit.json` run counter-clockwise 1-18. Pin 11 sits between GND 10 and GND 12; pin 1 is opposite 18 and 9 opposite 10.

The imported footprint (EasyEDA pads, 0.70 mm wide; the datasheet drawing shows 0.80 mm) is used as is, at `pcbRotation` 90. In `imports/ATGM336H_5N31.tsx` the labels `1PPS` and `ON`/`OFF` were renamed `PPS` and `ON_OFF`, because a selector cannot start with a digit. The `requiresPower` attributes were removed from it and from `AT2659S.tsx`, as was done for the other imports. The AT2659S SOT-23-6 pads match its EasyEDA footprint (C883443) and the datasheet pin table. Its EasyEDA label `N_SHDN` was renamed `SHDN`, because the datasheet gives high = on.

`imports/U_FL_R_SMT_1_80_.tsx` now declares `insertionDirection="from_above"`, which is true of a U.FL. Without it, placement DRC inferred a sideways cable entry for J7 at the bottom edge.

**Charger choice:** BQ25570 was rejected because its VIN max is 5.1 V and a "6 V" panel has Voc around 7 V. SPV1050 had only 6 in stock. LTC3129 had 105 in stock and a 200 mA limit. BQ24650 is a full CC/CV charger at 1 A max and 0.1 A precharge; the panel's MPPT point limits the actual current.

**Charger settings:**
- Termination is disabled (TERM_EN to GND), because LTO tolerates float at 2.7 V.
- TS is held at 60 % of VREF by resistors, because LTO is charged below 0 °C and JEITA/thermistor limits must not apply.
- Precharge runs until the cell reaches 1.55 V on VFB, i.e. 1.99 V at the battery. The BQ24650 has a 30-minute precharge timeout, after which it faults until it is power-cycled. In practice the panel power-cycles it every morning. Firmware should still stop the load at about 2.0 V so the cells rarely fall into precharge.

**Cell arrangement:** this board uses a **1S2P** LTO pack (2 x LTO 18650 in parallel, 1.5-2.8 V) as the task specified. **DESIGN.md s3.6 says 2S** (two cells in series). The BQ24650 feedback divider (R26 133k / R27 470k) gives a CV point of 2.1 x (1 + 133/470) = **2.694 V**. For 2.76 V use 147k; for 2.80 V use 158k over 475k. Energy is the same, about 6.2 Wh nominal. 1S needs no balancing and suits the 1.3-5.5 V buck-boost.

**Two mics: long board, not a cable.** The board is a 180 x 30 mm strip with MK1 at x = -85 mm and MK2 at x = +85 mm, 170 mm apart, as DESIGN.md asks (15-20 cm). Reasons:
- Both channels are identical: same supply, same ground, same op-amp layout.
- No connector or cable sits in the high-impedance analog path.
- No second PCB is needed.

Each mic's gain stage sits right next to it. Only the low-impedance amplified signal crosses the board, to an RC filter at the RAK3172 ADC. The enclosure needs two ePTFE-vented ports 170 mm apart, under one long windscreen or two. If separate windscreens on a bar are preferred later, the alternative is a small mic-plus-op-amp daughterboard on a shielded cable.

**Mic chain:**
- Stage 1: differential x10 (27k / 270k), AC-coupled with 1 uF, giving a high-pass at about 5.9 Hz. The 27k inputs keep each mic output load ≥ 25 kΩ (IM73A135 datasheet; it was 2.2k until 2026-11-23).
- Stage 2: inverting x10 with 100k || 150 pF C0G, a 10.6 kHz pole.
- At the ADC: 1k / 15 nF, a 10.6 kHz pole. Together the analog chain is -3 dB at 6.7 kHz (SPICE P6, "drone band"); the firmware decimation filter, not the hardware, picks the band. Noise per 1 Hz bin and clipping are unchanged.
- Total gain is 40 dB (+0.44 dB from the P4 values, per SPICE). With -38 dBV sensitivity (12.6 mV rms at 94 dB SPL), the op-amp output clips around VREF = 1.425 V (VA = 2.85 V) at about 92.1 dB SPL for a sine (SPICE: 92.96 dB SPL as built, -0.45 dB for VA = 2.85 V, -0.44 dB for the P4 gain; estimated, the combination was not simulated). That is about 12 dB above a light helicopter at 150 m (DESIGN.md: ~80 dBA).
- Oversampling the ADC is mandatory (firmware notes, section 3a).
- If loud sources clip, change R106/R206 (100k) for less gain.
- Board-part phase σ between the channels at 100 Hz is 0.38° with the P4 values (SPICE); the mics' own roll-off spread dominates, so calibrate the phase per node (section 3a).

---

## 3. Node power budget (3.3 V rail, then at the battery)

| Item | Source of the number | Average current |
|---|---|---|
| RAK3172 MCU, clocked low, ~15 % duty | DESIGN.md estimate (STM32WL run current **not re-checked**) | 0.8-1.2 mA |
| RAK3172 sleep floor | RAK datasheet: 1.69 uA | ~0 |
| LoRa TX, 225 s/day | RAK datasheet 87 mA @ 20 dBm (868 MHz); DESIGN.md 120 mA @ 22 dBm | 0.23-0.31 mA |
| 2 x IM73A135 | LCSC listing 170 uA each (Infineon datasheet not read) | 0.34 mA |
| 4 x TLV9002 amplifiers | TI datasheet 60 uA typ / 75 max each | 0.24 mA (0.30 max) |
| VREF divider 100k + 100k (from VA = 2.85 V) | calculated | 0.014 mA |
| U4 TPS7A20285 VA LDO | LCSC listing: Iq ~6.5-8.5 uA | 0.008 mA |
| TMP102, 1 conversion per few s | TI datasheet: 10 uA avg at 4 Hz, 1 uA in shutdown | <0.01 mA |
| GNSS backup (U7 VBAT via R43, always on) | ATGM336H datasheet: Ibat 10 uA typ | 0.010 mA (0.79 mWh/day at 3.3 V) |
| GNSS fix, U7 + U8 on (see below) | ATGM336H <25 mA + AT2659S 4.4 mA ≈ 29.4 mA = 97 mW | 0.04-0.49 mA |
| **3.3 V total, without GNSS** | | **1.63-2.17 mA = 5.4-7.2 mW** |
| TPS63802 Iq (11 uA) + light-load efficiency (~80-85 %, **not checked** against the efficiency curves) | | +1.0-1.5 mW |
| U9 TPS7A2033 (V3V3_BB 3.59 V → 3.3 V: ~0.29 V headroom x load, + Iq ~8.5 uA); C34/C35 add only ceramic leakage | SPICE report (P1) | +0.7 mW |
| BQ24650 battery drain with no panel (≤15 uA) + VFB divider (4.5 uA) | TI datasheet | ~0.05 mW |
| **At the battery** | | **≈ 7.2-9.5 mW → 0.17-0.23 Wh/day** |

**GNSS energy per day** (3.3 V rail; divide by ~0.85 for the battery). One fix = 97 mW (25 mA module, the datasheet's "<25 mA" taken as typical, plus the 4.4 mA LNA) for the stated time. With VBAT kept alive, ephemeris stays valid for about 2-4 h, so hot starts (≤1 s to fix per the datasheet, 30 s used here to allow for convergence and the time message) are realistic only when fixes are less than a few hours apart:

| Schedule | On time / day | Average current | Energy / day (3.3 V) | At the battery |
|---|---|---|---|---|
| 4 fixes/day x 30 s | 120 s | 0.041 mA | 3.2 mWh | 3.8 mWh |
| 4 fixes/day x 60 s (warm/cold starts) | 240 s | 0.082 mA | 6.5 mWh | 7.6 mWh |
| hourly x 30 s (time sync) | 720 s | 0.25 mA | 19.4 mWh | 22.8 mWh |
| hourly x 60 s | 1440 s | 0.49 mA | 38.8 mWh | 45.6 mWh |
| backup only (always) | - | 0.010 mA | 0.79 mWh | 0.93 mWh |

The worst case, hourly 60 s fixes, adds about 0.047 Wh/day at the battery. That takes the node from 0.17-0.23 to about 0.22-0.28 Wh/day (9.2-11.5 mW average, including U9), inside DESIGN.md's 10 mW design figure only at the low end. The SPICE energy model puts U9's cost at 22.0 → 20.3 days of autonomy (2 cells, -20 °C, 8 mW base, 4 fixes/day). Four short fixes a day add under 1 % of the daily budget. While the GPS is on, R40 (100k gate pull-up) draws 30 uA and R41 3.3 uA, both negligible. Off, the switch draws nothing: Q9 is off and the gate sits at V3V3.

This agrees with DESIGN.md s3.5 (5-7 mW, design for 10 mW):
- The second mic and the discrete op-amps add about 1.2 mW. That puts the analog section at the top of DESIGN.md's 0.25-0.6 mA mic line.
- Cutting the mic rail (PA8 low, LDO U4 off) saves about 0.6 mA when the node is told to idle.
- At 10 mW the 6.2 Wh pack (about 3.7 Wh after 60 % cold derating) still gives about 15 days with no sun.
- The panel at its 5.58 V set point gives roughly 2 W x 1 peak-sun-hour x ~0.85 (buck) x fixed-point MPPT loss. That is ~1.4 Wh/day in a poor week, about 7x the load.

Hub power (USB, not budgeted against solar): Pico 2 W ~25-100 mA, plus 2 x QPL9547 (~40-65 mA each; 65 mA at 5 V per datasheet, lower at 3.3 V), AD8313 13.7 mA, TLV3501 3.2 mA, E22 5 mA RX. That totals roughly 0.15-0.25 A from USB.

---

## 3a. Node pin assignments (RAK3172) and GNSS firmware notes

| RAK3172 pin | MCU pin | Net | Use |
|---|---|---|---|
| 1, 2 | PA3, PA2 | J6 RX/TX | UART2: AT/bootloader (bring-up) |
| 3 | PA15 | GPS_PPS | U7 1PPS. TIM2_CH1 (AF1, 32-bit input capture) and EXTI15 (Stop2 wake). Confirmed in the STM32WLE5 datasheet pin and AF tables. |
| 4 | PB6 | GPS_RXD | USART1_TX → U7 RXD |
| 5 | PB7 | GPS_TXD | USART1_RX ← U7 TXD (NMEA, 9600 8N1 default) |
| 6, 29 | PA1, PA0 | CHG_STAT2/1 | BQ24650 status (open drain) |
| 7, 8 | PA13, PA14 | J5 | SWD |
| 9, 10 | PA12, PA11 | SCL, SDA | TMP102 |
| 19 | PA8 | MIC_EN | VA LDO enable |
| 20 | PA9 | VBAT_EN | VBAT sense switch |
| 26 | PB2 | VBAT_ADC | ADC |
| 27 | PB12 | GPS_EN | GNSS power, high = on (R41 1M pull-down) |
| 31, 32 | PB4, PB3 | MIC2_ADC, MIC1_ADC | ADC |
| 13-16, 25, 30 | PA7, PA6, PA5, PA4, PA10, PB5 | - | free |

R12 (MIC_EN pull-down, 1M) was mis-assigned by the parts engine to C25741 (a 100k part). It is now pinned to C26083.

Before the change, `node_netlist.txt` listed PA15, PB6, PB7 and PB12 as NOT_CONNECTED. They now carry the GNSS nets.

**GNSS firmware notes**
- **No back-powering through the I/O.** The GPS rail (GPS_VCC) is cut by Q8, but U7's TXD/RXD/1PPS pins have clamp diodes to it. While GPS_EN is low:
  - drive PB6 (TX) **low** or set it to analog/high-Z, never high;
  - set PB7 and PA15 to analog or input with **no pull-up**.
- **PA15 resets as JTDI with its internal pull-up on.** That back-feeds the unpowered module until firmware reconfigures the pin, so set PA15 to analog at boot before anything else.
- **Power-up sequence:**
  1. set GPS_EN (PB12) high;
  2. wait about 10 ms (C46 470 nF / R42 soft start: SPICE puts the rail ready at 1.8 ms; plus module boot);
  3. only then enable USART1 (TX idle high) and the PA15 capture/EXTI.
- **Power-down sequence:** do the reverse. Put the pins in the off state first, then set GPS_EN low.
- **VBAT stays powered** through R43 from V3V3. The RTC and ephemeris survive GPS_EN off, so a restart within a couple of hours is a hot start (≤1 s per the datasheet).
- **Timing.** Capture the 1PPS rising edge on TIM2_CH1 and match it to the next NMEA RMC/ZDA time. The datasheet gives 30 ns (1σ). Typical sync is a 30-60 s fix about every hour. That keeps the per-node clock aligned for the acoustic time-difference work.
- **Antenna status.** The module reports `$GPTXT,...ANTENNA OPEN` because VCC_RF is unused (passive patch). Ignore it.
- **Mic quiet time.** Optionally hold off audio capture, or flag frames, while the GPS is on. It sits about 18 mm from the MIC2 op-amp chain and its TCXO and digital core run during a fix.
- **No LoRa TX during a GNSS fix** (RF study P4). At 0.2 m antenna spacing the 915 MHz carrier reaches the AT2659S input at about -9 dBm, above its -15 dBm input P1dB.

**Audio / ADC firmware notes** (from `../sim-circuit/spice/REPORT.md`, 2026-11-23)
- **Oversampling is mandatory (F1).** The ADC reference is the RAK3172's VDD (V3V3, now behind U9). Sample at 256 kS/s and decimate with a proper CIC + FIR filter, not a plain 64-sample average. Plain 4 kS/s puts ADC noise above the mic noise from about 150 Hz up, and aliases supply ripple into the band.
- **The decimation filter picks the band.** The analog chain is now -3 dB at 6.7 kHz (C105/C205 150 pF, C10/C11 15 nF). Decimate to 4 kS/s for the 30-1900 Hz tone band, or to 16 kS/s for the drone band (MCU +1.5-4 mW, assumed in the SPICE study).
- **Calibrate the MIC1/MIC2 phase once per node (F3).** The board parts give 0.38-0.57° σ at 100-200 Hz, but the mics' own roll-off spread brings it to about 1.8° at 200 Hz (3.4° at 100 Hz). The mismatch is static, so measure it once with both mics in a common sound field and store a per-node correction.
- **Blank or flag audio frames (F2)** around GNSS power-up (inrush step on V3V3), every LoRa TX (120 mA step, RF pickup) and large MCU-activity steps.
- **Bench check before ordering:** with each mic input shorted to VREF, capture 1 s at 256 kS/s with MODE low (power save) and then MODE forced high, and compare the spectra.

## 4. Stackup and RF layout notes (hub)

- Assumed stackup: JLCPCB 4-layer 1.6 mm **JLC04161H-7628**. L1-L2 prepreg 0.2104 mm, εr ≈ 4.4. L1 carries signals and GND pour. L2 is a solid GND reference. L3 and L4 carry routing plus GND pour.
- 50 ohm GCPW on L1: **w = 0.30 mm, gap = 0.20 mm** to the coplanar ground, with L2 as the ground below (since 2026-11-23; it was 0.36/0.20). The 2-D solver in `../sim-circuit/rf/` (35 µm copper and solder mask included) gives **50.6 Ω** for 0.30/0.20 and 46.2 Ω for the old 0.36/0.20. The old "about 51 Ω" figure came from the conformal-mapping formula with zero-thickness copper. The study puts the effect of the old width at < 0.01 dB, because the segments are short. **Confirm with JLC's impedance calculator** and order with impedance control. The exact εr at 1 GHz still moves this by a few ohms.
- The RF chain is hand placed on one straight line (y = -14 mm), from the edge SMA at x = +45 to the AD8313 at x = 0: J1 45.1 → C1 40 → U1 36.5 → C2 32.5 → FL1 28 → C3 23.5 → U2 20 → C4 16 → FL2 11.5 → RA1 7.4 → C30 4.3 → U3 0. The 11 RF segments are explicit straight 0.30 mm L1 traces with no vias, not autorouted.
- **No in-line GND stitching rows.** Earlier versions of this README described two rows at ±1.5 mm, 2 mm pitch. They were never built: the 3.2 mm `rfKeep` keep-out round every part blocked every position. The sim study found it (`REPORT.md` §3), and openEMS gives 49.3 Ω without fences and 48.75 Ω with them, so fences don't matter at 1.09 GHz. The rows were not added in the 2026-11-23 re-layout either: the LNA bias, choke and shutdown parts sit 1–3 mm off the line and leave no clean room at ±1.5 mm, and vias there would block those escapes. As built, GND near the line comes from:
  - the L1 pour;
  - four 0.3/0.6 mm GND vias at each SAW's ground pads (±2.3 mm);
  - a via fence at ±6.1 mm just inside the shield land;
  - a via septum at x = 24.6 (y ±1.5/3.5/5.5), between FL1 and C3, which separates the two stages;
  - the GND escape vias of the nearby pads.
  
  Counted from `circuit.json` (2026-11-23): 17 vias lie within ±2 mm of the line between x = 0 and 45. Of these, 15 are GND: 13 escape vias at 0.3 mm (8 of them at the SAW GND pads) and the two 0.6 mm septum vias. The other two are signal vias (the V_LNA crossing and the AD8313 VPOS1 hop).
- Shield land SH1-SH6: 0.8 mm exposed GND strips on the rectangle x -4.2..41.6, y -21..-7, enclosing both LNAs, both SAWs and the AD8313. J1 and its pads stay outside; C1 sits just inside the east wall. There are 1.5 mm gaps for RF in (east wall) and DET_OUT (west wall). I confirmed the strips are in F_Cu and F_Mask (openings) in `hub_gerbers.zip`. No can is chosen yet; size it to the land, or use SMT shield clips with a folded lid.
- SAW keep-out: the TA1090EC datasheet asks for no matching network. Its land pattern is the EasyEDA/LCSC one. Apart from each SAW GND pad's own short escape stub, no traces other than the in/out line run under the SAWs on L1 (checked in the 2026-11-23 build). The L1 pour clears 0.2 mm.
- `copperpour unbroken` on L2 keeps most autorouted signals off L2. A few GND-net segments still use it, so check L2 continuity under the RF line in a Gerber viewer before ordering.
- **Signal and GND-escape vias are 0.2 mm drill / 0.3 mm pad** (the tscircuit router size). Every GND pad drops to L2 through its own via, with two exceptions (2026-11-23 count): the adjacent E22 GND2/GND3 pads share one via, and so do J1's top and bottom GND pads, which share one position. No via is in a pad. That is within JLC's 4-layer capability but tighter than their standard 0.3 mm drill. My GND stitching vias are 0.3 / 0.6 mm.

Node RF: the RAK3172 RF pad to the U.FL is about 4 mm of 0.5 mm trace on L1, close to 50 ohm over the same stackup. R1 is a 0R in series and C4 is a DNP shunt, giving room for a pi match.

Node GNSS RF: J7 (62.95, -12.2) → C40 → L3 → U8 is one straight 0.38 mm L1 line at y = -12.2. U8 RFOUT → U7 RF_IN is a 2 mm straight line at y = -10.3. Both are explicit `pcbStraightLine` traces with no vias, over the solid L2 plane. Microstrip w = 0.38 mm on 0.21 mm prepreg (εr 4.4) is about 50 ohm; it was not checked with JLC's calculator. Clearances:
- J7 is 61 mm from J4 (915 MHz);
- the GNSS RF path (J7 to U7) is about 50-70 mm from U6/L2 (TPS63802) and more than 85 mm from U5/L1 (BQ24650). The GPS_VCC switch (Q8/Q9) is about 41 mm from U6;
- the module's nearest edge is about 18 mm from the MIC2 op-amp parts (C205 at x = 70.4). J7 and the LNA are about 11 mm from the nearest of them; that part of the chain carries only the received L-band signal.

---

## 5. Not checked / open issues

- **Nothing has been built.** RF gain, noise figure, SAW rejection, AD8313 dynamic range, comparator thresholds, LoRa range, mic noise floor, charger behaviour with real LTO cells in the cold, and the power figures above are all unverified on hardware.
- **QPL9547 at 3.3 V.** It is specified from 3.15 V but characterised at 5 V / 65 mA. The 3.32k bias resistor gives less current at 3.3 V, so gain and OIP3 are lower and not characterised. Fallback: remove R40 and wire C41's VBUS_F pad to R40's VLNA_SRC pad, which runs both LNAs from filtered VBUS (about 4.8 V; check the 5 V USB droop). Then retune R10/R20 if needed. The R41 DNP footprint for this was removed, because DNP parts could not be frozen cleanly.
- **Datasheets I could not read:**
  - Infineon IM73A135: the URL returned 404, so pinout, current and port position come from the EasyEDA/LCSC footprint and listing. Check OUT+/OUT-/VDD and the port-hole size against the real datasheet.
  - **IM73A135 supply range:** the SPICE study (2026-11-23) read the datasheet (farnell.com/datasheets/3629245.pdf): 3.0 V absolute maximum and a ≥ 25 kΩ output load. VA is now 2.85 V (U4 TPS7A20285, max 2.89 V) and the load 27k, so both are met. The pinout and port-hole checks above are still open.
  - Mini-Circuits PSA4-5043+: HTTP 403. Not used.
  - The E22 TXEN/RXEN truth table was read (TX = TXEN 1/RXEN 0, RX = 0/1), but no recommended decoupling values. 22 uF + 100 nF is used.
- **Pico 2 W:**
  - The SMT land uses 2.8 x 1.6 mm pads at ±9.1 mm. This is not copied from Figure 5, which is an image without numbers; only the paste-stencil dimensions (3.8 mm, 15.58 mm) are given.
  - The order code `SC1633` for the Pico 2 W is from memory; check it.
  - Copper under the module's USB-shell pads and test points TP1-TP6 is not voided.
- **RAK3172:** the land pattern is from the RAK pad-layout image (dimensions read by eye: 1.0 mm pitch, 0.7 x 1.8 mm pads). The pin-1 orientation comes from rotating the pin-out picture 90° to match the mechanical drawing. Check both against a real module or RAK's published footprint files.
- **Edge SMA (BWSMA-KE-P001):**
  - The GND pads on the bottom layer are my addition; the EasyEDA footprint had them only on the top layer.
  - The board edge position relative to the pads is inferred from the courtyard and silkscreen.
- **DRC:** placement DRC is on in both frozen builds.
  - The hub's antenna notch is part of the board outline. A cutout is added only while re-autorouting (`FREEZE = false`), to keep the router out of it.
  - The node's mic port holes come from the IM73A135 footprint.
- **GNSS (U7/U8/J7), not verified on hardware:**
  - The LNA input match (L3 7.5 nH wire-wound, from the RF study's noise cascade) is simulated with an AT2659S input impedance fitted to datasheet return-loss points; it is not measured on this layout or with the patch.
  - The patch, pigtail loss and case wall detune are unknown. The RF study gives +0.25 dB C/N0 for a pigtail ≤ 50 mm instead of 100 mm.
  - V3V3 (which feeds GPS_VCC through Q8) now comes from U9, an LDO after the TPS63802. SPICE: GNSS rail ripple 13.7 → 0.02 mVpp (the datasheet asks for ≤50 mVpp). Not measured.
  - The datasheet does not say whether VBAT feeds the I/O ring while VCC is off. R43 (1k) limits any such current; the 10 uA backup figure is the datasheet typical, not measured.
  - The "<25 mA" module current is a datasheet maximum-style figure. The budget uses it as typical.
  - Whether the module's internal pull-ups (if any) on ON/OFF or nRESET matter is unknown. ON/OFF is tied to GPS_VCC; nRESET floats, as the datasheet says.
  - The EasyEDA 3D model orientation (`pcbRotationOffset` 90 in the import) was not checked visually.
  - **Copper under U7.** The datasheet wants ground under the module. The frozen routes instead put three tented signal vias just inside the body outline (TXD, RXD, VBAT at x ≈ 43.3), a GND via, a short V3V3 L1 stub at x = 50.35, y -2.6..-1.95, and SDA/SCL/V3V3 runs on L3/L4. The vias are tented, but this is not what the datasheet asks for. Re-route them out if the module shows bottom test pads.
  - **VBAT circuit.** The datasheet's circuit is a 3 V cell straight onto VBAT. Here it is fed from always-on V3V3 through R43 1k, with C45 1 uF at the pin (3.3 V is inside the 1.5-3.6 V range).
  - Not from the documents read here, but general STM32WL and GNSS knowledge:
    - that EXTI15 (PA15) wakes the MCU from Stop2;
    - that ephemeris stays usable for a hot start for about 2-4 h.
- **Routing:** frozen (section 7). The autorouter output was converted and hand-fixed in `routes_fixes.py`. Re-routing after a placement change means re-running the freeze step, and new collisions may appear. The geometry check in `routes_freeze.py` reports them before the build.

### Check results (tsci-box, 2026-11-22, final)

Fab-output spot checks:
- Both gerber zips contain only `drill-L1-L4.drl` (through vias) and `drill_npth.drl`, so no blind vias.
- The zips' own `bom.csv` and `pick_and_place.csv` leave out the DNP parts (hub RA2/RA3 and the SH1-SH6 shield strips; node C4).


| Board | Build errors | `check shorts` | `check netlist` | `check placement` |
|---|---|---|---|---|
| hub (2026-11-23, LNA-first re-layout) | **0** | **no shorts** | 0 errors / 0 warnings | 0 errors / 0 warnings, no advisories |
| node (2026-11-23, simulation changes + U9) | **0** | **no shorts** | 0 errors / 0 warnings | 0 errors / 0 warnings, no advisories |

History:

| Stage | hub build errors / shorts | node build errors / shorts |
|---|---|---|
| first autorouted layout | 1 / 0 | 6 / 6 |
| after FLOORPLAN.md, autorouted | 11 / 6 (5 real + 1 GND-in-GND router artifact) | 6 / 1 |
| frozen routing + fixes | 0 / 0 | 0 / 0 |
| node + GNSS (U7/U8/J7, Q8/Q9), full re-autoroute, re-frozen | 0 / 0 (untouched) | 0 / 0; netlist 0/0, placement 0/0 (no advisories) |
| node 2026-11-23: SPICE P1-P4/P6 + RF P2 (U9 LDO and V3V3_BB, U4 2.85 V, mic-chain values, C46, L3), full re-autoroute, re-frozen | (not touched by this change) | before: 0 / 0, netlist 0/0, placement 0/0. Autorouted snapshot: 20 errors (expected before freezing). After: 0 / 0, netlist 0/0, placement 0/0 (no advisories) |
| hub 2026-11-23: LNA first in both stages, GCPW 0.30/0.20, full re-autoroute, re-frozen | before: 0 / 0, netlist 0/0, placement 0/0. Autorouted snapshot: 13 errors (expected before freezing). After: 0 / 0, netlist 0/0, placement 0/0 (no advisories) | (not touched by this change) |

How the last collisions and the GND artifact went away:
- **GND is no longer router-linked.** Each GND pad gets one short escape to its own via into the L2 plane, saved and replayed in a fanout phase. The router's GND trace between two escape vias inside the L2 plane is not saved, so it no longer exists.
- **Escape vias are placed automatically.** Any escape via that collided with other-net copper, sat in a pad, or came near the board edge or a hole was moved to the nearest clear spot. That was 22 on the hub and 20 on the node.
- **Signal vias in collision were nudged:** 5 on the hub, 2 on the node.
- **Hand re-paths:**
  - hub: V_LNA feed (crossed the 1090 MHz line; now under it on L4), AD8313 INLO and VPOS1-VPOS2 (round the INHI line on L3), LORA_BUSY (held off the antenna notch), U6 EN-IN (moved off L2). After the 2026-11-23 LNA-first re-route:
    - The V_LNA hand path was dropped. The router now crosses under the line on L4 by itself, and the old fixed path would have put its via on the moved L1 choke. It is replaced by a check that raises if any routed connection (V_LNA included) crosses the RF line on L1 or L2.
    - LORA_BUSY and VPOS1 now raise if their connection or the expected L4 via is missing, instead of silently skipping.
    - 18 GND escapes that the router had daisy-chained into far vias are replaced by local vias. These included U1/U2 EP and the C10/C11/C20–C22/R21 and SAW GND pads, all run to one via at (8.88, −15.27) on long L1 traces beside the RF line. The freeze step relocated 30 escape vias in all and nudged 1 signal via.
  - node: MK1 OUT+/OUT- (no via between the mic pads, no crossing). After the GNSS re-route (2026-11-22, evening):
    - CHG_STAT1 is held off H5; MIC2_AMP is held off H6;
    - U6 MODE is re-run straight to R36, with a short AGND escape; the router had passed it under U6;
    - the C4 GND escape via is moved off the C10 GND via.
    The older MIC_EN/MIC1_AMP coordinate fixes no longer matched anything after the re-route and were removed. Coordinate fixes now go through `move_pts()`, which raises if a point is not found.
  - node, after the 2026-11-23 re-route (U9 added):
    - `move_pts()` raised on both 2026-11-22 coordinate fixes, as expected. With them disabled, the freeze check flagged nothing near H6 for MIC2_AMP, so that fix was deleted.
    - CHG_STAT1 now passed H5 on L4 at y = -1.095 (0.22 mm). It gets a local jog to y = -0.95 for x -32..-28, inserted by a new `insert_after()` helper that also raises if its anchor point is missing. A full lift collided with CHG_STAT2 0.3 mm above.
    - New: MIC_EN on L3 is moved east of H6 (x 31.8 → 32.0), and GPS_TXD on L4 south of H6 (y -1.81 → -2.0).
    - MK1 VDD → C101 is re-run west of the OUT+ pad, between OUT+ and OUT-. It is port-anchored, so it survives re-routes.
    - The MK1 OUT±, U6 MODE/AGND and C4 escape fixes still applied unchanged. The freeze nudged 7 signal vias and relocated 37 GND escape vias.
    - U9 placement: at y = -1.5 the router packed the RAK3172 top pad row; the freeze reported 10 via/pad and hole violations, and moving those vias hit the I2C runs there. At y = -4 the autorouter crashed (TraceSimplificationSolver). y = +1.5 routed with only the three hole clearances above.
    - C35 (1 uF at U9 OUT) was added after the freeze, without a re-autoroute. `routes_fixes.py` hand-routes its two connections: a 0.25 mm L1 stub to the U9 OUT pad, inserted ahead of the `.U9 > .OUT` path because the replay drops a port once its own path has run, and a GND escape to its own L2 via at (1.7, 5.35). Its selectors are aliased to same-net snapshot ports, so the freeze check can look up their nets (`routes_freeze.py` was not changed). Re-checked afterwards: build 0 errors, no shorts, netlist 0/0, placement 0/0.
- **Netlist structure:**
  - op-amp/LNA nodes that several traces met at are now named nets (MICk_INP/INN/OA/INB, U1_SD/U2_SD, BOOT0);
  - the U3 VSET-VOUT, U6 AGND and MODE ties use nets instead of pin-to-pin traces;
  - the hub SMA's four GND pads are separate pins;
  - R50 (DIO2 → TXEN option) and R41 (5 V LNA option) were removed;
  - the RA2/RA3/R30 attenuator links and the node C4 (DNP) link use straight traces.

## 5a. Changes from the floorplan pass (FLOORPLAN.md)

**Hub:**
- Placement:
  - PICO_X moved to -29; the notch follows it. Holes are now at (±45, ±23).
  - E22_X = 4. C46/C45 sit at the E22 VCC pin, and U6/C44/FB1/C40 at the top edge.
  - U5 and U6 are rotated 180°, so IN faces the input cap and OUT the output cap. The RF-power block is at y ≈ 0.
- Detector and comparator:
  - AD8313 decoupling is split: C33 at VPOS1, C32 at VPOS2, C31 at INLO.
  - C34 is at Pico GP26.
  - The comparator is moved to X = -9.5, with C37 at V+ and FB3 at (-8, -6).
- Stitching:
  - In-line stitching rows at ±1.5 mm were intended, skipping C1-C4. They were never built: the keep-outs blocked every position. See section 4.
  - The fence is inside a new 0.8 mm GND shield land (SH1-SH6, x -4.2..41.6, y -21..-7). It has gaps for RF in and DET_OUT, and FL1 is inside it.
  - A via septum at x = 24.6 separates the two stages. Since 2026-11-23 it sits between FL1 and C3, at the end of stage 1 (J1-C1-U1-C2-FL1).
  - There are GND vias at each SAW ground pad.

**Node:**
- MCU and RF:
  - C1-C3 are under VDD pin 24, R2 under BOOT0, and R10/C10 and R11/C11 at the ADC pins with the capacitor at the pin.
  - R1 and J4 are in line above RF pin 12. Both segments are straight 0.5 mm traces with no vias.
  - J5/J6 are at x = 34.
- Power:
  - The charger runs along the top edge, with U5 rotated 270°, Q2 above it, Q3 beside it and a tight input-cap loop.
  - Q4/Q5/J2/J3 are rotated 180°. J2 (LTO) is on the top edge, J3 (primary) on the bottom.
  - The VBAT-sense block sits next to JP1.
  - L2 is now rotated 270°, so the TPS63802 inductor is no longer crossed.
- Mics:
  - The op-amps are rotated so stage-A inputs face the mic.
  - New C106/C206 (4.7 uF VA) and C107/C207 (1 uF VREF) at each op-amp.
  - The duplicate mic port holes are removed.
- **Analog rail:** the P-FET plus 10R/10 uF switch was replaced by U4, a **TPS7A2030 3.0 V LDO** (LCSC C963429), so buck-boost burst ripple stays out of the mics. Since 2026-11-23 U4 is a TPS7A20285 (2.85 V, C2866495), and U9 (TPS7A2033) sits between U6 and V3V3 (section 2).
  - EN = PA8, active **high** (the old switch was active low). R12 1M holds it off at reset.
- Mechanical: new mid-span holes H5 (-30, -3) and H6 (30, 0).
- **GNSS block B11 (added later):**
  - Placement (pcbX, pcbY, rotation):
    - U7 ATGM336H at (46.9, -7.0), rot 90;
    - U8 AT2659S at (55.1, -11.25);
    - L3 at (58.25, -12.2), C40 at (60.15, -12.2);
    - J7 U.FL at (62.95, -12.2), rot 270 (SIG faces west);
    - switch Q8 (38.6, -3.0) and Q9 (34.0, -6.3), with R40-R42/C46 by H6;
    - VBAT parts R43/C45 at x = 38-39.4;
    - C43/C44 under U7 pin 8.
  - The module sits between J5 and B9 and reaches into the west edge of the B9 box (x 49-52.9). R16/R17 moved 4 mm east to (54, -6) and (55.5, -6), still inside B9. C43/C44 sit on L1 over the x 41-46 end of the L3 quiet corridor.
  - J7 is on the bottom edge. FLOORPLAN N1 puts cables on the top edge, but the only free 12 mm-tall area was here. The pigtail runs up to the patch on the case's top wall.

**Not done from FLOORPLAN.md** (left for the hand-routing pass):
- Explicit power-trace widths and the L3 analog corridor. Widths and layers are as the autorouter chose them before freezing; most signals are 0.15-0.2 mm.
- U1/U2 (QPL9547) exposed-pad via pairs.
- A second 100 nF + 100 pF pair per AD8313 VPOS pin.
- The hub SPI remap to the east column of the Pico (a netlist and firmware decision).
- A node top-layer GND pour.

**Design notes from FLOORPLAN.md, still open:**
- The BQ24650's switching overhead at storm-day panel power (50-300 mW) is unmeasured.
- TLV9002 1/f noise against IM73A135 self-noise at 100 Hz should be compared before ordering.
- Firmware should blank FFT frames that contain a LoRa transmission.
- The node mounts with L4 (port side) against the enclosure wall. J1-J3/J5/J6/JP1 are through-hole, so use stand-offs or side-entry SMT connectors.

## 6. Build / view

All tscircuit commands go through tsci-box. Never run npm, npx, node, bun or tsci on the host.

```bash
# from the repo root (or just: make boards)
tsci-box build boards/hub  --pcb-png --schematic-png
tsci-box build boards/node --pcb-png --schematic-png
tsci-box run boards/hub -- check placement index.circuit.tsx
tsci-box run boards/hub -- check shorts index.circuit.tsx
tsci-box run boards/hub -- export -f gerbers -o dist/hub_gerbers.zip index.circuit.tsx
tsci-box run boards/hub -- export -f pcb-svg -o dist/hub-pcb.svg index.circuit.tsx
tsci-box run boards/hub -- export -f schematic-svg -o dist/hub-schematic.svg index.circuit.tsx
tsci-box run boards/hub -- export -f readable-netlist -o dist/hub_netlist.txt index.circuit.tsx
#   (same for node with node_* names)
python3 -I boards/bom.py   # BOM CSVs + ../sim/boards/{boards.json,*.svg}
tsci-box open boards/hub     # prints the viewer URL; the viewer shows one board at a time
# viewer: the URL that `tsci-box open` prints (localhost). Opening a board replaces whatever board was there.
```

Outputs per board are in `dist/`:
- `index/circuit.json`, `index/pcb.png`, `index/schematic.png`
- `<board>_gerbers.zip`, `<board>-pcb.svg`, `<board>-schematic.svg`, `<board>_netlist.txt`, `<board>_bom.csv`

Imported LCSC footprints live in `imports/`. They were made with `tsci-box run <dir> -- import C<lcsc>` and `TSCI_BOX_EXTRA_DOMAINS="jlcsearch.tscircuit.com kicad-mod-cache.tscircuit.com"`.

The pinAttributes in `node/imports/{BQ24650RVAR,TPS63802DLAR,TPS7A2030PDBVR}.tsx` were removed on purpose. tscircuit otherwise enforces a 1 mm "decoupling cap" trace-length rule that blocked routing.

## 7. Frozen routing (how the boards are routed)

Each board replays saved routes, so builds are deterministic and no autorouter runs. This is the usual tscircuit frozen-route pattern:

- `<board>/index.routes.json`: every signal connection as port-to-port paths, replayed by `<autoroutingphase name="frozen" pcbTracePaths=…>`.
- `<board>/index.gnd.routes.json`: one escape per GND pad (pad → short stub → via into the L2 GND plane), replayed by a `fanout` phase with `fanoutPourNetMap={{ inner1: "GND" }}`. The L1/L4 pours and the stitching vias join the rest.
- `<board>/routes_fixes.py`: the hand re-paths listed in section 5.
- `routes_freeze.py`:
  - converts an autorouted snapshot into the two JSON files and applies `routes_fixes.py`;
  - moves GND escape vias and nudges signal vias out of collisions;
  - runs its own copper check (via/wire/pad/edge/hole clearances, 0.1 mm), exiting 1 if anything fails.
- `const FREEZE = true` at the top of each `index.circuit.tsx` selects the frozen routes. `false` autoroutes from scratch; the hub then also adds a router cutout over the antenna notch.

To re-route after moving parts:

```bash
# with tsci-box on PATH; run from the repo root
B=hub   # or node
cd boards/$B
sed -i 's/^const FREEZE = true$/const FREEZE = false/' index.circuit.tsx
tsci-box build .                                # autoroute
cp dist/index/circuit.json dist/routed_snapshot.json
python3 -I ../routes_freeze.py $B               # convert + fixes + check (must print no "DRC" lines)
sed -i 's/^const FREEZE = false$/const FREEZE = true/' index.circuit.tsx
tsci-box build . --pcb-png --schematic-png      # must report errors=0
tsci-box run . -- check shorts index.circuit.tsx
tsci-box run . -- check netlist index.circuit.tsx
tsci-box run . -- check placement index.circuit.tsx
```

Some hand fixes in `routes_fixes.py` match the snapshot's exact coordinates (hub: LORA_BUSY; node: MIC_EN and GPS_TXD via `move_pts()`, and the CHG_STAT1 jog via `insert_after()`, both of which raise when a point is missing). Since 2026-11-23 the hub fixes fail loudly too:
- `route_of()` raises if a connection is missing;
- LORA_BUSY asserts that its last via is the expected L4 one east of the notch;
- a check raises if any routed connection crosses the RF line on L1 or L2.

The hub's long-GND-escape replacement is generic, and its count is printed.

`routes_freeze.py` fix (2026-11-22): the T-junction split looped forever when two router points 1 µm apart lay on each other's segment (it happened on V3V3 in the GNSS re-route). Points within 5 µm of a segment end are now not split on. The hub was not re-frozen, so its outputs are unchanged. The check in `routes_freeze.py` and the build then show whatever still needs fixing.

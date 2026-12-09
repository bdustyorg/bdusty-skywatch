# Setting up a node with a phone or computer

This covers the solar node only. It is a design proposal: neither the firmware nor the
setup web pages exist yet.

## What setup has to achieve

| Need | Why | Who supplies it |
|---|---|---|
| Firmware on the RAK3172 | Nodes ship blank | Computer, once, on the bench |
| Node ID and network key | So the hub accepts its packets and nobody else's | Computer, on the bench |
| **Node position, to about 5 m** | The hub's fit solves for the aircraft's position relative to the nodes. A 20 m error in node position becomes a much larger error at the aircraft. | **The node's own GPS** (ATGM336H-class), averaged over the first hours. The phone fix is a cross-check. |
| Shared clock across nodes | Timing sound arrival between nodes and between a node's two mics | GPS timing pulse, re-synced about hourly |
| Mic height above ground | Ground-reflection model (DESIGN.md §2) | Phone, typed in |
| Proof the hub can hear it | LoRa margin is thin (2–4 dB in the sim) | Phone shows it live; the node blinks if the phone has no signal |
| Mic gain calibration | Mic sensitivity varies by ±3 dB | Nobody: the hub calibrates each node from ADS-B aircraft during the first few days |

The design rule is that **the node needs no phone radio link**: no Bluetooth, no Wi-Fi
and no app. The RAK3172 has no Bluetooth, and adding radios costs power. Everything the
phone does is done through the **hub's web page**.

## Step 1: bench provisioning (computer, about 2 minutes per node)

You need Chrome or Edge on any computer, plus a 3.3 V USB-serial cable (FTDI-style)
on **J6** (3V3, TX, RX, BOOT0, GND).

1. Open `https://<hub>/provision` and click **Connect**. The page uses Web Serial, so
   there is nothing to install.
2. The page holds BOOT0 high and resets the module. It then flashes the firmware through
   the STM32's built-in UART bootloader, in the browser, so no ST-Link and no toolchain
   are needed. J5 (SWD) stays available for debugging.
3. The page writes the configuration: node ID, network key, hub ID, region (US915),
   SF/BW, and packet and heartbeat intervals.
4. The self-test runs for about 20 s, and the page shows a pass or fail for each line:
   - battery voltage
   - temperature
   - the noise floor of both mics; snap your fingers near each port to check the
     left/right channels are not swapped
   - charger status
   - one radio exchange with the hub, showing RSSI/SNR
5. The page prints a **QR label**, for example `skywatch:n07:ab12…`, to stick inside the
   lid and on the outside of the case. The hub records the node as *provisioned, not
   placed*.

The battery stays unplugged after provisioning. The JST J2 plug is the shipping
disconnect.

## Step 2: field install (phone, about 5 minutes per node)

On any phone, iPhone or Android, open `https://<hub>/install` in the browser. It is an
installable page that also works offline, so it can be loaded at home before heading out
of signal.

1. **Scan the QR** label on the case.
2. **Mount the case** on the post, with the panel facing south and the mic ports at the
   bottom facing down. Enter the mic height above ground. The page suggests 1.5 m.
   **Which way the hub lies decides the pole height** (from the openEMS antenna study). The steel pole behind the whip shadows the north by about 4–5 dB and reflects toward the south by about +1.4 dB. If the hub is **north** of the node, mount the node at the pole top, with the pole ending at or below the top of the case. If the hub is **south**, leave the pole running above the case. The install page shows the bearing to the hub.
3. **Plug in the battery** (J2) and close the lid. The node powers up in *install mode*:
   it sends a beacon every 10 s for 15 minutes, then drops to normal reporting.
4. **Hold the phone at the case** and tap **Record install**.
   - The page saves the phone's GPS fix as a rough cross-check, plus a photo, the compass direction the panel faces and a note.
   - The node's own GPS gives the real position. It averages fixes over the first few hours in install mode, and the page shows the result once the hub has it.
   - If the two positions differ by more than about 30 m, the page flags it. That usually means a wrong QR label or a GPS antenna with no sky view.
5. **Link check:**
   - **The phone has signal:** the page sends the record to the hub and shows the
     node's install beacons arriving, with RSSI/SNR, battery voltage and the solar
     charger state. Green means at least 6 dB of margin.
   - **No signal:** the record waits in the phone and uploads later. The node's LED shows
     the link instead, because the hub acknowledges install beacons:
     - **1 blink:** the hub heard it with good margin.
     - **2 blinks:** weak margin.
     - **Fast flicker:** no acknowledgement.
6. Back in coverage, the hub's map shows the node as *placed, uncalibrated*. During the
   following days, each ADS-B aircraft that passes adds to the node's gain calibration
   (the sim's per-node calibration). The node turns *calibrated* after about 20 good
   matches.

**Checking on a node later:** pass a magnet over the marked spot on the case. The node
wakes, blinks its link code and sends a status packet that appears on the phone page.
Nothing needs to be opened.

## Board changes this needs

The current node board has **no LED and no button**. To support the setup above:

| Add | Part | Cost | Where |
|---|---|---|---|
| Status LED | Red 0603 behind a light pipe or a clear spot in the lid; a 2 ms pulse uses almost no power | ~$0.05 | Near M1 |
| Magnet wake | Reed switch or a low-power Hall switch, e.g. a DRV5032-class part at about 1 µA (**[verify]**), on a spare GPIO with EXTI wake. Works through a sealed lid. | ~$0.50 | Under the "tap magnet here" mark |
| Optional: NFC tag | An ST25DV-class tag on the existing I2C bus. A tap reads the node's ID and status with no power. Android Chrome can read it in the web page (Web NFC); iPhone would need an app, which is why QR is the main method. | ~$0.60 + a 25 x 15 mm antenna clear of the ground plane | Not now |

The firmware also needs install mode (fast beacons for 15 minutes after power-up) and
hub acknowledgements for install beacons. Normal reports stay uplink-only.

## Why not the alternatives

- **Bluetooth module or USB-C on the node:** this costs power and adds another opening
  in the case. Configuration happens once, on the bench.
- **GPS on the node: now chosen.** A fix draws about 20–30 mA, but only a few times a day plus an hourly time sync. It removes the manual position step and gives every node the same clock.
- **A phone app:** a web page served by the hub works on both platforms, and there is
  nothing to keep updated in app stores.

## Parts the simulations specified

- **GNSS patch:** a 25 × 25 × 4 mm L1 ceramic patch tuned to 1575 MHz *on a 50 × 50 mm
  ground under a 3 mm PC/ASA lid*. Measured on the vendor's usual 70 mm ground, that is
  a centre about 1602–1608 MHz. Mount it on a 50 × 50 mm metal plate inside the top
  wall. Check C/N0 on the first built node; the model's frequency is uncertain by
  ±5 MHz.
- **GNSS pigtail:** keep it as short as the case allows. 100 mm costs about 0.25 dB of
  C/N0 more than 50 mm. In this case layout it is about 150–180 mm long, because the
  board sits at the bottom.
- **Whip:** a ½-wave sleeve-dipole "rubber duck", about 195 mm long. Don't use a ¼-wave
  whip: it detunes on this case.

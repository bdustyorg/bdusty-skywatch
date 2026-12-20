# bdusty-skywatch

**Experimental.** Solar acoustic sensor nodes, plus an ADS-B hub, for finding aircraft
by sound, including aircraft that broadcast no ADS-B. Part of the bdusty family of
field-sensor projects ([`bdusty`](https://github.com/bdustyorg/bdusty) is the mesh CLI and
base station). Nodes report to the hub over a **custom LoRa link** (fixed
packets, slotted, one hop), not MeshCore; nothing here talks to a bdusty mesh yet.

Everything is a design study: the boards are routed but have never been fabricated,
the firmware does not exist, and every result below comes from simulation.

## Layout

| Path | What |
|---|---|
| `DESIGN.md` | System design: why amplitude alone is not enough, tone/Doppler fitting, node power, LoRa budget, coverage, staged plan, risks. Numbers marked **[verify]** are from memory. |
| `SETUP.md` | Node setup proposal: bench provisioning from a computer (Web Serial), field install from a phone through the hub's web page. |
| `boards/` | tscircuit projects `hub` (Pico 2 W + 1090 MHz front end + SX1262) and `node` (RAK3172 + 2 mics + solar/LTO + GNSS). Frozen, replayed routes. See `boards/README.md` and `boards/FLOORPLAN.md`. |
| `cad/src/node_case.py` | Node enclosure concept (build123d via cadgen): `make cad` writes `cad/STEP/` and `cad/GLB/` (not tracked). |
| `sim/` | Web simulator, static files, no build step. `sim/engine.js` is a pure module that also runs under node. |
| `sim/sites/example/` | The bundled site: a fictional "Example Valley" origin, hub position and airports (`site.json`) and one synthetic day of traffic. |
| `sim-circuit/` | Circuit (ngspice), RF (numpy/scikit-rf, openEMS) and antenna (openEMS) studies, each with `REPORT.md`, `results.json`, `story.json` and plots. Walkthrough: `sim/simulations.html`. |
| `tools/synth_tracks.py` | Writes the synthetic example day (deterministic, fake identifiers). |
| `tools/extract_tracks.py` | Turns your own dump1090 SBS recordings into a site's track files. |
| `tools/run_sim.mjs` | Headless engine run: `node tools/run_sim.mjs [day] [startHH] [hours] [site=NAME] [param=value ...]`. |
| `tools/rtl_index_by_serial.py` | Looks up an RTL-SDR's librtlsdr index from its USB serial (for dump1090 start scripts). |
| `uat/uat_logger.py` | 978 MHz UAT logger (RTL-SDR -> dump978 -> daily gzip files). |
| `deploy/skywatch-sim.service` | Optional user unit template that serves the simulator on 127.0.0.1. Nothing installs it. |
| `tests/` | Unit tests (`make test`). |

## Quick start

    make test                 # python unit tests + node engine smoke test
    make sim                  # regenerate the example day, run the engine headless for 4 h
    make serve                # http://127.0.0.1:18121/sim/   (PORT=... to change)

URL options: `?site=NAME&t=10:30&speed=60&play=1&hide=50&zoom=0.03&warm=3600`.
`warm` simulates that many seconds before the first draw. Tabs: `#boards`, `#about`.
The simulations walkthrough is `/sim/simulations.html`.

## Sites: example and your own

A site is a directory `sim/sites/<name>/` with:

- `site.json`: `name`, `origin` (`lat`, `lon`, `ground_m`, optional `name`),
  `hub` (`x`, `y` in metres east/north of the origin), `airports` (`name`, `x`, `y`),
  optional `runway_deg` (for `synth_tracks.py`) and optional `basemap`
  (`image`, `zoom`, `tx0`, `ty0`, `w`, `h`: a Web-Mercator tile mosaic).
- `data/index.json` and `data/<day>.json`: tracks, in metres from the origin.

Only `sim/sites/example/` is tracked. Every other site directory is git-ignored,
because a real origin, real tracks or a map tile pins down where the receiver is.
To use your own recordings:

1. Make a site directory outside the repo with a `site.json` for your area.
2. Link it in: `ln -s /path/to/my-site sim/sites/local`.
3. Extract days from your SBS archive (one `sbs-YYYY-MM-DD.csv.gz` per day of
   dump1090 port 30003 output):

       python3 tools/extract_tracks.py --archive /path/to/sbs-archive \
           [--faa-db faa.sqlite] --site sim/sites/local 2026-08-06 2026-08-12

   `--faa-db` is optional (an SQLite table `aircraft(hex, n_number, mfr, model,
   aircraft_type, engine_type)` built from the FAA releasable aircraft database);
   without it every aircraft is classed "unknown".
4. Open `/sim/?site=local`, or run `node tools/run_sim.mjs "" 8 4 site=local`.

## What the simulator shows

These numbers come from the simulator's assumptions; nothing has been measured.

**Example site** (synthetic day, 08:00-12:00, 3 x 3 grid at 1.75 km, two scripted dark
aircraft, default parameters; `make sim`): median position error helicopter about
160 m, piston about 140 m, turboprop about 125 m, jet about 230 m; 41 of 57 windows with
a dark aircraft heard were located; 9 true and 23 false dark-aircraft alarms; LoRa
collisions lose about 10 % of packets.

**A recorded day** at a small mountain airport (real tracks, kept out of the repo), same
grid, hub about 18 km away:

- Calm (2 m/s), dual mic: median position error helicopter about 190 m, piston about
  280 m, jet about 550 m; 32 of 47 dark-aircraft windows located; about 3 false
  dark-aircraft alarms per hour.
- Wind 7 m/s: detection collapses with dual mics; with a single mic almost nothing is
  heard.
- LoRa from the hub to the grid: margin only 2-4 dB with 25 dB of assumed terrain loss,
  so a relay or a closer hub is likely needed.

The first real experiment (DESIGN.md, stage 0) is recording raw audio next to an ADS-B
receiver, to replace the assumed source and noise levels with measured ones.

## Boards

Both boards build in tscircuit with 0 errors, no shorts and clean netlist/placement
checks (`make boards`). Neither has been fabricated, powered or measured, so both are
**concept designs**: "fab-ready" only means tscircuit's design rules pass. They also
do not yet pass the copper connectivity check (`split 0`): GND reaches the plane only
through vias, so they are concept-only and not to be ordered. Board images for the
simulator's Boards tab are build output: `make board-assets` exports them.

## Circuit, RF and antenna simulations

`make sim-image` builds the `skywatch-sim` container (Debian, ngspice, openEMS,
scikit-rf; needs network once). `sim-circuit/run.sh <cmd>` runs a command in it with
the repo at `/work` and no network. `make spice` re-runs the SPICE studies; it first
needs TI's TLV9002 model, which is not redistributed here
(`sim-circuit/spice/make_tlv9002_ng.py` explains where to get it and converts it).
`sim-circuit/spice/energy.py` runs on any Python with numpy and matplotlib; set
`LAT_DEG` for your own latitude.

## Data not in the repo

Kept out because it is large, regenerable, third-party or location-specific:

| What | How to get it back |
|---|---|
| Recorded ADS-B tracks, a real site origin, basemap | Your own recorder + `tools/extract_tracks.py` (above) |
| `sim-circuit/antenna/runs/` (openEMS raw runs) | `sim-circuit/antenna/batch.sh <threads> <case> ...` (container) |
| `sim-circuit/rf/em_sims/` (openEMS raw runs) | `sim-circuit/rf/em_queue.sh` inside the container |
| `sim-circuit/spice/gnss_turnon_waves.json` | `make spice` (written by `gnss.py`) |
| `sim-circuit/models/` (datasheet PDFs and text) | The vendors' datasheets; the reports cite figure numbers |
| `sim-circuit/spice/TLV9002_ng.lib` | TI's model + `make_tlv9002_ng.py` |
| `uat/dump978/`, `uat/rtl-sdr-blog/` | See "UAT logger" |
| Board `dist/`, BOM CSVs, gerbers, SVGs | `make boards`, `make board-assets`, `tsci-box run boards/<b> -- export ...` |

## UAT logger

`uat/uat_logger.py --serial <rtl-serial> [--outdir uat-data]` expects two local builds
next to it (not vendored; the commits are the versions it was used with):

    git clone https://github.com/mutability/dump978 uat/dump978            # c7c4ad2f953692eadc5702aa8f059ea93fba2934
    make -C uat/dump978
    git clone https://github.com/rtlsdrblog/rtl-sdr-blog uat/rtl-sdr-blog   # aed0ea19f3a273370a13c9009b96313c75d54c7b
    cmake -S uat/rtl-sdr-blog -B uat/rtl-sdr-blog/build && make -C uat/rtl-sdr-blog/build

## Before you push

Host git hooks are off in this repo (tscircuit sandbox guard), so run `make privacy`
by hand before every push. See `AGENTS.md`.

## Licence

MIT, see `LICENSE`. Datasheets and vendor models are not included.

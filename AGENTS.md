# bdusty-skywatch: notes for agents

Experimental acoustic aircraft-locating network: solar sensor nodes, an ADS-B hub,
a web simulator and circuit/RF/antenna studies. Read `README.md` first, then
`DESIGN.md` for the why and `boards/README.md` before touching a board.

## Rules

1. **Boards build only through `tsci-box`** (or a plain `tsci` install on a machine
   without the sandbox). On a machine with the tsci-box guard, host
   `npm`/`npx`/`node`/`bun`/`tsci` in a board dir are refused, and even plain
   commands run with a board dir as the working directory can be refused: run helper
   scripts (`boards/bom.py`, `boards/routes_freeze.py`) by path from the repo root and
   edit files with your editor tools. Board dirs: `boards/hub/`, `boards/node/`.
   Moving a part invalidates the frozen routes: follow `boards/README.md` section 7.
2. **`make privacy` is the pre-push check.** The tsci guard disables host git hooks
   in board repos (`git -c core.hooksPath=/dev/null ...`), so no pre-push hook runs
   here. Run `make privacy` by hand before every push and fix every hit; a justified
   exception goes in `tools/privacy_allow.txt`, one per line with its reason.
3. **No location data.** Only the fictional example site (`sim/sites/example/`,
   40.0°N "Example Valley", synthetic tracks) is tracked. Never commit recorded ADS-B
   tracks, a real site origin, airport codes or runways near a real receiver, a
   basemap, or coordinates in tests or configs: they pin down where the receiver is.
   Real sites live outside the repo and are linked in as `sim/sites/<name>`
   (git-ignored). Location-dependent maths takes the latitude from one config value
   (`site.json`, `energy.py` `LAT_DEG`), not constants spread through the code.
4. **No identifying details** in files or commit messages: no people's names, host
   names, tailnet or LAN addresses, device serials (use `<serial>`), real node names,
   or absolute machine paths. Write instructions with repo-relative paths.
5. **Never commit build output, downloads or third-party files**: board `dist/` and
   `.tscircuit/`, CAD exports, openEMS raw runs, datasheets, TI's TLV9002 model,
   dump978/rtl-sdr-blog checkouts. `.gitignore` covers them; README "Data not in the
   repo" says how to get each back.
6. **Servers bind 127.0.0.1 only** (`make serve`, default port 18121).
7. Never open a serial port or an SDR from tests or scripts you run unattended
   (`uat/`, `tools/rtl_index_by_serial.py` are for the owner's receiver).

## Verifying a change

- `make test`: python unit tests (numpy parts skip without numpy) and the node engine
  smoke test. `tests/test_tracks.py` checks the example day regenerates
  byte-identically; if you change `tools/synth_tracks.py` or the example `site.json`,
  run `make sim` and commit the new day.
- Web sim: `make serve`, open `/sim/` and `/sim/simulations.html`.
- Boards: `make boards` must report `errors=0`, netlist and placement `Errors: 0`, and
  no shorts. A copper connectivity checker that ignores pours does NOT report a clean
  result yet: GND is split on both boards, because GND pads reach copper only through
  escape vias into the inner-layer plane (no port-to-port GND wiring), and four RF nets
  on the node (LoRa feed, GNSS LNA chain) show as split because their straight-line
  traces end exactly on the pad edge (measured copper overlap 0.19-0.25 mm, so the
  copper does connect). Both are open items, unchanged from the original builds.
- Energy model: `sim-circuit/spice/energy.py` then `make_results.py`, and keep
  `REPORT.md`/`story.json` numbers in step (`tests/test_models.py` checks the latitude
  and clear-day figure).
- SPICE/openEMS: `make sim-image` once, then `make spice` or `sim-circuit/run.sh ...`.

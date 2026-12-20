# bdusty-skywatch. Boards build only through tsci-box (or a plain tsci install);
# circuit/RF/antenna simulations run in the skywatch-sim container.

PYTHON ?= python3
NODE ?= node
TSCI_BOX ?= tsci-box
PORT ?= 18121
SITE ?= example
SIM_HOURS ?= 4
CADGEN_VERSION ?= 0.7.26
CADGEN = uvx --no-config --managed-python --python 3.13 --from cadgen==$(CADGEN_VERSION) python
BOARDS := hub node

.PHONY: help test sim serve privacy boards board-assets sim-image spice cad

help:
	@echo "make test          python unit tests (numpy parts skip without numpy) + node engine test"
	@echo "make sim           regenerate the synthetic example day and run the engine headless"
	@echo "make serve         serve the web sim on http://127.0.0.1:$(PORT)/sim/ (?site=local for yours)"
	@echo "make privacy       privacy scan (required before every push)"
	@echo "make boards        build hub and node with tsci-box and run the tscircuit checks"
	@echo "make board-assets  export board SVGs, BOM CSVs and sim/boards/boards.json"
	@echo "make sim-image     build the skywatch-sim container (ngspice + openEMS)"
	@echo "make spice         re-run the circuit simulations in the container"
	@echo "make cad           build the node enclosure concept with cadgen $(CADGEN_VERSION)"

test:
	$(PYTHON) -m unittest discover -s tests
	$(NODE) --test tests/engine.test.mjs

sim:
	$(PYTHON) tools/synth_tracks.py
	$(NODE) tools/run_sim.mjs "" 8 $(SIM_HOURS) site=$(SITE)

serve:
	@echo "http://127.0.0.1:$(PORT)/sim/?site=$(SITE)"
	$(PYTHON) -m http.server $(PORT) --bind 127.0.0.1

# Host git hooks are disabled in board repos (tsci guard), so this is the
# pre-push check: run it by hand before every push.
privacy:
	$(PYTHON) tools/privacy_check.py .

boards:
	for b in $(BOARDS); do \
	  $(TSCI_BOX) build boards/$$b && \
	  $(TSCI_BOX) run boards/$$b -- check netlist index.circuit.tsx && \
	  $(TSCI_BOX) run boards/$$b -- check placement index.circuit.tsx && \
	  $(TSCI_BOX) run boards/$$b -- check shorts index.circuit.tsx || exit 1; \
	done

board-assets: boards
	for b in $(BOARDS); do \
	  $(TSCI_BOX) run boards/$$b -- export -f pcb-svg -o dist/$$b-pcb.svg index.circuit.tsx && \
	  $(TSCI_BOX) run boards/$$b -- export -f schematic-svg -o dist/$$b-schematic.svg index.circuit.tsx || exit 1; \
	done
	$(PYTHON) -I boards/bom.py

sim-image:
	podman build -t skywatch-sim:latest -f sim-circuit/Containerfile sim-circuit

# Needs TI's TLV9002 model converted once: see sim-circuit/spice/make_tlv9002_ng.py
spice:
	@test -f sim-circuit/spice/TLV9002_ng.lib || { echo "missing sim-circuit/spice/TLV9002_ng.lib: run sim-circuit/spice/make_tlv9002_ng.py"; exit 2; }
	sim-circuit/run.sh sh -c "cd sim-circuit/spice && python3 micchain.py && python3 montecarlo.py && python3 mc_p4.py && python3 ripple_ac.py && python3 ripple.py && python3 gnss.py && python3 energy.py && python3 plots_mic.py && python3 make_results.py"

cad:
	cd cad/src && $(CADGEN) node_case.py

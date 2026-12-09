#!/bin/sh
# run ngspice in the container with PSpice compatibility (TI models)
exec "$(dirname "$0")/../run.sh" sh -c "cd /work/sim-circuit/spice && SPICE_ASCIIRAWFILE=1 ngspice -b $*"

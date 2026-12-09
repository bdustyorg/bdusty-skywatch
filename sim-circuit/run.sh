#!/bin/sh
# Usage: sim-circuit/run.sh <command...>
# Runs in the skywatch-sim container (build it first: make sim-image) with the
# repo root mounted at /work and no network.
ROOT=$(cd "$(dirname "$0")/.." && pwd)
exec podman run --rm -i --network=none -v "$ROOT":/work -w /work skywatch-sim:latest "$@"

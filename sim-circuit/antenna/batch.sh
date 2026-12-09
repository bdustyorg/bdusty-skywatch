#!/bin/sh
# Usage: batch.sh <threads> <case> [<case> ...]   (sequential; logs in runs/<case>.log)
# Same image and mounts as sim-circuit/run.sh, plus NTHREADS.
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
T=$1; shift
mkdir -p "$ROOT/sim-circuit/antenna/runs"
for c in "$@"; do
  podman run --rm -i --network=none -e NTHREADS=$T -v "$ROOT":/work -w /work skywatch-sim:latest \
    python3 /work/sim-circuit/antenna/antsim.py "$c" > "$ROOT/sim-circuit/antenna/runs/$c.log" 2>&1
  grep -E "^\[$c\] (done|FAILED)" "$ROOT/sim-circuit/antenna/runs/$c.log" | cut -c1-160
done

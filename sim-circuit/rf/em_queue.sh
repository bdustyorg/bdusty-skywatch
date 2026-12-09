#!/bin/sh
# runs inside the container, sequentially (12 threads each)
cd /work/sim-circuit/rf
for a in "hub_launch as_built" "hub_launch l2void" "node_lora as_built"; do
  echo "=== board $a"; python3 em_board.py $a 2>&1 | tail -6
done
echo QUEUE_DONE

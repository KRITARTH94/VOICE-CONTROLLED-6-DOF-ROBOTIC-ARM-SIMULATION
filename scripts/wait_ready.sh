#!/usr/bin/env bash
# Waits until the arm started by scripts/sim.sh can take commands.
cd "$(dirname "$0")/.."
for _ in $(seq 120); do
  grep -q "Ready to move" logs/sim.log 2>/dev/null && exit 0
  sleep 1
done
echo "The simulation did not get ready in 2 minutes. See logs/sim.log." >&2
exit 1

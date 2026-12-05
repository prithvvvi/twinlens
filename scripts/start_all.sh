#!/usr/bin/env bash
# Starts every TwinLens program in the right order. Ctrl+C here stops them all.
#
#   scripts/start_all.sh live                        phones + Uno (the real demo)
#   scripts/start_all.sh sim                         simulator instead of Lens 2, Uno plugged in
#   scripts/start_all.sh sim-only                    simulator, no Uno (Python copy of its rules)
#   scripts/start_all.sh replay FLOW.mp4 ENF.mp4     recorded clips instead of the phones
#
# Output from each program goes to logs/<name>.log

cd "$(dirname "$0")/.." || exit 1
if [ -f .venv/bin/activate ]; then
  source .venv/bin/activate
fi
mkdir -p logs
MODE=${1:-live}
pids=()

stop_all() {
  echo
  echo "Stopping everything..."
  for p in "${pids[@]}"; do kill "$p" 2>/dev/null; done
}
trap stop_all EXIT INT TERM

echo "Starting the hub..."
python -m hub.server > logs/hub.log 2>&1 &
pids+=($!)
for _ in $(seq 1 30); do
  curl -s http://127.0.0.1:8000/api/state > /dev/null && break
  sleep 0.5
done

CONTROLLER_ARGS=""
if [ "$MODE" = "sim-only" ]; then CONTROLLER_ARGS="--no-arduino"; fi
echo "Starting the controller $CONTROLLER_ARGS..."
python -m controller.controller $CONTROLLER_ARGS > logs/controller.log 2>&1 &
pids+=($!)

case "$MODE" in
  live)
    echo "Starting Lens 2 (flow) and Lens 1 (enforcement)..."
    python -m flow.queue_service > logs/flow.log 2>&1 &
    pids+=($!)
    python -m enforcement.enforcement_service > logs/enforcement.log 2>&1 &
    pids+=($!)
    ;;
  replay)
    if [ -z "$2" ] || [ -z "$3" ]; then
      echo "Usage: scripts/start_all.sh replay recordings/flow_x.mp4 recordings/enforcement_x.mp4"
      exit 1
    fi
    python -m flow.queue_service --source "$2" > logs/flow.log 2>&1 &
    pids+=($!)
    python -m enforcement.enforcement_service --source "$3" > logs/enforcement.log 2>&1 &
    pids+=($!)
    ;;
  sim|sim-only)
    echo "Starting the simulator..."
    python -m sim.simulator > logs/simulator.log 2>&1 &
    pids+=($!)
    ;;
  *)
    echo "Unknown mode $MODE (use live, sim, sim-only or replay)"
    exit 1
    ;;
esac

sleep 2
if command -v open > /dev/null; then open http://127.0.0.1:8000; fi
echo "Running in $MODE mode. Dashboard: http://127.0.0.1:8000"
echo "If a window doesn't appear, check logs/. Press Ctrl+C here to stop everything."
wait

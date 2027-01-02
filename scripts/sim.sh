#!/usr/bin/env bash
# Runs a launch file in the background, one at a time.
#   scripts/sim.sh start [package file] [args]   default: voice_arm arm.launch.py gui:=false
#   scripts/sim.sh stop
cd "$(dirname "$0")/.."
pid_file=logs/sim.pid
mkdir -p logs

stop() {
  [ -f "$pid_file" ] || return 0
  local group; group=$(cat "$pid_file")
  # The launch runs in its own process group, so only processes started here are stopped.
  for signal in INT TERM KILL; do
    kill -"$signal" -- "-$group" 2>/dev/null || break
    for _ in $(seq 20); do kill -0 -- "-$group" 2>/dev/null || break; sleep 0.25; done
  done
  rm -f "$pid_file"
}

case "$1" in
  start)
    shift
    stop
    if pgrep -x gz-sim-main >/dev/null; then
      echo "A Gazebo server that this script did not start is running (pid $(pgrep -x gz-sim-main | xargs)). Close it first." >&2
      exit 1
    fi
    [ $# -gt 0 ] || set -- voice_arm arm.launch.py gui:=false
    source env.sh
    # Programs that were killed leave shared memory behind, and then messages of the next start can get lost.
    # This removes only what no running program uses.
    fastdds shm clean > logs/shm_clean.log 2>&1 || true
    setsid ros2 launch "$@" > logs/sim.log 2>&1 &
    echo $! > "$pid_file"
    echo "started ros2 launch $* (log: logs/sim.log)" ;;
  stop) stop; echo "stopped" ;;
  *) echo "usage: $0 start|stop" >&2; exit 2 ;;
esac

#!/usr/bin/env bash
# Starts everything: the simulated arm, motion, learning and voice control.
#   ./run_demo.sh                 with the Gazebo window and the microphone; you can always type too
#   ./run_demo.sh --no-mic        typed commands only
#   ./run_demo.sh --headless      without the Gazebo window (faster)
#   ./run_demo.sh --scripted      play the 3 minute demo by itself, no microphone needed
#   ./run_demo.sh --live-test     say 20 sentences and get a score
#   ./run_demo.sh --rviz          also open RViz, for teaching with the drag handle
#   ./run_demo.sh --quiet         no spoken replies
# Leave with Ctrl+C.
cd "$(dirname "$0")"
gui=true rviz=false scripted=false live_test=false voice=()
for option in "$@"; do
  case "$option" in
    --headless) gui=false ;;
    --rviz) rviz=true ;;
    --scripted) scripted=true ;;
    --live-test) live_test=true ;;
    --no-mic | --quiet) voice+=("$option") ;;
    *) sed -n '2,10p' "$0" | cut -c3-; exit 2 ;;
  esac
done
[ -f install/setup.bash ] || { echo "Build it first: see README.md" >&2; exit 1; }
source env.sh

trap 'echo "Closing the simulation..."; scripts/sim.sh stop > /dev/null' EXIT
trap 'exit 130' INT TERM
if $scripted; then
  # An own, empty skills folder: the demo is the same every time and leaves your skills alone.
  export VOICE_ARM_SKILLS="$PWD/logs/demo_skills"
  rm -rf "$VOICE_ARM_SKILLS"
fi
echo "Starting the simulation. This takes about 20 seconds."
scripts/sim.sh start voice_arm arm.launch.py gui:=$gui rviz:=$rviz || exit 1
scripts/wait_ready.sh || exit 1

if $scripted; then
  quiet=(); [[ " ${voice[*]} " == *" --quiet "* ]] && quiet=(--quiet)
  python demo/scripted_demo.py "${quiet[@]}"
elif $live_test; then
  python checks/live_microphone.py "${voice[@]}"
else
  echo 'Try: "go home", "laal cube uthao", "beech mein rakho", "move left ten centimetres", "deewar lagao".'
  ros2 run voice_arm voice_node "${voice[@]}"
fi

#!/usr/bin/env bash
# Runs every check and writes results/summary.md. Takes about an hour.
#   scripts/run_checks.sh            all of them
#   scripts/run_checks.sh offline    only those that need no simulation (1 minute)
#   scripts/run_checks.sh sim        only those with the simulation
#   scripts/run_checks.sh demo       both scripted demos without window, 3 times in a row
cd "$(dirname "$0")/.."
source env.sh
mkdir -p logs results/checks
failed=0

run() {   # run <name> <command...>: show only the results, keep everything in logs/
  local name=$1; shift
  if "$@" > "logs/$name.log" 2>&1; then echo "ok      $name"; else echo "FAILED  $name (logs/$name.log)"; return 1; fi
}

tests() {
  run tests scripts/run_tests.sh -rA; local code=$?
  local line; line=$(tail -1 logs/tests.log)
  printf 'check,result,measured\nunit tests,%s,"%s"\n' "$([ $code = 0 ] && echo PASS || echo FAIL)" "$line" \
    > results/checks/tests.csv
  return $code
}

if [ "$1" = demo ]; then
  echo 'check,result,measured' > results/checks/demo.csv
  for kind in "basics:scripted demo" "scripted:demo with free sentences"; do
    good=0
    for i in 1 2 3; do
      run "demo_${kind%%:*}_$i" ./run_demo.sh --headless --no-mic --"${kind%%:*}" && good=$((good + 1))
      grep "steps right" "logs/demo_${kind%%:*}_$i.log"
    done
    printf '%s 3 times,%s,%s of 3 runs without a failure\n' "${kind#*:}" \
      "$([ $good = 3 ] && echo PASS || echo FAIL)" "$good" >> results/checks/demo.csv
    [ $good = 3 ] || failed=1
  done
  python scripts/make_summary.py
  exit $failed
fi

if [ "$1" != sim ]; then                    # independent of each other, so all at once
  jobs=()
  tests & jobs+=($!)
  run check_speech python checks/check_speech.py & jobs+=($!)
  run check_understanding python checks/check_understanding.py & jobs+=($!)
  run learning_curves python checks/learning_curves.py & jobs+=($!)
  for job in "${jobs[@]}"; do wait "$job" || failed=1; done
  run check_learning_over_time python checks/check_learning_over_time.py || failed=1
  # The exact collision check needs the training packages, the language model its file of 1.3 GB.
  python -c 'import torch, fcl' 2> /dev/null && { run check_path_net python checks/check_path_net.py || failed=1; }
  [ -f models/qwen3.5-2b/model.gguf ] && { run check_free_speech python checks/check_free_speech.py || failed=1; }
  run check_unrelated_speech python checks/check_unrelated_speech.py || failed=1
  run check_stop_words python checks/check_stop_words.py || failed=1      # by itself: it uses six cores
fi

if [ "$1" != offline ]; then                # one after another: there is only one simulated arm
  trap 'scripts/sim.sh stop > /dev/null' EXIT
  scripts/sim.sh start voice_arm_sim sim.launch.py gui:=false > /dev/null && sleep 20
  run check_simulation python checks/check_simulation.py || failed=1
  # The checks start their own skill node, so that your skills stay untouched.
  scripts/sim.sh start voice_arm arm.launch.py gui:=false skills:=false > /dev/null
  scripts/wait_ready.sh || exit 1
  for name in check_motion_accuracy check_pick_and_stop check_voice_robot check_learning check_voice_learning \
              check_obstacle check_live_voice; do
    sleep 3
    run "$name" python "checks/$name.py" || failed=1
  done
  for name in check_table_tasks check_adapt check_path_gazebo; do sleep 3; run "$name" python "checks/$name.py" || failed=1; done
  for what in side front cube; do run "check_push_$what" python checks/check_push.py "$what" || failed=1; done
  [ -f models/qwen3.5-2b/model.gguf ] && { run check_llm_live python checks/check_llm_live.py || failed=1; }
  for part in shapes walls; do run "check_new_actions_$part" python checks/check_new_actions.py $part || failed=1; done
fi
python scripts/make_plots.py > logs/plots.log 2>&1 || { echo "FAILED  plots (logs/plots.log)"; failed=1; }
python scripts/make_summary.py || failed=1
exit $failed

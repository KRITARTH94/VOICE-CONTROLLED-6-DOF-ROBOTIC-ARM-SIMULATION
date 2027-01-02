# Errors

One file for each error that came up since phase 9, with its cause and what was done about it. Problems from before are in [troubleshooting.md](../troubleshooting.md).

| Number | Phase | What | State |
|---|---|---|---|
| [001](001-gazebo-no-second-try.md) | 9 | Gazebo's create and remove service sometimes doesn't answer | fixed |
| [002](002-files-not-excluded.md) | 9 | Private files were not excluded from git | fixed |
| [003](003-circular-import.md) | 9 | Circular import after the planner got the distance estimate | fixed |
| [004](004-slow-repaired-paths.md) | 9 | Some detours took 8.5 s instead of 4 s | fixed |
| [005](005-stale-shared-memory.md) | 9 | "The controller did not answer" for every movement: shared memory of killed programs | fixed |
| [006](006-carried-cube-in-the-wrong-place.md) | 9 | MoveIt saw the carried cube in the wrong place, so free paths were refused | fixed |
| [007](007-comma-after-a-new-name.md) | 12 | "When I say tea time, ..." failed because of the comma | fixed |
| [008](008-stuck-at-a-joint-limit.md) | 10 | The arm could never move again after stopping exactly at a joint limit | fixed |
| [009](009-impossible-test-scenes.md) | 10 | A check wanted a movement to end inside the box | fixed |
| [010](010-slow-language-model.md) | 11 | The language model needed 15 s, made up long lists and never came back after a timeout | fixed |
| [011](011-half-made-shared-memory.md) | 13 | The simulation never got ready: a half-made shared memory file blocked every ROS program | fixed |
| [012](012-live-check-measured-the-wrong-movement.md) | 11 | The live speech check measured the end of the last movement, and passed without any movement | fixed |
| [013](013-voice-training-never-ran.md) | 12 | The training on your own voice stopped at once, dropped recordings, and its result was never used | fixed |

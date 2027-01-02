#import "lib.typ": *
#let pushes = res("push_side.csv")
#let nets = find(res("path_net.csv"), "planner", "network")
This project gives a simulated robot arm with six joints four abilities: it understands free sentences in Hindi and English, it finds quick ways around obstacles with a small neural network, it learns movements and pushes by practice, and it learns from every misunderstanding. Everything runs on one ordinary computer without a graphics card and without the internet.

#show-table(("What", "Measured"), (
  ("A network plans the path", measured("check_path_net", "network alone, boxes 10 mm bigger")),
  ("... in Gazebo", measured("check_path_gazebo", "blocked scenes, network")),
  ("... against the standard planner", [#measured("check_path_gazebo", "median time, share of RRTConnect") of the time that RRTConnect needs]),
  ("Pushing a box that can't be gripped", measured("check_push_side", "20 new pushes (side)")),
  ("Taught movements adapt", measured("check_adapt", "taught movement with the box in the way")),
  ("Free speech", measured("check_free_speech", "everyday words")),
  ("Learning from corrections", measured("check_learning_over_time", "other ways to say it")),
  ("... without forgetting", measured("check_learning_over_time", "frozen tests")),
  ("Demo", measured("demo", "demo with free sentences 3 times")),
), columns: (5.2cm, 1fr))

*What learned parts are good for, and what they are not.* The planning network and the pushing networks clearly beat the methods that don't learn. A neural classifier for sentences did not beat the simple one, so it isn't used. Learned parts only ever propose. MoveIt checks every path, one program alone moves the arm, and "stop" works at any time.

*Limits.* There is no real arm. Positions come from the simulation, not from a camera. Speech was measured with one person and with computer voices. The last chapter lists what wasn't tested.

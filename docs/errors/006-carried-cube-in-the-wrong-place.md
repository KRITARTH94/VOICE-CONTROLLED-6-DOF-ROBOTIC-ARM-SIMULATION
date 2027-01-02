# 006: MoveIt saw the carried cube in the wrong place

**Where:** 2027-01-02, phase 9, before the commit of the path network.

**What I did:** `python checks/check_path_gazebo.py`, the part with a cube in the hand.

**What happened:** every line said PASS, but the numbers did not fit:

```
['network, fast, carrying', 7, 'left', 'blue_cube', True, 'RRTConnect', 13.66, ...]
carrying a cube: 10 of 10 done, median 4.95 s (RRTConnect 7, network 3); the cube slipped 560.5 mm at most
```

The network alone solved only 3 of 10 carrying scenes, and in the last scene the cube was no longer in the hand.

**Cause:** two different ones.

1. MoveIt attaches a box where its own copy of the arm sees it, and that copy can be older than the real arm. The cube then sat beside the hand and "hit" the base: `Found a contact between 'Base' and 'red_cube' (type 'Robot attached')`, 140 times in the log. Proof without Gazebo: attach with an old pose (10 cm higher) and 1 of 4 free paths is refused, with the right pose none. The ten paths are free with the real meshes.
2. The check picked the cube up once and carried it through about 40 movements. It slips about 1 mm in each, so in the end it fell out. The check only looked at "done".

**What I tried:** the ten scenes with the real meshes (all free), then MoveIt without Gazebo (all free), then the list of contacts in the log.

**Fix:** `planner.attach(name, q)` sets the arm pose first. `PickPlace.check_hand` says "I lost the red cube on the way" before putting down or stacking. The check takes the cube anew for each scene and fails if it slips more than 5 mm.

**How to avoid it:** give MoveIt the pose, never rely on its copy. Look at the numbers of a check that passes too.

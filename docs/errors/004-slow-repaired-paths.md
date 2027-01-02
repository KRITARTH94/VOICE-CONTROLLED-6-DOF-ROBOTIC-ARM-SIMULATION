# 004 Some detours took 8.5 s instead of 4 s

**Where:** 2027-01-02, phase 9, work after commit `fe95460`

**What I did:** `python checks/check_path_gazebo.py`, scene 3 (from the right to the middle, wall in the middle)

**What happened:**
```text
['RRTConnect', 3, 'right', 'middle', True, 'search', 4.02, 0.001, 0.459, 0.0]
['network', 3, 'right', 'middle', True, 'repaired', 8.5, 0.009, 1.9, 0.0]
```

**Cause:** two things. The network's path was free, but with less than 15 mm of room, because the goal is close to the wall. It was thrown away for that. Then PI² repaired it: with only 20 updates the result is free but crooked, and a crooked path has to be driven slowly. With random weights in the network the same happened in every scene (7.5 to 8.9 s).

**Fix:** `planner.py`: the network's path is also taken with 10 or 5 mm of room (below 10 mm at the lower speed), and if a repair is needed, RRTConnect plans too and the quicker of both is used.

**How to avoid it:** "it arrives" is not enough. Compare the time with the old method in every scene, not only in the median.

# 008: the arm could never move again after stopping at a joint limit

**Where:** 2027-01-02, phase 10, commit e25025e, while the arm practised pushing.

**What I did:** `python training/learn_push.py side 80`

**What happened:** after 46 good tries every movement was refused, also "go home":
```
[motion]: push obstacle: Something is in the way and I found no path around it.
[check_start_state_bounds]: Joint 'joint_3' from the starting state is outside bounds by: [1.9 ] should be in the range [-2.5 ], [1.9 ].
PlanningRequestAdapter 'CheckStartStateBounds' failed, because 'Start state out of bounds.'. Aborting planning pipeline.
```

**Cause:** the last push ended with joint 3 exactly at its limit of 1.9 rad. The measured angle was a hair beyond it, and MoveIt plans nothing from a start outside the limits. The message of the program ("something is in the way") pointed in the wrong direction; the line of MoveIt in `logs/sim.log` proved the cause.

**What I tried:** first I looked at the clock: one try in five minutes instead of four in one. Then the log.

**Fix:** `kinematics.py`, `just_inside`: a start that is less than 0.01 rad beyond a limit is put back to it. `push.py`: pushes stay 0.02 rad away from all limits. Unit test `test_an_arm_at_its_limit_can_move_again`.

**How to avoid it:** look at the log of a long run after the first minutes and again later, not only at its end.

# 005 "The controller did not answer" for every movement

**Where:** 2027-01-02, phase 9, work after commit `fe95460`

**What I did:** stopped a running check with `pkill`, started the simulation again, and ran `python checks/check_path_gazebo.py`.

**What happened:**
```text
[motion]: go_to_pose home: The controller did not answer.
[motion]: move_to : The controller did not answer.
```
The controller's log never showed "Received new action goal", and `ros2 topic echo /clock` got nothing for 6 seconds, although Gazebo was running. In the start before, only the first movement was lost.

**Cause:** ROS (Fast DDS) passes messages between programs on one computer through shared memory in `/dev/shm`. A program that is killed doesn't remove its part, and new programs then wait for readers that no longer exist. Proof: `fastdds shm clean` reported "6 zombie ports cleaned, 6 zombie segments cleaned". After that and a restart, the same four commands were answered within 0.8 s.

**What I tried:** first I suspected a freeze of the virtual machine, but the load was low and the clock went on.

**Fix:** `scripts/sim.sh start` runs `fastdds shm clean` first. It removes only what no running program uses.

**How to avoid it:** end programs with Ctrl+C, not with `kill`. If messages get lost for no visible reason, clean the shared memory and start again. It may also explain the run without a result in phase 8, whose reason was never found.

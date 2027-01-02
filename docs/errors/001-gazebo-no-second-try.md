# 001 Gazebo's create and remove service sometimes doesn't answer

**Where:** found before 2027-01-02, fixed in phase 9 preparation, after commit `28c6dba`

**What I did:** `add a wall` in the running simulation, and the checks that add and remove the box.

**What happened:**
```text
subprocess.CalledProcessError: Command '['gz', 'service', '-s', '/world/lab/create', ...]' returned non-zero exit status 255
```

**Cause:** `gz service` waits 5 seconds for an answer and then gives up. When the computer is busy, or the virtual machine freezes, the answer comes later. `gazebo.py` asked only once, and the error reached the user as "Something went wrong inside me".

**What I tried:** the prototypes repeated the request themselves, and this was always enough there.

**Fix:** `gazebo.py` asks up to 4 times with a second in between, and then refuses with "The simulation did not answer." `test/test_gazebo.py` checks it with a pretend service.

**How to avoid it:** never call an outside service only once if repeating it does no harm.

# 003 Circular import after the planner got the distance estimate

**Where:** 2027-01-02, phase 9, work after commit `fe95460`

**What I did:** `python checks/check_path_net.py`, the first program that started after `planner.py` began to use `clearance.py`. The training had already finished, but choosing the best network failed with the same message.

**What happened:**
```text
ImportError: cannot import name 'OPEN' from partially initialized module 'voice_arm.pick_place' (most likely due to a circular import)
```

**Cause:** `planner` needs `clearance`, `clearance` took the finger opening from `pick_place`, and `pick_place` needs `planner`.

**Fix:** the finger openings moved to `objects.py`, which imports nothing from the project.

**How to avoid it:** constants that several modules need belong in a module without imports. Run the unit tests after every new import between modules.

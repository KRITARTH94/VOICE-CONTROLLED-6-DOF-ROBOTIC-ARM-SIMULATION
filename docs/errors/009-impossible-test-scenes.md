# 009: The check asked for something impossible

**Where:** 2027-01-02, phase 10 B, after commit 864009b

**What I did:** `python checks/check_adapt.py` with the simulation running (`skills:=false`), the first run of this check.

**What happened:**
```
[1, 0.42, 0.0, False, 'Something is in the way, and I found no way around it.', 0.01, ...]
FAIL  taught movement with the box in the way: 1 of 5 scenes done without "practise", nothing moved more than 0.01 mm
FAIL  the same scene again: 1 of 5 done at once, with the remembered version
PASS  six words: bigger size +22%, smaller size -19%, ...
```

**Cause:** The check taught a swing that ended at x = 0.42, y = 0.00, z = 0.30 m, and then put the box on that spot. Measured with the
distance function of the arm: at the end pose the arm was 2, 25, 30 and 5 mm inside the box in scenes 1 to 4, and 10 mm away
from it in scene 5, the only one that worked. The arm was right to refuse.

**What I tried:** Practising three times with other random numbers gave the same -2 to -30 mm each time, so more practice can't help.

**Fix:** `checks/check_adapt.py`: the swing now ends on the left, away from the box. The limits are the same as before. Before each scene the
check now makes sure that both ends are free (8 mm or more) and that the taught way really runs into the box.

**How to avoid it:** A check that makes random or hand-made problems has to prove first that each problem can be solved and isn't trivial.

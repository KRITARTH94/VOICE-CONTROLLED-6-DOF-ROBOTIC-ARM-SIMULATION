# 010: The language model needed 15 seconds and made up long lists

**Where:** 2027-01-02, phase 11, after commit be6938a

**What I did:** the first run of `llm.py`, seven sentences of my own.

**What happened:**
```
15.0 bring yourself a smidge closer to the table -> [{'do': 'move', 'way': 'forward', 'cm': 1.0}]
20.0 could you hand me that reddish thing over there -> None
0.1 everything back to how it started please -> None
```
After the first answer that took more than 20 s, every later question failed at once. Faster answers had up to six made-up steps.

**Cause:** three things.
1. `env.sh` sets `OMP_WAIT_POLICY=PASSIVE`, so threads sleep between two small jobs. Writing one word piece has hundreds of them, and waking
   up is slow in this VM. Measured per word piece: 0.367 s with 4 threads, 0.204 s with 2, 0.086 s with 1 (with ACTIVE 0.055 to 0.073 s).
2. After a timeout the process was stopped, but no new one was started.
3. The general JSON grammar allows spaces where the model never puts them, and forbids the line breaks that it wanted to write. Without a
   grammar the same question ended after one step. With it, the list went on until the limit of six.

**What I tried:** First only fewer threads (fast, but still long lists). Then an empty list as the answer for "no command": the model chose it for
12 of 45 commands, because `[` or `[]` is a choice about form, not about meaning.

**Fix:** `llm.py`: one thread for writing, a new process after a timeout, a grammar made from `abilities.json` with "nothing" as one of the words to
choose from, and 40 fixed examples in the part that is read only once. Now 3.2 s in the middle and 6.7 s at most.

**How to avoid it:** Measure reading and writing separately. Compare once with and once without the forced format.

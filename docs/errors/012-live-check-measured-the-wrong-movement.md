# 012: The live speech check measured the wrong movement

**Where:** 2027-01-02, phase 11, after commit 1223923

**What I did:** `python checks/check_live_voice.py`, to compare two speech engines

**What happened:** first
```
TypeError: main.<locals>.<lambda>() takes 1 positional argument but 2 were given
PASS  spoken stop: at rest 0.0 s and 0.0 s after the word ("stop", "ruko")
```
and after repairing that, results that changed from run to run: the longest wait was 3.1, 1.4, 1.7 and 3.2 s (limit 3 s), and once only 2 of 6 commands counted as understood.

**Cause:** three faults, all in the check and none in the program:
1. Since phase 12 the assistant also gets the sound of a sentence. The check still replaced `hear` with a function of one argument.
2. "Spoken stop" passed although the arm never moved, because an arm at rest counts as stopped.
3. The check didn't wait until the arm was at rest. The end of one movement then counted as the start of the next ("moves after 0.01 s", before anything was heard), and all later sentences were compared with the wrong command. It also left the red cube in the hand for the next run.

**What I tried:** running it again (passed once, failed once), and then printing the time and the heard text of every sentence. That showed fault 3.

**Fix:** `checks/check_live_voice.py` waits for half a second of rest, counts only movements after the sentence was understood, requires that a stop word interrupts a real movement, and puts the cube down. The limits are unchanged. After that, 10 runs in a row passed, with 1.8 s at most. `checks/live_microphone.py` had fault 1 too and is fixed, but only a person with a microphone can test it.

**How to avoid it:** A check must prove that what it measures took place. An average hides which sentence went wrong, so print every one.

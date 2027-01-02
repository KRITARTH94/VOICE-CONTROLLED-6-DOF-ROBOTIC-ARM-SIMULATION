# 007: "When I say tea time, ..." was not understood

**Where:** 2027-01-02, phase 12, after commit 92e6206.

**What I did:** the new test `test_dialogue.py::test_made_up_command`, which types "when I say tea time, pick up the red cube and put it on the left".

**What happened:** `When you say that, what shall I do? For example, when I say tea time, go home.`

**Cause:** to find the end of the new name, `new_command` skips every place after which an unknown word comes. The comma counted as an unknown word, so the right place was always skipped. Proved with five sentences: all failed with a comma after the name, and all worked after the fix.

**What I tried:** the same sentence without the second step (it failed too), and the steps alone (they worked).

**Fix:** `src/voice_arm/voice_arm/understand.py`, `new_command`: a comma after the name is no unknown word.

**How to avoid it:** test typed sentences with punctuation too. Speech has no commas, so the earlier examples had none.

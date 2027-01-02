# 013: The training on your own voice didn't work

**Where:** 2027-01-02, phase 12, after commit 1223923

**What I did:** `scripts/train_voice.sh --test`, the first run of this script

**What happened:** three different stops, one after the other, and one fault without any message:
```
/opt/ros/lyrical/setup.bash: line 8: AMENT_TRACE_SETUP_FILES: unbound variable
SyntaxError: unterminated string literal (detected at line 180)
95 usable recordings so far. I need 100. Just keep talking to the arm.
```

**Cause:**
1. `set -u` stops at unset variables, and the setup file of ROS uses some. `env.sh` was loaded after `set -u`.
2. An apostrophe inside single quotes, from an edit minutes before.
3. 55 of 150 recordings were dropped, because one of their Hindi words has no Latin spelling in `words.csv`.
4. Nothing ever loaded the finished model `models/whisper-tiny-mine`. I saw this only when I searched for its name.

**What I tried:** each fault was visible in the message or in the code, so no wrong attempts.

**Fix:** `scripts/train_voice.sh` and `scripts/build_report.sh` load `env.sh` first. Words without a Latin spelling are written letter by letter (`to_roman`). `speech.best_engine()` uses your own model if it is there, and a unit test checks that. The model is now kept only if it also beats the bigger recogniser. Measured with computer voices and 3 seeds: 66.1% wrong words before, 33.3% after (middle and worst).

**How to avoid it:** run a script once, completely, before writing in the documentation that it exists.

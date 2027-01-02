# 002 Private files were not excluded from git

**Where:** 2027-01-02, before phase 9, commit `28c6dba`

**What I did:** `cat .git/info/exclude` before creating `CLAUDE.md` and `NEEDS_ME.md` in the project folder.

**What happened:** the file held only the comments that git puts there. Nothing was excluded.

**Cause:** the entries had been announced, but never written in this copy of the repository. `.git/info/exclude` is not part of a clone, so it has to be set in every copy.

**Fix:** added `CLAUDE.md`, `NEEDS_ME.md`, `prototype/` and `PROMPT_LEARNING.md` to `.git/info/exclude`. `git status` no longer shows them.

**How to avoid it:** run `git status` before the first commit in a new copy, and never use `git add -A` without looking.

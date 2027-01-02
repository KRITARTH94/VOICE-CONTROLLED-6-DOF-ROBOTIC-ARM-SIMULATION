# Test sentences

Frozen. They were committed before the training sentences for the same abilities were written, and nothing is trained or tuned on them. `scripts/train_commands.py` leaves out every example that is also in here.

| File | Content |
|---|---|
| `typed.csv`, `spoken.csv`, `live.csv` | phase 8: typed, recorded, and for the live test |
| `appendix.csv` | phase 11: 48 everyday sentences for what the arm could already do, 22 for new abilities |
| `free.csv` | phase 11: 150 more (half of them for new abilities) and 60 that mean nothing to the arm |
| `learning.csv` | phase 12: 60 sentences with unusual words, and two other ways to say each |
| `path_problems.json` | phase 9: 300 blocked paths for the planning network |
| `path_scenes.json` | phase 9: 24 scenes for the same in Gazebo |
| `pushes.json` | phase 10: 20 pushes each to the side, along the arm, and with a cube |
| `learning.csv` | phase 12: 60 everyday sentences, each with two other ways to say it. Only the first is ever corrected; the other two show what was really learned |

**How the expected plan is written.** Steps are separated by `;`. Each step is the command of the robot, its target and its numbers in metres or degrees.
`x3` at the end: three times. `~slower`, `~faster`: only this once. `draw circle bigger`: larger than usual. `remember tea time = pick red_cube + place left`: a new command with two steps.
Left and right are the arm's own. Behind is the side away from the arm, in front is the side towards it.

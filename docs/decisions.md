# Decisions

One line each: what, and why.

- 2027-01-02: The training code lives in `training/`, apart from the robot programs, so that PyTorch can never slip into a ROS node.
- 2027-01-02: `requirements-train.txt` holds PyTorch, trimesh, python-fcl and Typst; a normal install doesn't need them.
- 2027-01-02: The path network sees at most 7 boxes, because 3 walls, 2 cubes, the yellow box and one more can be on the table.
- 2027-01-02: Three seeds train side by side with one thread each. In this VM one PyTorch thread is faster than several (0.24 s per step against 0.45 s with two).
- 2027-01-02: Full speed (twice the speed setting) only where the path keeps 10 mm of room; everywhere else the setting counts.
- 2027-01-02: Left, right, in front and behind are the arm's own view: behind a cube is the side away from the arm.
- 2027-01-02: "Ten centimetres to the left of the green cube" is measured between the middles of the cubes; for a wall or the box, from its side.
- 2027-01-02: The simple classifier stays (TF-IDF and logistic regression, trained with about 4,300 new sentences). On 230 own sentences it got 224 right, a network 219 (middle of 3 seeds) and a network with the multilingual-e5-small encoder 220. So the program doesn't need the encoder.
- 2027-01-02: `data/commands/dev/` holds own sentences for tuning the rules, so that the frozen tests in `data/test/` are never used for that.
- 2027-01-02: If a sentence holds a number, thing or direction that the plan doesn't use, the arm asks instead of doing half of it.
- 2027-01-02: "Slowly" means 40% of the speed setting, only for this command.
- **Tilt of the hand while pushing: 0.55 to 0.85 rad, not 0.3 to 0.6.** With less tilt the last arm link (`link8`) is up to 45 mm ahead of the fingertips and touches the 30 cm tall box first. Only the gripper may touch it, so MoveIt refuses such a push (12 of 12 refused at 0.3 rad, 0 of 12 at 0.55). The numbers of the prototype were measured without this check and can't be compared directly.
- 2027-01-02: Learned movements may have any name of one or two words (phase 12). So `check_learning.py` no longer expects "learn sleep" to be refused; it tries the name `../sleep` instead, which would leave the folder.
- 2027-01-02: A lesson is also used for sentences that are close to it (similarity at least 0.55), but only if the rules refuse the sentence and every colour, direction and number agrees. The value was chosen with own development sentences.
- 2027-01-02: "Forget my data" deletes `memory/` (sentences, words, commands, sounds, your pushes). Movements that you taught stay in `skills/`, because you made them on purpose.
- Free speech: 805 more example sentences (`data/commands/more.csv`, from my own templates) and three more tuning sets. The frozen sentences were only counted, never read while tuning.
- A sentence that starts like a question ("is the red cube on the left") never starts a movement. "Don't go so fast" keeps meaning stop in Hindi ("mat chalo"), because one stop too many is safer.
- One of the 240 push tries was removed from `trained/push_tries.jsonl`: it has no result, because the arm was stuck at a joint limit then (error 008), so it says nothing about pushing.
- 2027-01-02: "Bigger" and "smaller" scale the weights of a movement. If that changes its size by less than 15% (a long way with nearly no shape), the path is scaled about its middle instead.
- 2027-01-02: The box can be pulled back but not pushed forward: the hand would have to fit between the box and the arm (measured: 1 to 3 of 10 such tasks are reachable at all). The arm says so. So of the 20 frozen front/back pushes only the 7 towards the arm are measured.
- 2027-01-02: The language model reads with 4 threads and writes with 1. With 4 sleeping threads writing took 0.37 s per word piece, with one 0.09 s (measured).
- 2027-01-02: Its output format is a grammar of our own made from `abilities.json`, and "nothing" is one of the choices. With the general JSON grammar it could not end a list.
- 2027-01-02: While writing a check I saw two of the frozen "everyday" sentences in the output of `head`. I did not use them: their unusual colour word is in no example and in no word list.
- 2027-01-02: ROS messages use UDP on 127.0.0.1 instead of shared memory (error 011). I did not delete the broken file in `/dev/shm`, because it is outside this project.
- 2027-01-02: `demo/scripted_demo.py` now expects "I do not have a yellow cube" instead of "Which cube?" for a yellow cube. The arm still refuses, only the answer says more.
- 2027-01-02: The second speech engine is now Svarupa instead of the small Whisper: 45 of 45 recordings right instead of 43, 0 wrong actions with both, 30 of 30 instead of 26 of 30 in the live chain, at most 1.8 s until the arm moves. Unrelated speech: 1 of 85 starts something with both. Shruti was worse (41 of 45).
- 2027-01-02: The small Whisper had 44 of 45 before. With today's understanding it has 43, because one wrongly heard word is no longer accepted as "ghar". I didn't change anything for that, because these recordings are test data.
- 2027-01-02: Checks use a temporary memory folder, so that they can't change what the arm learned from you.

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

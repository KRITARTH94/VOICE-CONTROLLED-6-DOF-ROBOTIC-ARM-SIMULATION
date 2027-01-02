# Decisions

One line each: what, and why.

- 2027-01-02: The training code lives in `training/`, apart from the robot programs, so that PyTorch can never slip into a ROS node.
- 2027-01-02: `requirements-train.txt` holds PyTorch, trimesh, python-fcl and Typst; a normal install doesn't need them.

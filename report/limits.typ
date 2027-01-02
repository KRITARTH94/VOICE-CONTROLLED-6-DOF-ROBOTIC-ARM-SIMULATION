#import "lib.typ": *
*Limits.*
- The arm is simulated. Friction, contact and delays of a real arm are different, so a real arm would have to practise pushing again.
- The positions of all things come from Gazebo. A real arm would need a camera, and the camera would make errors.
- The limits and the strength of the motors are chosen values, not data of real motors.
- The planning network knows boxes only, and only the space over this table.
- The frozen test sentences were written by the same hand as the training sentences. Real users will say things that nobody thought of, so the numbers for free speech are probably a little too good.
- The language model needs seconds, not milliseconds. This is why it is asked last, and only asks back.

*Not tested.* These need a person:
- the live test with a human voice in front of the running arm,
- 30 free sentences of the user (`scripts/my_sentences.sh`),
- training the recogniser on a human voice,
- dragging the handle in RViz with a real mouse,
- whether the spoken answers can be heard well.

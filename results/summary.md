| Phase | Check | Result | Measured |
|---|---|---|---|
| 2 Robot model, 5 Parser, 6 Learning code | unit tests | PASS | 124 passed in 24.13s |
| 3 Simulation | hold home 10 s | PASS | largest error 0.00000 rad (limit 0.01) |
| 3 Simulation | simulation speed | PASS | 1.000 of real time (limit 0.8) |
| 3 Simulation | joint_1 alone | PASS | error 0.00001 rad, other joints 0.00000 |
| 3 Simulation | joint_2 alone | PASS | error 0.00000 rad, other joints 0.00000 |
| 3 Simulation | joint_3 alone | PASS | error 0.00001 rad, other joints 0.00000 |
| 3 Simulation | joint_4 alone | PASS | error 0.00000 rad, other joints 0.00000 |
| 3 Simulation | joint_5 alone | PASS | error 0.00001 rad, other joints 0.00000 |
| 3 Simulation | joint_6 alone | PASS | error 0.00001 rad, other joints 0.00000 |
| 3 Simulation | gripper close | PASS | error 0.04 mm |
| 3 Simulation | gripper open | PASS | error 0.04 mm |
| 3 Simulation | cubes rest on the table | PASS | red_cube z=0.0600, green_cube z=0.0600, blue_cube z=0.0600 |
| 4 Motion | random targets | PASS | 30 of 30 within 5 mm, largest error 0.44 mm |
| 4 Motion | straight moves | PASS | largest distance from the line 0.36 mm (limit 2), largest end error 0.17 mm |
| 4 Motion | target inside the table | PASS | refused with "That is too low, I would hit the table." |
| 4 Motion | pick and place | PASS | 5 of 5, largest error 1.06 mm (limit 10) |
| 4 Motion | stop during a motion | PASS | at rest after 0.18, 0.18, 0.18 s (limit 0.5), from 0.734, 0.734, 0.755 rad/s |
| 5 Voice | recorded speech, US model | FAIL | 120 of 135 commands understood (88.9%), 0 wrong actions, 0 of 45 nonsense sentences moved the arm |
| 5 Voice | recorded speech, Indian (not used) model | INFO | 58 of 135 commands understood (43.0%), 1 wrong actions, 5 of 45 nonsense sentences moved the arm |
| 5 Voice | move left ten centimetres | PASS | error 0.02 mm |
| 5 Voice | turn the base right twenty degrees | PASS | error 0.0001 rad |
| 5 Voice | refuses "what is the weather today" | PASS | says "I did not understand that. Please say it again." |
| 5 Voice | refuses "move left ten" | PASS | says "How far? Please say it in centimetres." |
| 5 Voice | refuses "pick up the yellow cube" | PASS | says "I do not have a yellow cube. I can take red, green or blue." |
| 5 Voice | refuses "move forward ninety centimetres" | PASS | says "That is out of my reach." |
| 5 Voice | refuses "move down thirty eight centimetres" | PASS | says "That is too low, I would hit the table." |
| 5 Voice | refuses "put it down on the left" | PASS | says "I am not holding anything." |
| 5 Voice | refuses "turn the wrist down ninety degrees" | PASS | says "That is past the limit of joint 5." |
| 5 Voice | pick up ... then put it down on the left | PASS | 0.49 mm from the place |
| 5 Voice | stop during a motion | PASS | at rest after 0.22 s, moved 0.0004 rad in the next 2 s, replies ['Okay.'] |
| 5 Voice | WAV file "move left ten centimeters" | PASS | error 0.01 mm |
| 5 Voice | live microphone | NOT TESTED |  |
| 8 Hindi and English | typed sentences, english | INFO | 47 of 50 right (94.0%), 0 wrong actions |
| 8 Hindi and English | typed sentences, hindi | INFO | 50 of 50 right (100.0%), 0 wrong actions |
| 8 Hindi and English | typed sentences, mixed | INFO | 49 of 50 right (98.0%), 0 wrong actions |
| 8 Hindi and English | typed sentences, all | PASS | 146 of 150 right (97.3%), 0 wrong actions |
| 8 Hindi and English | unrelated sentences | PASS | 0 of 40 started an action |
| 8 Hindi and English | stop words heard | FAIL | 5 of 10, at most 0.5 s after the word |
| 8 Hindi and English | false alarms, other commands | PASS | 0 of 43  |
| 8 Hindi and English | false alarms, its own voice | PASS | 0 of 110  |
| 8 Hindi and English | spoken commands understood, my recordings | INFO | 6 of 6 |
| 8 Hindi and English | from the end of the speech to the first movement | PASS | 1.3 s on average, longest 2.1 s, 5 moved |
| 8 Hindi and English | spoken stop | PASS | at rest 0.0 s and 0.0 s after the word ("stop", "ruko") |
| 8 Hindi and English | simulation speed while listening | PASS | 0.80 of real time |
| 8 Hindi and English | my_voice, vosk | INFO | 31 of 45 right (69%): English 12, Hindi 12, mixed 7; 0 wrong actions; 0.16 s per sentence, longest 0.99 s, plus 0.6 s to notice the end |
| 8 Hindi and English | my_voice, whisper-small-hinglish | INFO | 31 of 45 right (69%): English 8, Hindi 14, mixed 9; 0 wrong actions; 3.19 s per sentence, longest 6.35 s, plus 0.6 s to notice the end |
| 8 Hindi and English | my_voice, whisper-small | INFO | 13 of 45 right (29%): English 0, Hindi 9, mixed 4; 3 wrong actions; 4.20 s per sentence, longest 8.55 s, plus 0.6 s to notice the end |
| 8 Hindi and English | my_voice, whisper-tiny-hinglish | INFO | 37 of 45 right (82%): English 13, Hindi 12, mixed 12; 0 wrong actions; 0.74 s per sentence, longest 1.23 s, plus 0.6 s to notice the end |
| 8 Hindi and English | my_voice, vosk-then-whisper-tiny | PASS | 44 of 45 right (98%): English 15, Hindi 15, mixed 14; 0 wrong actions; 0.30 s per sentence, longest 2.77 s, plus 0.6 s to notice the end |
| 8 Hindi and English | my_voice, stop listener | INFO | 2 of 2 stop words heard, 0 false alarms in 43 other sentences  |
| 8 Hindi and English | threads per engine | INFO | 4 |
| 8 Hindi and English | unrelated test sentences, spoken | PASS | 1 of 40 started an action |
| 8 Hindi and English | all unrelated speech | PASS | 1 of 85 started an action light jala do -> move_by 0.0 -0.05 0.0 |
| 8 New actions | draw a circle | PASS | 36 of 36 parts of the outline within 3 mm |
| 8 New actions | draw a square | PASS | 36 of 36 parts of the outline within 3 mm |
| 8 New actions | wave | PASS | the hand swings 39 cm |
| 8 New actions | stack green on blue | PASS | 0.9 mm off |
| 8 New actions | the lower cube is left alone | PASS | "The green cube is on top of the blue cube." |
| 8 New actions | take it down again | PASS | 0.9 mm off |
| 8 New actions | add a wall | PASS | a second one is refused: "There is already a wall." |
| 8 New actions | carry a cube around the wall | PASS | the wall moved 0.03 mm, the cube is 1.6 mm off |
| 8 New actions | remove the wall | PASS | afterwards: "There is no wall on the table." |
| 8 New actions | work next to the left wall | PASS | it moved 0.01 mm |
| 8 New actions | work next to the right wall | PASS | it moved 0.00 mm |
| 6 Learning | copying | PASS | largest RMSE 0.0003 rad for the DMP, 0.0008 rad for the moving arm (limit 0.01) |
| 6 Learning | new end points | PASS | 10 of 10 within 5 mm, largest error 0.15 mm |
| 6 Learning | do swing at the blue cube | PASS | 0.09 mm from the point above it |
| 6 Learning | unsafe end point refused | PASS | "That path would hit something." |
| 6 Learning | second demonstration | PASS | "I learned swing from 2 demonstrations.", older version kept |
| 6 Learning | impossible requests | PASS | I have not learned dance yet. / There is no lesson to save. / sleep is not one of my skill names. / Please finish the lesson for dance first. / I was not moved, so I did not learn dance. |
| 6 Learning | after a restart | PASS | "That was swing.", ends within 0.00000 rad of the earlier run |
| 6 Learning | taught path refused by the safety check | PASS | "That path would hit something." |
| 6 Learning | taught path knocks the box over | PASS | box moved 295 mm |
| 6 Learning | practising | PASS | "I got better at sweep. The cost fell by 99 percent." |
| 6 Learning | practised path leaves the box alone | PASS | box moved 0.000 mm (limit 2), tool ends 0.30 mm from the goal |
| 6 Learning | MoveIt detours around the box, 6 times | PASS | 6 of 6 reached, box moved 0.000 mm at most |
| 6 Learning | learning curves, 5 seeds | PASS | cost 38.513 before, 0.621 to 0.865 after; clearance -35 mm before, 58 to 69 mm after; end point moved 0.000000 rad |
| 6 Learning | teach and repeat by typed sentences | PASS | 0.29 mm from the taught end; ['Show me wave. Say save it when you are done.', 'Moved.', 'Moved.', 'I learned wave.', 'That was wave.'] |
| 6 Learning | "do wave at the red cube" | PASS | 0.09 mm; "That was wave." |
| 6 Learning | "practise wave" keeps the wave | PASS | "I got better at wave. The cost fell by 1 percent." after 3.0 s, still 17 cm wide (taught 20) |
| 6 Learning | teach with the drag handle | PASS | dragged to 0.01 mm, repeated to 0.34 mm |
| 6 Learning | stop during a skill, 5 times | PASS | at rest after 0.18 to 0.20 s, then moved 0.0000 rad  |
| 6 Learning | ready again after stop | PASS | "I am at home." |
| 7 Demo | scripted demo 3 times without window | PASS | 3 of 3 runs without a failure |

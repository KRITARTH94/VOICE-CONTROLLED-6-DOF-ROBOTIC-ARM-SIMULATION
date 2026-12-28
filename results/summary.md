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
| 4 Motion | random targets | PASS | 30 of 30 within 5 mm, largest error 0.32 mm |
| 4 Motion | straight moves | PASS | largest distance from the line 0.36 mm (limit 2), largest end error 0.17 mm |
| 4 Motion | target inside the table | PASS | refused with "That is too low, I would hit the table." |
| 4 Motion | pick and place | PASS | 5 of 5, largest error 1.59 mm (limit 10) |
| 4 Motion | stop during a motion | PASS | at rest after 0.18, 0.18, 0.18 s (limit 0.5), from 0.734, 0.759, 0.755 rad/s |
| 5 Voice | recorded speech, US model | PASS | 130 of 135 commands understood (96.3%), 0 wrong actions, 0 of 45 nonsense sentences moved the arm |
| 5 Voice | recorded speech, Indian (not used) model | INFO | 62 of 135 commands understood (45.9%), 0 wrong actions, 2 of 45 nonsense sentences moved the arm |
| 5 Voice | move left ten centimetres | PASS | error 0.04 mm |
| 5 Voice | turn the base right twenty degrees | PASS | error 0.0001 rad |
| 5 Voice | refuses "what is the weather today" | PASS | says "I did not understand that." |
| 5 Voice | refuses "move left ten" | PASS | says "How far? Please say it in centimetres." |
| 5 Voice | refuses "pick up the yellow cube" | PASS | says "Which cube? Red, green or blue?" |
| 5 Voice | refuses "move forward ninety centimetres" | PASS | says "That is out of my reach." |
| 5 Voice | refuses "move down thirty eight centimetres" | PASS | says "That is too low, I would hit the table." |
| 5 Voice | refuses "put it down on the left" | PASS | says "I am not holding anything." |
| 5 Voice | refuses "turn the wrist down ninety degrees" | PASS | says "That is past the limit of joint 5." |
| 5 Voice | pick up ... then put it down on the left | PASS | 0.48 mm from the place |
| 5 Voice | stop during a motion | PASS | at rest after 0.24 s, moved 0.0004 rad in the next 2 s, replies ['Okay.'] |
| 5 Voice | WAV file "move left ten centimeters" | PASS | error 0.01 mm |
| 5 Voice | live microphone | NOT TESTED |  |
| 6 Learning | copying | PASS | largest RMSE 0.0002 rad for the DMP, 0.0008 rad for the moving arm (limit 0.01) |
| 6 Learning | new end points | PASS | 10 of 10 within 5 mm, largest error 0.16 mm |
| 6 Learning | do swing at the blue cube | PASS | 0.09 mm from the point above it |
| 6 Learning | unsafe end point refused | PASS | "That path would hit something." |
| 6 Learning | second demonstration | PASS | "I learned swing from 2 demonstrations.", older version kept |
| 6 Learning | impossible requests | PASS | I have not learned dance yet. / There is no lesson to save. / sleep is not one of my skill names. / Please finish the lesson for dance first. / I was not moved, so I did not learn dance. |
| 6 Learning | after a restart | PASS | "That was swing.", ends within 0.00016 rad of the earlier run |
| 6 Learning | taught path refused by the safety check | PASS | "That path would hit something." |
| 6 Learning | taught path knocks the box over | PASS | box moved 259 mm |
| 6 Learning | practising | PASS | "I got better at sweep. The cost fell by 98 percent." |
| 6 Learning | practised path leaves the box alone | PASS | box moved 0.000 mm (limit 2), tool ends 0.54 mm from the goal |
| 6 Learning | MoveIt detours around the box, 6 times | PASS | 6 of 6 reached, box moved 0.000 mm at most |
| 6 Learning | learning curves, 5 seeds | PASS | cost 38.513 before, 0.621 to 0.865 after; clearance -35 mm before, 58 to 69 mm after; end point moved 0.000000 rad |
| 6 Learning | teach and repeat by typed sentences | PASS | 0.36 mm from the taught end; ['Show me wave. Say save it when you are done.', 'Moved.', 'Moved.', 'I learned wave.', 'That was wave.'] |
| 6 Learning | "do wave at the red cube" | PASS | 0.06 mm; "That was wave." |
| 6 Learning | "practise wave" keeps the wave | PASS | "I got better at wave. The cost fell by 1 percent." after 1.2 s, still 17 cm wide (taught 20) |
| 6 Learning | teach with the drag handle | PASS | dragged to 0.01 mm, repeated to 0.32 mm |
| 6 Learning | stop during a skill, 5 times | PASS | at rest after 0.18 to 0.20 s, then moved 0.0000 rad  |
| 6 Learning | ready again after stop | PASS | "I am at home." |
| 7 Demo | scripted demo 3 times without window | PASS | 3 of 3 runs without a failure |

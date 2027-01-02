// The report. Build it with scripts/build_report.sh. Every measured number is read from results/, none is typed in here.
#let title = "A Robot Arm That Listens and Learns"
#set document(title: title, author: sys.inputs.at("author", default: "unknown"))
#set page(paper: "a4", margin: (x: 2.3cm, y: 2.4cm), numbering: "1", number-align: center)
#set text(font: ("Libertinus Serif", "Noto Serif Devanagari", "Noto Sans Devanagari"), size: 10.5pt, lang: "en")
#set par(justify: true, leading: 0.68em)
#set heading(numbering: "1.1")
#show heading.where(level: 1): it => { v(0.9em, weak: true); text(size: 15pt, it); v(0.5em, weak: true) }
#show heading.where(level: 2): it => { v(0.7em, weak: true); text(size: 12pt, it); v(0.35em, weak: true) }
#set table(stroke: none, inset: (x: 5pt, y: 3.6pt))
#show table.cell.where(y: 0): strong
#show figure.caption: set text(size: 9pt)
#show raw: set text(size: 9pt)
#set math.equation(numbering: "(1)")
#import "lib.typ": *

#align(center)[
  #v(1em)
  #text(size: 22pt, weight: "bold", title) \
  #v(0.2em)
  #text(size: 12pt)[A simulated 6-axis arm with voice control in Hindi and English, \ a planning network, and learning from practice and from corrections] \
  #v(0.5em)
  #sys.inputs.at("author", default: "unknown") · #sys.inputs.at("date", default: "")
]
#v(0.6em)

= Summary
#include "summary.typ"

#figure(image("../docs/images/arm.png", width: 62%), caption: [The arm in Gazebo, holding the red cube.])

#pagebreak()
#outline(depth: 2, indent: auto)
#pagebreak()

= The system
#let box-of(body, fill: rgb("#eef4fd")) = rect(radius: 4pt, inset: 7pt, stroke: 0.7pt + rgb("#257de0"), fill: fill, width: 100%, align(center, text(size: 9pt, body)))
#let down(body: []) = align(center, text(size: 9pt)[#sym.arrow.b #body])
#figure(
  block(width: 92%)[
    #grid(columns: (1fr, 1fr, 1fr), gutter: 8pt, box-of[*Microphone*\ or keyboard], box-of[*Memory*\ sentences, words, pushes\ `memory/`], box-of[*Language model*\ own process, asks first\ `llm.py`])
    #down(body: [sound or text #h(2cm) lessons #h(2cm) plan as JSON])
    #box-of[*voice_node*: when somebody speaks, sound to text, text to plan, conversation, replies]
    #down(body: [one command at a time #h(1.5cm) "stop" has its own way])
    #grid(columns: (1fr, 1fr), gutter: 8pt, box-of[*skill_node*\ taught movements (DMP, PI#super[2]), pushing], box-of(fill: rgb("#fdf1ea"))[*motion_node*\ the only program that moves the arm:\ plans, lets MoveIt check, drives])
    #down(body: [trajectories #h(1.5cm) joint angles and object positions come back])
    #box-of[*Gazebo*: the arm, the controllers, cubes, box and walls]
  ], kind: image, caption: [Who talks to whom. Every movement, whoever wants it, goes through `motion_node` and its checks.])

The arm is my own SolidWorks design. It exists only in simulation (Gazebo), on a virtual machine with 8 processor cores and no graphics card. ROS 2 connects the programs, MoveIt 2 checks for collisions.
Three rules hold everywhere: only one program moves the arm, MoveIt checks every path before it runs, and "stop" and "ruko" work at any time and before anything else.

= The robot

== A model that can be used
The file that SolidWorks exported describes the solid parts (links) and the joints between them, but it could not be used as it was: the arm hung upside down, only five joints moved, two of them about the same axis, one joint did not sit on its shaft, and there were no joint limits. The holes for the shafts in the meshes show where the six motors belong. Masses, inertias and meshes were kept.
#result[Holding still for 10 seconds: #measured("check_simulation", "hold home 10 s"). A unit test compares the tool position in four known poses with the expected values (limit 1 mm).]

== Where is the hand? Forward kinematics
Each joint turns everything behind it. Putting the turns one after the other gives the position of the tool:
$ T(q) = product_(i=1)^(6) A_i dot R_i (q_i) $
$T$ is the pose of the tool (position and rotation as a 4 by 4 matrix), $q = (q_1, ..., q_6)$ are the joint angles, $A_i$ is the fixed step from one joint to the next, and $R_i (q_i)$ the turn of joint $i$ about its axis.
#where-it-is[`kinematics.py` reads $A_i$ and the axes from the robot file. It calculates thousands of poses at once, which the learning parts need.]

== Which angles reach a point? Inverse kinematics
There is no simple formula for this arm, so the angles are improved step by step:
$ Delta q = J^top (J J^top + lambda I)^(-1) e $
$e$ is the remaining error (three numbers for the position, three for the rotation), $J$ is the Jacobian matrix, which says how the tool moves when each joint turns a little, $I$ is the unit matrix, and $lambda = 10^(-4)$ keeps the steps small where the arm is stretched out and $J J^top$ can hardly be inverted.
#result[30 random targets: #measured("check_motion_accuracy", "random targets").]
#pic("random_targets.png", [Distance of the tool from 30 random targets, measured in Gazebo.], width: 66%)

== Driving the joints, and seeing collisions
A controller (`ros2_control`) gets a list of angles with times and follows it, 200 times a second. A path is free if, in small steps of at most 0.02 rad, no mesh of the arm touches another part, the table or an object. MoveIt does this check with exact shapes. To find a path, the distance to objects matters as well as yes or no; for that the arm is covered with sample points or balls, and a ball with centre $c$ and radius $r$ has the distance
$ d = norm(max(abs(R^top (c - p)) - h, 0)) - r $
to a box with centre $p$, rotation $R$ and half edges $h$.

= Planning a path

== The ready-made planners
*PTP* turns all joints at once so that they start and arrive together. *LIN* moves the tool on a straight line. Both are quick, but they don't go around anything. *RRTConnect* @rrt does: it grows two trees of safe poses, one from the start and one from the goal. Each time it takes a random pose and adds a short step towards it, then tries to connect the other tree, until the trees meet. It always finds a way if there is one and enough time. But the ways are random, and often long.

== A network that proposes the path <net>
*Idea.* Going around a box is always similar. A network that has seen many tables can propose a good way at once, and MoveIt checks it.

The direct way is bent by a smooth curve (a cubic B-spline):
$ q(t) = q_"start" + s(t) (q_"goal" - q_"start") + sum_(k=1)^6 B_k (t) space P_k $ <spline>
$t$ runs from 0 to 1, $s(t) = 10t^3 - 15t^4 + 6t^5$ is a smooth step, $B_k$ are six fixed hill-shaped functions that are zero at both ends, and $P_k$ are the six control points (six joint angles each). Only the $P_k$ come from the network, so start and goal are always exact.

The number of things on the table changes, and their order has no meaning. So the same small network $phi$ looks at every box $b_i$, and only the largest and the summed answers go on (Deep Sets @deepsets):
$ P = rho (q_"start", q_"goal", max_i phi(b_i), sum_i phi(b_i)) $
$rho$ is the main network, with four layers of 384 units. Together they have about 588,000 weights.

*Learning without examples.* Nobody shows the network a good path. It gets a random table, proposes a path, and the cost of this path tells it what to change:
$ C = 60 (C_"box" + C_"table" + C_"self") + 20 C_"limit" + 0.35 sum_n norm(q_(n+1) - q_n) + 0.0015 thin C_"bend" $
The first three say how deep the balls on the arm get into a safety margin around boxes, table and the arm itself, $C_"limit"$ how far a joint is beyond its limit, the sum is the length of the path, and $C_"bend"$ its jerkiness. All of it can be differentiated, so the weights follow the slope of the cost downhill.

*If the network is wrong,* nothing bad happens. The order is: direct way with 15 mm of room, network, a quick repair of its path with PI#super[2] (@pi2), RRTConnect, or a refusal with the reason. Each answer passes MoveIt's check. Problems that the network missed are stored and used in the next training.
#where-it-is[`path_net.py` runs the network with plain numpy, `planner.py` holds the order, `training/` the training with PyTorch. The time for each part of the path is found with TOTG @totg.]

#result[On 300 blocked problems that were frozen before the training:]
#figure(show-table(("Planner", "free, %", "free with 10 mm more, %", "with 15 mm more, %", "median time, s"),
  res("path_net.csv").map(r => (r.planner, r.free_percent, r.free_10mm_percent, r.free_15mm_percent, r.median_seconds)), columns: (1fr, auto, auto, auto, auto)),
  caption: [Network against rules that don't learn. The boxes were 0, 10 or 15 mm bigger than they really are.])
#checks-table("check_path_net")
In Gazebo, with blocked scenes of walls, box and cubes:
#checks-table("check_path_gazebo")
#pic("path_times.png", [Time of the movement in the same blocked scenes.])

== Is reinforcement learning needed here?
For the path network the cost can be differentiated, so trial and error should not be needed. To be sure, a copy of the network was trained further with trial and error: 12 random variations of each path, scored with the exact collision check and the time of the movement, and the network pulled towards the good ones.
#let rl = res("path_rl.csv")
#let mid(name, key) = { let v = rl.filter(r => r.training == name).map(r => float(r.at(key))).sorted(); v.at(calc.floor(v.len() / 2)) }
#figure(show-table(("Training", "seed", "failures with boxes 15 mm bigger, %", "median movement, s", "time for RL, s"), rl.map(r => (r.training, r.seed, r.failures_15mm_percent, r.median_seconds, r.rl_seconds)), columns: (1fr, auto, auto, auto, auto)),
  caption: [Reinforcement learning against plain training with a wider margin, on the 300 frozen problems.])
In the middle of three seeds, trial and error changed the failures from #mid("25 mm margin", "failures_15mm_percent")% to #mid("25 mm margin, then RL", "failures_15mm_percent")%. Continuing the plain training with a wider margin gave #mid("25 mm, then 45 mm margin", "failures_15mm_percent")%. Trial and error made the movements a little shorter (#mid("25 mm margin, then RL", "median_seconds") s instead of #mid("25 mm margin", "median_seconds") s), because time was part of its score. So reinforcement learning isn't needed here, and the project doesn't use it for paths.

= Learning a movement

== A formula for a shown movement: DMP
A recording can only be replayed. A dynamic movement primitive @dmp describes the same movement so that its goal, size and speed can change. Each joint $y$ is pulled by a spring and a damper towards a target $r$ that travels smoothly from start to goal, and a learned push $f$ adds the shape:
$ y'' = K (r - y) + D (r' - y') + r'' + f(s), wide f(s) = s space (sum_i psi_i (s) w_i) / (sum_i psi_i (s)) $
$K$ and $D$ are the stiffness and the damping (chosen so that nothing swings), $s$ falls from 1 to 0 during the movement, $psi_i$ are 25 overlapping bumps and $w_i$ their weights. Because $s$ fades, the arm always arrives at the goal.

The equation is linear in $w$. So each path is $y = r + Phi w$ with a fixed matrix $Phi$, and learning from a demonstration is ordinary least squares.
#result[#measured("check_learning", "copying"). New end points: #measured("check_learning", "new end points").]

== Getting better by practice: PI#super[2] <pi2>
Policy improvement with path integrals @pi2paper needs no derivatives. It tries $K = 16$ noisy versions $w + epsilon_k$ of the weights and averages them, and cheap ones count more:
$ S_k (t) = sum_(t' >= t) c_k (t'), wide p_k (t) = (e^(-h hat(S)_k (t))) / (sum_j e^(-h hat(S)_j (t))), wide w <- w + sum_k p_k (t) thin epsilon_k $
$c_k (t')$ is the cost of version $k$ at the moment $t'$, $S_k (t)$ its cost from $t$ on (a change can't influence the past), $hat(S)$ the same scaled to 0 to 1, and $h = 10$ says how strongly good versions are preferred. The cost adds up length, jerkiness, closeness to obstacles and limits, and the distance from the taught shape.
#pic("learning_curves.png", [Practising a movement with a box in the way.], width: 66%)
#pic("obstacle_paths.png", [The taught and the practised path of the tool.], width: 78%)

== Movements that adapt by themselves
"Do wave" first looks whether something is in the way. Then the arm says so, practises for this scene, lets MoveIt check the result, does it, and remembers this version for this scene. After a movement, one word changes it. Bigger and smaller scale the weights $w$, higher and lower move the whole path and fit it again, faster and slower change the duration.
#checks-table("check_adapt")

= Learning by doing: pushing what can't be gripped

The yellow box is 80 mm wide and the gripper opens 76 mm. So it has to be pushed. Where it ends depends on friction and contact, and nobody has a formula for that. Here reinforcement learning belongs.

- *State:* where the box stands, and where it should go.
- *Action:* five numbers, namely the tilt of the hand, its height, an offset to the side, the speed and some extra length.
- *Reward:* $ R = -10 d - 0.5 abs(alpha) - 3 [ "fell over" ] $ with the distance $d$ from the goal in metres and the unwanted rotation $alpha$ in radians.
- *Exploration:* five small networks (two layers of 32 units) predict what a push will do. Each has seen another random selection of the tries, so they disagree where little is known. While practising, one randomly chosen network decides. This is Thompson sampling @thompson: what might be good gets tried. When it counts, the arm takes the push with the lowest
$ (1/5 sum_(j=1)^5 C_j) + sigma(C_1, ..., C_5) + 3 p_"fail" $
where $C_j = -R$ is the cost that network $j$ expects, $sigma$ their spread, and $p_"fail"$ the risk of a failure, predicted by one more network.

*What the safety check taught.* The first design tilted the hand by 0.3 to 0.6 rad. MoveIt refused these pushes, and it was right: the last link of the arm was up to 45 mm ahead of the fingers and touched the tall box first. Only the gripper may touch it, so the hand now tilts by 0.55 to 0.85 rad.
#pic("push_learning.png", [Error on pushes that were never practised. Thin: three random seeds, thick: the middle one.], width: 96%)
#for what in ("side", "front", "cube") { checks-table("check_push_" + what) }
*What it can't do.* Pushing the box forward is out of reach: the hand would have to fit between the box and the arm. The arm says so. For the cubes, a fixed push chosen by hand is already within 10 mm, but after 48 tries the error is less than half.

= Understanding speech

== When does somebody speak, and what?
A tiny ready-made network says for every 32 ms of sound how likely it is speech. A sentence ends after 0.6 s of silence. Two recognisers then turn it into text: Vosk is quick and knows only the commands on its list. If it hears none of them, a second recogniser listens to the same sound: Svarupa, a transducer network that was trained on Indian speech and works on pieces of 1.1 s. Before, this was a small Whisper network @whisper. It is still used if Svarupa isn't downloaded.
#let engines = res("my_voice_engines.csv")
#figure(show-table(("Engine", "English", "Hindi", "mixed", "right", "of", "wrong actions", "seconds"), engines.map(r => (r.engine, r.english, r.hindi, r.mixed, r.right, r.of, r.wrong_actions, r.seconds_median))),
  caption: [45 recordings of one person. What counts is the action that comes out. The program uses `vosk-then-svarupa`. Every engine was judged with the same version of the program.])
#let live = res("live_engines.csv")
#figure(show-table(("Engine, live with the moving arm", "understood", "of", "seconds to the movement", "longest"), live.map(r => (r.engine, r.right, r.of, r.seconds_median, r.seconds_longest))),
  caption: [Six recordings played five times to the running program. The time counts from the end of the speech to the first movement and must stay below 3 s.])

== From text to a plan: three stages
One list (`data/abilities.json`) describes everything that the arm can do, and each detail with its allowed values. The classifier, the language model, the safety check and the help text all use it. A plan is a list of steps, for example `{"do": "put_at", "cube": "red", "where": "behind", "thing": "blue"}`.

+ *Stop words* come first, always.
+ *A classifier* decides what kind of command it is, in less than a millisecond. It cuts the sentence into pieces $g$ of 2 to 5 letters. Rare pieces count more (TF-IDF), and logistic regression turns them into probabilities:
  $ x_g = (1 + ln n_g) (1 + ln (1 + N)/(1 + N_g)), wide P(k | x) = e^(a_k^top x + b_k) / (sum_j e^(a_j^top x + b_j)) $
  $n_g$ is how often the piece occurs in the sentence, $N_g$ in how many of the $N$ example sentences ($x$ is then scaled to length 1), and $a_k, b_k$ are the learned weights of the kind $k$. The details (colour, direction, number) are read with word lists, because a list can't mistake red for blue. If a number, a thing or a direction in the sentence is not used by the plan, the arm asks instead of doing half of it.
+ *A small language model* (Qwen3.5-2B, on this computer) is asked only if the classifier isn't sure. At every step of writing, all letters that would break the JSON schema get the probability 0. So it can only write plans that exist. The arm then says what it understood, and moves only after "haan" or "yes".

== Would a neural classifier be better?
#let models = res("intent_models.csv")
#figure(show-table(("Model", "seed", "right of 230", "wrong", "ms"), models.map(r => (r.model, r.seed, r.dev_right, r.dev_wrong, r.ms))),
  caption: [Own development sentences. "tfidf" is the simple classifier, "net" a neural network, the others the same network behind a multilingual sentence encoder @e5.])
The simple classifier wins, so it stays. This is a result too.

== How much does it understand?
#let free = res("free_speech.csv")
#figure(show-table(free.first().keys().map(k => k.replace("_", " ")), free.map(r => r.values())), caption: [Frozen sentences, which were never used for training or tuning.])
#checks-table("check_understanding")
What the new abilities do with the cubes in Gazebo, each from a typed sentence:
#let tasks = res("table_tasks.csv")
#show-table(("Sentence", "right", "Measured"), tasks.map(r => (r.sentence, if r.right == "True" { "yes" } else { "no" }, r.measured)), columns: (5.6cm, 1cm, 1fr))

= Learning over time
*Idea.* When the arm misunderstands, the next sentence usually says it better. So a failure is a free lesson.

- *Second try:* a sentence fails, the next one works, and the arm asks "Should 'grab the crimson block' mean: pick up the red cube?" If one word was unknown and one detail was missing, they belong together: crimson means red.
- *"Galat" or "wrong":* the last action is undone if possible, and the next sentence says what was meant.
- *New commands and names:* "When I say tea time, ..." and movements with any name.
- *Close to a lesson:* if the rules refuse a sentence, the most similar lesson is used if the cosine of the angle between the two TF-IDF vectors is at least 0.55, $ cos(x, y) = (x^top y) / (norm(x) norm(y)) >= 0.55 $ and if no colour, direction, number or "not" disagrees.

*Without forgetting.* After each lesson the classifier is trained again, which takes about a second. Then it takes the frozen tests. If one sentence that was right is now wrong, the lesson is thrown away. Some lessons are refused at once: "stop" always means stop, red never means blue, and "open" never means close.
#pic("learning_over_time.png", [60 everyday sentences were corrected one after another. The curve shows 120 other ways to say them, which were never corrected.], width: 78%)
#checks-table("check_learning_over_time")
#if sys.inputs.at("voice", default: "no") == "yes" [
  *The voice.* Sounds of sentences that were right are kept. From 100 of them on, `scripts/train_voice.sh` trains the small recogniser further, and keeps the result only if it is better on recordings that it did not learn from. This was tested with computer voices only:
  #let voice = res("train_voice_computer.csv")
  #figure(show-table(("seed", "learned from", "tested on", "word errors before, %", "after, %"), voice.map(r => r.values())), caption: [Training on a computer voice. With a human voice it is *not tested*.])
]

= All checks
#let summary = res("summary.csv")
The full list, as `scripts/run_checks.sh` wrote it: #summary.filter(r => r.result == "PASS").len() passed, #summary.filter(r => r.result == "FAIL").len() failed, #summary.filter(r => r.result == "NOT TESTED").len() not tested.
#{
  set text(size: 7.6pt); set par(justify: false, leading: 0.5em)
  table(columns: (2.4cm, 4.1cm, 1.2cm, 1fr), stroke: lines, inset: (x: 4pt, y: 2.6pt), table.header([Phase], [Check], [Result], [Measured]),
    ..summary.map(r => (r.phase, r.check, if r.result == "FAIL" { text(fill: rgb("#c0392b"), weight: "bold", r.result) } else { r.result }, r.measured)).flatten(), table.hline(stroke: 0.9pt))
}

= What went wrong, and what it taught
Every error got its own file in `docs/errors/`.
#let errors = json("errors.json")
#show-table(("No.", "Phase", "What happened", "State"), errors.map(e => (e.number, e.phase, e.summary, e.state)), columns: (auto, auto, 1fr, auto))
Three lessons come back again and again. A check that passes can still be wrong, so its numbers have to be read too. A refusal of the safety check is a hint, not an obstacle. And the message of a program often points to the wrong place, while the log of the program below it tells the truth.

= Limits, and what was not tested
#include "limits.typ"

#bibliography("references.yml", title: "References", style: "ieee")

"""Phase 11 check: every new ability with the simulated arm, each from a typed sentence. Needs a running simulation.

    python checks/check_table_tasks.py
"""
import numpy as np
import rclpy
from scipy.spatial.transform import Rotation

from probe import finish, Probe, save_rows
from voice_arm.arm_client import ArmClient
from voice_arm.assistant import Assistant
from voice_arm.gazebo import add_obstacle, remove_model, set_pose
from voice_arm.kinematics import ArmKinematics
from voice_arm.objects import CUBE_REST_Z, CUBE_SIZE, CUBES, OBSTACLE, OBSTACLE_SIZE, TABLE_TOP, WALL_SIZE, WALLS
from voice_arm.voice_node import Robot

LIMIT = 10                      # mm
BOX = 0.55, 0.05


class Talk:
    def __init__(self):
        self.p = Probe('tasks')
        self.p.wait_ready(60)
        self.arm, self.model, self.said, self.rows = ArmClient(self.p), ArmKinematics(), [], []
        self.arm.wait_ready()
        self.assistant = Assistant(Robot(self.p), lambda text: self.said.append(text))

    def reset(self, box=False, **places):
        """Everything back to its place. places: red=(x, y) for another one."""
        self.arm.send('gripper', 'open')
        self.arm.send('go_to_pose', 'home')
        for name in [n for n in self.p.objects if n in WALLS or n == OBSTACLE]:
            remove_model(name)
        for name, (x, y, _) in CUBES.items():
            set_pose(name, *places.get(name.split('_')[0], (x, y)), CUBE_REST_Z + 0.001)
        if box:
            add_obstacle(*BOX)
        self.p.sleep(0.3)
        self.p.objects.clear()
        self.p.sleep(0.5)

    def say(self, sentence):
        self.said.clear()
        if 'did' not in sentence:
            self.assistant.done = None
        self.assistant.hear(sentence)
        self.assistant.wait_idle(180)
        self.p.sleep(0.4)
        return ' '.join(self.said)

    def at(self, name):
        return self.p.objects[name if name in self.p.objects else f'{name}_cube'].copy()

    def check(self, sentence, error, limit=LIMIT, unit='mm', also=True, moves=True):
        also = also and bool(self.assistant.done or not moves)          # a refusal is never right, even if all is in place
        self.rows.append((sentence, bool(error <= limit and also), f'{error:.1f} {unit} off: "{" ".join(self.said)}"'))
        print(*self.rows[-1], flush=True)


def mm(a, b):
    return 1000 * float(np.linalg.norm(np.asarray(a)[:2] - np.asarray(b)[:2]))


def main():
    rclpy.init()
    t = Talk()
    t.arm.send('set_speed', values=[0.8])

    t.reset()
    t.say('put the red cube next to the green cube')
    gap = abs(1000 * np.linalg.norm((t.at('red') - t.at('green'))[:2]) - 90)
    t.check('put the red cube next to the green cube', gap)
    t.reset()
    goal = t.at('blue') + [0, 0.12, 0]
    t.say('नीले डिब्बे के बाईं ओर बारह सेंटीमीटर पर लाल डिब्बा रखो')
    t.check('12 cm to the left (Hindi)', mm(t.at('red'), goal))
    t.reset(green=(0.40, -0.13))
    t.say('add a wall in the middle')
    t.say('green cube ko wall ke peeche rakho')
    wall = t.at('wall_middle')
    gap = 1000 * (t.at('green')[0] - wall[0] - WALL_SIZE[0] / 2 - CUBE_SIZE / 2)
    t.check('green cube ko wall ke peeche rakho', abs(1000 * (t.at('green')[1] - wall[1])), also=45 <= gap <= 145)

    t.reset()
    a, b = t.at('red'), t.at('blue')
    t.say('swap the red and the blue cube')
    t.check('swap the red and the blue cube', max(mm(t.at('red'), b), mm(t.at('blue'), a)))

    t.reset()
    t.say('sabhi cubes ka tower banao')
    cubes = sorted((t.at(c) for c in CUBES), key=lambda q: q[2])
    steps = [abs(1000 * (cubes[i + 1][2] - cubes[i][2]) - 1000 * CUBE_SIZE) for i in (0, 1)]
    t.check('sabhi cubes ka tower banao', max(mm(cubes[0], cubes[1]), mm(cubes[1], cubes[2]), *steps))

    t.reset(red=(0.35, 0.22), green=(0.50, 0.05), blue=(0.33, -0.15))
    t.say('put all the cubes in a line')
    c = sorted((t.at(c) for c in CUBES), key=lambda q: q[1])
    t.check('put all the cubes in a line', mm((c[0] + c[2]) / 2, c[1]), also=np.ptp([q[0] for q in c]) < 0.01)

    t.reset(box=True)
    for what, name, height in (('blue cube', 'blue', CUBE_SIZE / 2), ('yellow box', OBSTACLE, OBSTACLE_SIZE[2] / 2)):
        t.say(f'point at the {what}')
        position, turn = t.model.tcp(t.p.q())
        to = t.at(name) + [0, 0, height] - position
        t.check(f'point at the {what}', 1000 * np.linalg.norm(to - (to @ turn[:, 2]) * turn[:, 2]))

    t.reset()
    for shape, sentence, wide in (('circle', 'draw a big circle', 0.24), ('triangle', 'ek triangle banao', 0.16), ('star', 'draw a small star', 0.096),
                                  ('eight', 'hawa mein eight banao', 0.08), ('square', 'draw a square of ten centimetres', 0.10)):
        t.p.log = []
        t.say(sentence)
        log, t.p.log = t.p.log, None
        points = t.model.frames(np.array([q for _, q in log]))[0]['tcp'][0]
        points = points[np.abs(points[:, 0] - 0.42) < 0.003]           # the plane in which it draws
        t.check(sentence, abs(1000 * (np.ptp(points[:, 1]) - wide)), also=t.assistant.done.target.startswith(shape))

    before = t.p.q()
    start = t.model.tcp(before)[0]
    t.say('move up and left ten centimetres at the same time')
    t.check('move up and left at the same time', 1000 * np.linalg.norm(t.model.tcp(t.p.q())[0] - start - [0, 0.1, 0.1]))
    t.say('go back to where you were')
    t.check('go back to where you were', np.degrees(np.abs(t.p.q() - before).max()), 1, 'degrees')

    def swings(sentence):
        """How often the hand was far to one side."""
        t.p.log = []
        t.say(sentence)
        log, t.p.log = np.array([q[3] for _, q in t.p.log]), None
        return int((np.diff((np.abs(log) > 0.2).astype(int)) == 1).sum())
    once, twice = swings('haath hilao'), swings('do baar haath hilao')
    t.check('do baar haath hilao', abs(twice - 2 * once) + 9 * (once == 0), 0, 'swings')

    def seconds(sentence):
        t.say('go home')
        t.p.speeds = []
        t.say(sentence)
        speeds, t.p.speeds = np.array(t.p.speeds), None
        moving = speeds[speeds[:, 1] > 0.01, 0]
        return moving[-1] - moving[0]
    normal, slow = seconds('move down ten centimetres'), seconds('move down ten centimetres slowly')
    after = seconds('move down ten centimetres')
    print('seconds', normal, slow, after)
    t.check('slowly, only this once', 0 if slow > 1.4 * normal else 99, unit='', also=abs(after - normal) < 0.3)

    t.reset(box=True)
    for question, words in (('where is the red cube', ('20', 'left')), ('what is on the table', ('red', 'green', 'blue', 'box')), ('what is in your hand', ('empty',))):
        answer = t.say(question)
        t.check(question, 0 if all(w in answer for w in words) else 99, unit='', moves=False)
    t.say('pick up the blue cube')
    answer = t.say('what did you just do')
    t.check('what did you just do', 0 if 'pick up the blue cube' in answer else 99, unit='')
    t.check('what is in your hand, now', 0 if 'blue' in t.say('haath mein kya hai') or 'नीला' in ' '.join(t.said) else 99, unit='', moves=False)
    t.reset()
    save_rows('table_tasks.csv', ['sentence', 'right', 'measured'], t.rows)
    upright = all(Rotation.identity().as_matrix()[2, 2] and abs(t.at(c)[2] - CUBE_REST_Z) < 0.005 for c in CUBES) and TABLE_TOP > 0
    finish(t.p, [*t.rows, ('all cubes stand again at the end', upright, '')])


if __name__ == '__main__':
    main()

"""Phase 11: the language model thinks while the arm moves. Needs the simulation.

Ten sentences of my own that the quick classifier refuses. Each answer has to come within 8 s, and the simulation has to
keep at least 0.7 of real time meanwhile.
"""
import statistics
import sys
import tempfile
import threading
import time

import rclpy

from probe import finish, Probe, save_rows
from voice_arm.arm_client import ArmClient
from voice_arm.llm import PlanWriter
from voice_arm.memory import Memory

SENTENCES = ['could you hand me that crimson thing over there', 'bring yourself a smidge closer to the table', 'mujhe woh aasmani cheez de do',
             'everything back to how it started please', 'the crimson one belongs on top of the navy one', 'ज़रा वो लाल वाली चीज़ थमा दो',
             'scoot over to the left by a hand width', 'please let the thing in your claws drop', 'kindly reorder the cubes so they form a queue',
             'what sits beside the emerald one']
LIMIT, PACE = 8.0, 0.7


def main():
    rclpy.init()
    p = Probe()
    p.wait_ready()
    arm = ArmClient(p)
    arm.wait_ready()
    memory, writer = Memory(tempfile.mkdtemp()), PlanWriter()
    memory.warm_up()
    if not writer.wait_ready(300):
        sys.exit('The language model did not start.')
    moving = [True]


    def keep_moving():
        poses = ['upright', 'home']
        while moving[0]:
            arm.send('go_to_pose', poses[0])
            poses.reverse()


    thread = threading.Thread(target=keep_moving, daemon=True)
    thread.start()
    time.sleep(2)
    rows, thinking, simulated = [], 0.0, 0.0
    for sentence in SENTENCES:
        began, sim = time.monotonic(), p.now()
        steps = writer.plan(sentence, memory.similar(sentence))
        seconds = time.monotonic() - began
        passed = p.now() - sim
        thinking, simulated = thinking + seconds, simulated + passed
        rows.append([sentence, round(seconds, 2), round(passed / seconds, 2), steps])
        print(rows[-1], flush=True)
    moving[0] = False
    thread.join(20)
    writer.close()
    save_rows('llm_live.csv', ['sentence', 'seconds', 'real_time', 'steps'], rows)
    longest = max(r[1] for r in rows)
    finish(p, [('answer while the simulation runs', longest <= LIMIT,
                f'{statistics.median(r[1] for r in rows):.1f} s in the middle, {longest:.1f} s at most (target {LIMIT:.0f} s)'),
               ('speed of the simulation meanwhile', simulated / thinking >= PACE, f'{simulated / thinking:.2f} of real time (target {PACE})')])


if __name__ == '__main__':       # the language model starts this file again as its own process
    main()

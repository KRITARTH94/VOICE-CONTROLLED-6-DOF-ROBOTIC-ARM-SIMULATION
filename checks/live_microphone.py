"""Live test: say 10 English and 10 Hindi commands to the arm and see how many it does.

    ./run_demo.sh --live-test

Everything runs as in the real demo. For each sentence you get one try. The score and the time from the
end of your sentence to the first movement are saved in results/. Your voice is not recorded.
"""
import statistics
import sys
import threading
import time

import rclpy
from rclpy.executors import SingleThreadedExecutor

from check_understanding import expected, read
from probe import finish, Probe, save_rows
from voice_arm.speech import Microphone
from voice_arm.voice_node import VoiceNode

WAIT = 15               # seconds to say the sentence
MOVING = 0.01           # rad/s
LIMIT = 3.0             # seconds from the end of the speech to the first movement
STILL = ('set_speed', 'gripper', 'wall', 'stop')        # these don't move the six joints


def wait(condition, seconds):
    end = time.monotonic() + seconds
    while not condition() and time.monotonic() < end:
        time.sleep(0.005)
    return condition()


def main():
    rclpy.init()
    probe = Probe()
    probe.wait_ready()
    node = VoiceNode(speak='--quiet' not in sys.argv)
    executor = SingleThreadedExecutor()
    executor.add_node(node)
    threading.Thread(target=executor.spin, daemon=True).start()
    try:
        microphone = Microphone()
    except RuntimeError as error:
        sys.exit(f'{error}\nSee docs/troubleshooting.md.')
    print('Loading the speech recognition ...', flush=True)
    node.listen(microphone)
    ears, assistant = node.ears, node.assistant
    attempts = []                       # what came out of each sentence that was heard
    hear, stop = assistant.hear, assistant.stop
    assistant.hear = lambda text, sound=None: attempts.append((text, hear(text)))       # the sound is dropped here
    # A stop word is caught before the whole sentence is recognised, so it arrives here instead.
    assistant.stop = lambda *a, **k: (attempts.append((k.get('heard', 'stop'), expected('stop'))), stop(*a, **k))

    def fastest():
        return max(abs(v) for v in probe.velocities.values())

    def ready():
        return assistant.idle() and not node.speaker.speaking and fastest() < MOVING

    rows, delays = [], []
    sentences = read('live')
    print('\nSay each sentence once, the way you normally talk.')
    for i, r in enumerate(sentences, 1):
        wait(ready, 60)
        time.sleep(0.7)
        attempts.clear(), ears.times.clear()
        print(f"\n{i:2} of {len(sentences)}   >>>   {r['sentence']}{r['roman'] and '   (' + r['roman'] + ')'}   <<<",
              flush=True)
        wait(lambda: attempts or ears.person_talking, WAIT)
        wait(lambda: attempts, 12)
        text, commands = attempts[0] if attempts else ('', [])
        wanted = expected(r['expected'])
        delay = ''
        if commands and commands[0].action not in STILL and ears.times and wait(lambda: fastest() > MOVING, 8):
            delay = round(time.monotonic() - ears.times[0][0], 1)
            delays.append(delay)
        good = commands == wanted
        rows.append([r['language'], r['sentence'], text, 'yes' if good else 'no', delay])
        print('     right' if good else f'     NOT right, heard: {text or "nothing"}', flush=True)
    save_rows('live_microphone.csv', ['language', 'said', 'heard', 'right', 'seconds_to_movement'], rows)
    results = []
    for language in ('english', 'hindi'):
        mine = [r for r in rows if r[0] == language]
        results.append((f'live commands, {language}', None, f"{sum(r[3] == 'yes' for r in mine)} of {len(mine)} right"))
    if delays:
        results.append(('live, from the end of the speech to the first movement', max(delays) <= LIMIT,
                        f'{statistics.median(delays):.1f} s, longest {max(delays):.1f} s'))
    print()
    finish(probe, results)


if __name__ == '__main__':
    main()

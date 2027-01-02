"""Compares trained path networks on problems that are neither training nor test problems, and keeps the best one.

    python training/choose_path_net.py net1.npz net2.npz ...
"""
import shutil
import sys

import numpy as np

from arm_model import RealArm
from path_problems import blocked_problems, success
from timing import moments
from voice_arm.path_net import NET_FILE, PathNet

VALIDATION_SEED = 77        # the test set in checks/check_path_net.py uses another one
COUNT = 200


def main():
    real = RealArm()
    tasks, scores = blocked_problems(real, COUNT, VALIDATION_SEED), []
    for file in sys.argv[1:]:
        paths = [PathNet(file).plan(*task) for task in tasks]
        free, seconds = success(real, paths, tasks, 0.015), np.median(moments(np.array(paths))[:, -1])
        scores.append((free, -seconds, file))
        print(f'{file}: {100 * free:.1f}% free with boxes 15 mm bigger, {seconds:.2f} s', flush=True)
    shutil.copy(max(scores)[2], NET_FILE)
    print(f'kept {max(scores)[2]}')


if __name__ == '__main__':
    main()

"""Keeps one CPU core free for the Gazebo server.

In a virtual machine, waking a thread on another core is slow (about 0.3 ms here). Gazebo passes work
between threads at every 1 ms step, so its server runs on one core only, and it needs that core for
itself: with other programs on it, the simulation fell to half speed.
"""
import os


def simulation_core():
    """The last core, or None on a small machine where nothing should be reserved."""
    cores = os.cpu_count()
    return cores - 1 if cores >= 4 else None


def leave_simulation_core():
    """Keep this process, and everything it starts, off the simulation core."""
    core = simulation_core()
    if core is not None:
        os.sched_setaffinity(0, set(range(core)))

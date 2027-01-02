"""Draws the report pictures from the CSV files in results/. Run after the checks."""
import csv
import os

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt     # noqa: E402
import numpy as np                  # noqa: E402

RESULTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'results')
BLUE, ORANGE, INK, MUTED, GRID = '#257de0', '#f47230', '#191919', '#666666', '#e4e4e4'
plt.rcParams.update({'font.size': 11, 'text.color': INK, 'axes.labelcolor': MUTED, 'axes.edgecolor': GRID,
                     'xtick.color': MUTED, 'ytick.color': MUTED, 'axes.spines.top': False,
                     'axes.spines.right': False, 'axes.grid': True, 'grid.color': GRID, 'axes.axisbelow': True,
                     'axes.titlesize': 13, 'axes.titlelocation': 'left'})


def read(name):
    """The rows of a results file as dictionaries."""
    with open(os.path.join(RESULTS, name), newline='') as f:
        return list(csv.DictReader(f))


def column(rows, name):
    return np.array([float(r[name]) for r in rows])


def save(figure, name):
    figure.tight_layout()
    figure.savefig(os.path.join(RESULTS, name), dpi=160)
    plt.close(figure)
    print('results/' + name)


def learning_curves():
    rows = read('learning_curves.csv')
    seeds = [k for k in rows[0] if k.startswith('seed')]
    costs = np.array([column(rows, s) for s in seeds])
    figure, axes = plt.subplots(figsize=(7.5, 4.5))
    # The seeds all mean the same thing, so they share one colour; the median stands out.
    for i, cost in enumerate(costs):
        axes.plot(cost, color=BLUE, alpha=0.35, linewidth=1.2, label='each of 5 random seeds' if i == 0 else None)
    axes.plot(np.median(costs, axis=0), color=BLUE, linewidth=2.5, label='median')
    axes.set(yscale='log', xlabel='update (16 trials each)', ylabel='cost (log scale)', xlim=(0, len(rows) - 1),
             title='Practising: cost of the path around the box')
    axes.legend(frameon=False)
    save(figure, 'learning_curves.png')


def obstacle_paths():
    rows = read('obstacle_paths.csv')
    figure, views = plt.subplots(1, 2, figsize=(10, 4.6))
    for axes, across, title, box in (
            (views[0], 'x', 'From above', (-0.04, 0.41, 0.08, 0.08)),
            (views[1], 'z', 'From the front', (-0.04, 0.04, 0.08, 0.30))):
        axes.add_patch(plt.Rectangle(box[:2], box[2], box[3], color='#d0d0d0', label='box'))
        for name, colour, style in (('taught', ORANGE, '--'), ('practised', BLUE, '-')):
            path = [r for r in rows if r['path'] == name]
            axes.plot(column(path, 'y'), column(path, across), style, color=colour, linewidth=2.2,
                      label=f'{name} path')
        axes.set(xlabel='y (m)', ylabel=f'{across} (m)', title=title, aspect='equal')
        axes.invert_xaxis()                     # +y is the robot's left
        axes.set_xticks([0.2, 0.1, 0, -0.1, -0.2])
    views[0].set_ylim(0.30, 0.70)
    views[1].set_ylim(0.0, 0.55)
    views[0].legend(frameon=False, loc='upper left', ncols=3, fontsize=9)
    figure.suptitle('Tool path measured in Gazebo', x=0.01, ha='left', fontsize=13)
    save(figure, 'obstacle_paths.png')


def path_times():
    """How long each planner's movement takes in the same blocked scenes: one dot per scene, and the median."""
    rows = [r for r in read('path_gazebo.csv') if r['done'] == 'True']
    names = [('RRTConnect', 'RRTConnect'), ('network', 'network'), ('network, fast', 'network, full speed\nwhere there is room')]
    figure, axes = plt.subplots(figsize=(7.5, 3.4))
    for i, (way, _) in enumerate(names):
        seconds = column([r for r in rows if r['way'] == way], 'seconds')
        axes.scatter(seconds, np.full(len(seconds), i) + np.linspace(-0.16, 0.16, len(seconds)), s=22, color=BLUE if i else MUTED, alpha=0.6, linewidths=0)
        middle = np.median(seconds)
        axes.plot([middle, middle], [i - 0.32, i + 0.32], color=INK, linewidth=2.2)
        axes.annotate(f'{middle:.2f} s', (middle, i - 0.34), ha='center', va='bottom', color=INK)
    axes.set(yticks=range(len(names)), yticklabels=[n for _, n in names], xlabel='seconds of movement, measured in Gazebo', xlim=(0, None),
             ylim=(len(names) - 0.5, -0.7), title='The same 24 blocked scenes (line: median)')
    axes.grid(axis='y', visible=False)
    save(figure, 'path_times.png')


def push_learning():
    """Error on pushes that were never practised, against the number of tries."""
    kinds = [(f, t) for f, t in (('side', 'Box, to the side'), ('front', 'Box, back to the arm'), ('cube', 'Cube, to the side'))
             if os.path.exists(os.path.join(RESULTS, f'push_learning_{f}.csv'))]
    figure, all_axes = plt.subplots(1, len(kinds), figsize=(3.4 * len(kinds) + 1, 3.6), sharey=True, squeeze=False)
    for axes, (what, title) in zip(all_axes[0], kinds):
        rows = read(f'push_learning_{what}.csv')
        seeds = sorted({r['seed'] for r in rows})
        curves = [column([r for r in rows if r['seed'] == seed], 'median_mm') for seed in seeds]
        tries = column([r for r in rows if r['seed'] == seeds[0]], 'tries')
        for curve in curves:
            axes.plot(tries[:len(curve)], curve, color=BLUE, alpha=0.4, linewidth=1.4, marker='o', markersize=4)
        if len({len(c) for c in curves}) == 1:
            axes.plot(tries, np.median(curves, axis=0), color=BLUE, linewidth=2.8)
        axes.axhline(6, color=ORANGE, linewidth=1.5, linestyle='--')
        axes.annotate('target 6 mm', (1, 6), xycoords=('axes fraction', 'data'), xytext=(-2, 4), textcoords='offset points', ha='right', color=ORANGE)
        axes.set(xlabel='tries so far', ylim=(0, None), title=title)
    all_axes[0][0].set_ylabel('median error (mm)')
    save(figure, 'push_learning.png')


def learning_over_time():
    """Sentences that were never corrected, against the number of corrections of others."""
    rows = read('learning_over_time.csv')
    figure, axes = plt.subplots(figsize=(7.5, 4))
    for name, colour, label in (('right', BLUE, 'understood'), ('refused', MUTED, 'not understood'), ('wrong_action', ORANGE, 'wrong action')):
        share = 100 * column(rows, name) / column(rows, 'of')
        axes.plot(column(rows, 'corrections'), share, color=colour, linewidth=2.4)
        axes.annotate(label, (column(rows, 'corrections')[-1], share[-1]), xytext=(6, 0), textcoords='offset points', va='center', color=colour)
    axes.axhline(60, color=INK, linewidth=1, linestyle=':')
    axes.annotate('target 60%', (1, 60), xycoords=('axes fraction', 'data'), xytext=(-2, 5), textcoords='offset points', ha='right', color=MUTED)
    axes.set(xlabel='corrected sentences', ylabel='share of 120 other sentences (%)', ylim=(0, 100), xlim=(0, column(rows, 'corrections')[-1] * 1.32),
             title='Other ways to say the same, never corrected')
    save(figure, 'learning_over_time.png')


def dot_errors(filename, output, title, limit):
    """One dot per target, with the allowed error as a line."""
    rows = read(filename)
    errors = column(rows, 'error_mm')
    figure, axes = plt.subplots(figsize=(7.5, 3.8))
    axes.plot(np.arange(1, len(errors) + 1), errors, 'o', color=BLUE, markersize=8)
    axes.axhline(limit, color=MUTED, linestyle='--', linewidth=1.2)
    axes.annotate(f'limit {limit} mm', (1, limit), xytext=(0, -14), textcoords='offset points', color=MUTED)
    axes.set(yscale='log', xlabel='target', ylabel='error (mm, log scale)', title=title)
    save(figure, output)


if __name__ == '__main__':
    learning_curves()
    obstacle_paths()
    dot_errors('random_targets.csv', 'random_targets.png', 'Distance to 30 random targets', 5)
    dot_errors('new_end_points.csv', 'new_end_points.png', 'Learned skill sent to 10 new end points', 5)
    path_times()
    push_learning()
    learning_over_time()

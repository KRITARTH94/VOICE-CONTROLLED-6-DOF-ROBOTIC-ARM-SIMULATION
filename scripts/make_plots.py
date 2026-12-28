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
